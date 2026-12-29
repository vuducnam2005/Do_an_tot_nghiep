"""PostgreSQL integration tests for catalog count/list consistency, offset/page pagination,
multi-pack SKU preservation, multi-media non-duplication, branch scope, cache invalidation & Buy Now cart preservation.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import secrets

from sqlalchemy import select

from app.db.session import session_scope
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceProductMedia,
    CommerceProductProfile,
)
from app.modules.commerce.search_utils import build_product_search_text, invalidate_catalog_cache
from app.modules.inventory.models import StockBalance
from app.modules.products.models import Product, ProductCategory, ProductVariant
from tests.commerce.conftest import CommerceTestEnv


def _seed_multi_category_catalog(env: CommerceTestEnv) -> dict[str, list[str]]:
    """Seed deterministic categories with 0, 1, 4, 22, and 30 published SKUs plus unpublished/inactive/multipack/multi-media edge cases."""
    ns = env.source_namespace
    now = datetime.now(timezone.utc)
    skus_by_cat: dict[str, list[str]] = {}

    with session_scope(env.settings) as session:
        # Remove seed default product from counts clarity by keeping it in its category, or create fresh distinct categories
        cat_specs = [
            ("Danh mục rỗng QA", 0),
            ("Danh mục đơn QA", 1),
            ("Danh mục bốn QA", 4),
            ("Bia & Đồ uống tiệc QA", 22),
            ("Đồ uống nhiều trang QA", 30),
        ]
        cat_rows: dict[str, ProductCategory] = {}
        for cname, _cnt in cat_specs:
            c_row = ProductCategory(
                public_id=f"cat_{secrets.token_hex(8)}",
                source_namespace=ns,
                name=cname,
                normalized_name=cname.lower(),
            )
            session.add(c_row)
            session.flush()
            cat_rows[cname] = c_row
            skus_by_cat[cname] = []

        # Seed exact published counts
        pack_variants = [
            ("lon", "Lon 330 ml", Decimal("20000")),
            ("lốc", "Lốc 6 lon x 330 ml", Decimal("115000")),
            ("thùng", "Thùng 24 lon x 330 ml", Decimal("430000")),
            ("combo", "Combo 2 lốc 6 lon", Decimal("220000")),
        ]
        for cname, count in cat_specs:
            cat = cat_rows[cname]
            for i in range(1, count + 1):
                unit, spec, base_price = pack_variants[(i - 1) % len(pack_variants)]
                sku = f"QA-{abs(hash(cname)) % 10000:04d}-{i:03d}"
                pname = f"Sản phẩm {cname} {spec} #{i:02d}"
                p = Product(
                    public_id=f"prd_{secrets.token_hex(9)}",
                    source_namespace=ns,
                    external_product_id=sku,
                    product_name=pname,
                    category_id=cat.id,
                    brand_name="Heineken" if i % 2 == 0 else "Tiger",
                    unit=unit,
                    pack_spec=spec,
                    search_text_normalized=build_product_search_text(
                        product_name=pname,
                        sku=sku,
                        category_name=cname,
                        brand_name="Heineken" if i % 2 == 0 else "Tiger",
                        pack_spec=spec,
                    ),
                    selling_price=base_price + Decimal(i * 1000),
                    cost_price=Decimal("10000"),
                    currency="VND",
                    status="ACTIVE",
                    data_classification="DEMO_SYNTHETIC_DATA",
                )
                session.add(p)
                session.flush()
                skus_by_cat[cname].append(sku)

                session.add(
                    CommerceProductProfile(
                        source_namespace=ns,
                        product_id=p.id,
                        slug=f"qa-prod-{sku.lower()}",
                        is_published_online=True,
                        is_featured=(i <= 3),
                        allow_preorder=False,
                        short_description=f"Mô tả ngắn {sku}",
                        min_order_qty=1,
                        max_order_qty=50,
                        qty_step=1,
                        display_order=i,
                        published_at=now,
                        created_at=now,
                        updated_at=now,
                    )
                )

                # Attach MULTIPLE media rows to every 5th product to verify joins NEVER multiply counts!
                media_cnt = 3 if i % 5 == 0 else 1
                for m_idx in range(media_cnt):
                    session.add(
                        CommerceProductMedia(
                            public_id=f"cmed_{secrets.token_hex(10)}",
                            source_namespace=ns,
                            product_id=p.id,
                            storage_relpath=f"products/{sku}_{m_idx}.webp",
                            thumbnail_relpath=f"products/{sku}_{m_idx}_t.webp",
                            mime_type="image/webp",
                            size_bytes=1024,
                            sha256_hex=secrets.token_hex(32),
                            width=800,
                            height=800,
                            alt_text=pname,
                            sort_order=m_idx,
                            is_primary=(m_idx == 0),
                            created_at=now,
                        )
                    )

                # Stock: Branch A has stock for odd/most items, item #1 in "Bia & Đồ uống tiệc QA" is OUT OF STOCK at Branch A
                # and IN STOCK at Branch B; item #2 is OUT OF STOCK at BOTH branches.
                qty_a = 15
                qty_b = 12
                if cname == "Bia & Đồ uống tiệc QA":
                    if i == 1:
                        qty_a, qty_b = 0, 10
                    elif i == 2:
                        qty_a, qty_b = 0, 0
                    # Unlist items #19..#22 at Branch B so Branch B only lists 18 vs Branch A / Chain 22!
                    if i >= 19:
                        session.add(
                            CommerceBranchListing(
                                source_namespace=ns,
                                location_id=env.loc_b_id,
                                product_id=p.id,
                                is_listed=False,
                                created_at=now,
                                updated_at=now,
                            )
                        )
                for loc_id, qty in ((env.loc_a_id, qty_a), (env.loc_b_id, qty_b)):
                    session.add(
                        StockBalance(
                            source_namespace=ns,
                            location_id=loc_id,
                            product_id=p.id,
                            opening_quantity=qty,
                            posted_movements_net=0,
                            on_hand_quantity=qty,
                            reserved_quantity=0,
                            updated_at=now,
                        )
                    )

        # Add unpublished draft & inactive SKUs inside "Bia & Đồ uống tiệc QA" — MUST NEVER appear!
        bia_cat = cat_rows["Bia & Đồ uống tiệc QA"]
        for suffix, st, pub in (("DRAFT", "ACTIVE", False), ("INACTIVE", "INACTIVE", True)):
            p_hidden = Product(
                public_id=f"prd_{secrets.token_hex(9)}",
                source_namespace=ns,
                external_product_id=f"QA-HIDDEN-{suffix}",
                product_name=f"Bia ẩn {suffix}",
                category_id=bia_cat.id,
                unit="lon",
                pack_spec="Lon 330 ml",
                search_text_normalized=build_product_search_text(
                    product_name=f"Bia ẩn {suffix}",
                    sku=f"QA-HIDDEN-{suffix}",
                    category_name=bia_cat.name,
                ),
                selling_price=Decimal("25000"),
                cost_price=Decimal("12000"),
                currency="VND",
                status=st,
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            session.add(p_hidden)
            session.flush()
            session.add(
                CommerceProductProfile(
                    source_namespace=ns,
                    product_id=p_hidden.id,
                    slug=f"bia-an-{suffix.lower()}",
                    is_published_online=pub,
                    created_at=now,
                    updated_at=now,
                )
            )
        session.commit()

    invalidate_catalog_cache()
    return skus_by_cat


def test_catalog_counts_match_lists_offset_pagination_branch_scope_and_invalidation(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client
    skus_by_cat = _seed_multi_category_catalog(env)

    # 1. Verify exact count == list across 0, 1, 4, 22, 30 categories at Branch A (including out-of-stock by default!)
    r_all = c.get(f"/api/v1/storefront/catalog?location_id={env.loc_a_pub}&page=1&page_size=72")
    assert r_all.status_code == 200, r_all.text
    all_body = r_all.json()
    cat_count_map = {x["name"]: x["count"] for x in all_body["category_counts"]}

    assert "Danh mục rỗng QA" not in cat_count_map
    assert cat_count_map["Danh mục đơn QA"] == 1
    assert cat_count_map["Danh mục bốn QA"] == 4
    assert cat_count_map["Bia & Đồ uống tiệc QA"] == 22
    assert cat_count_map["Đồ uống nhiều trang QA"] == 30

    # Verify unpublished / inactive SKUs NEVER leak
    all_skus_returned = {it["sku"] for it in all_body["items"]}
    assert "QA-HIDDEN-DRAFT" not in all_skus_returned
    assert "QA-HIDDEN-INACTIVE" not in all_skus_returned

    # 2. Verify Bia & Đồ uống tiệc (22 SKUs): default shows out-of-stock items too; single/lốc/thùng/combo ALL present
    r_bia = c.get(
        "/api/v1/storefront/catalog",
        params={"category": "Bia & Đồ uống tiệc QA", "location_id": env.loc_a_pub, "page_size": 48},
    )
    assert r_bia.status_code == 200
    bia_data = r_bia.json()
    assert bia_data["total"] == 22
    assert len(bia_data["items"]) == 22
    assert bia_data["has_more"] is False
    assert bia_data["next_offset"] is None
    units_found = {it["unit"] for it in bia_data["items"]}
    assert {"lon", "lốc", "thùng", "combo"}.issubset(units_found)
    # Multi-media join MUST NOT duplicate SKUs
    assert len({it["sku"] for it in bia_data["items"]}) == 22
    assert set(skus_by_cat["Bia & Đồ uống tiệc QA"]) == {it["sku"] for it in bia_data["items"]}

    # Check in_stock_only=true excludes the 2 out-of-stock items at Branch A AND sidebar count ALSO updates to 20!
    r_bia_instock = c.get(
        "/api/v1/storefront/catalog",
        params={
            "category": "Bia & Đồ uống tiệc QA",
            "location_id": env.loc_a_pub,
            "in_stock_only": "true",
            "page_size": 48,
        },
    )
    assert r_bia_instock.status_code == 200
    bia_is = r_bia_instock.json()
    assert bia_is["total"] == 20
    is_cat_map = {x["name"]: x["count"] for x in bia_is["category_counts"]}
    assert is_cat_map["Bia & Đồ uống tiệc QA"] == 20

    # Check featured_only=true ALSO updates category_counts consistently (3 featured in Bia)
    r_bia_feat = c.get(
        "/api/v1/storefront/catalog",
        params={"category": "Bia & Đồ uống tiệc QA", "location_id": env.loc_a_pub, "featured_only": "true"},
    )
    assert r_bia_feat.status_code == 200
    assert r_bia_feat.json()["total"] == 3
    feat_cat_map = {x["name"]: x["count"] for x in r_bia_feat.json()["category_counts"]}
    assert feat_cat_map["Bia & Đồ uống tiệc QA"] == 3

    # 3. Verify Branch B scope (18 listed vs 22 chain-wide): category_counts shows 18, chain_category_counts shows 22!
    r_bia_b = c.get(
        "/api/v1/storefront/catalog",
        params={"category": "Bia & Đồ uống tiệc QA", "location_id": env.loc_b_pub, "page_size": 48},
    )
    assert r_bia_b.status_code == 200
    bia_b = r_bia_b.json()
    assert bia_b["total"] == 18
    assert len(bia_b["items"]) == 18
    b_cat_map = {x["name"]: x["count"] for x in bia_b["category_counts"]}
    b_chain_map = {x["name"]: x["count"] for x in bia_b["chain_category_counts"]}
    assert b_cat_map["Bia & Đồ uống tiệc QA"] == 18
    assert b_chain_map["Bia & Đồ uống tiệc QA"] == 22

    # Chain scope (no location_id) returns all 22!
    r_bia_chain = c.get(
        "/api/v1/storefront/catalog",
        params={"category": "Bia & Đồ uống tiệc QA", "page_size": 48},
    )
    assert r_bia_chain.status_code == 200
    assert r_bia_chain.json()["total"] == 22

    # 4. Verify multi-page traversal AND mixed offset load-more (initial 48 + batch 24, and initial 12 + batch 7)
    # Zero duplicates, zero drops, exact union == total across all 58 published SKUs!
    seen_offset_skus: list[str] = []
    offset = 0
    step = 24
    first_batch = 48
    first = True
    while True:
        ps = first_batch if first else step
        first = False
        resp = c.get(
            "/api/v1/storefront/catalog",
            params={"location_id": env.loc_a_pub, "offset": offset, "page_size": ps, "sort_by": "featured"},
        )
        assert resp.status_code == 200
        body = resp.json()
        seen_offset_skus.extend([it["sku"] for it in body["items"]])
        if not body["has_more"]:
            assert body["next_offset"] is None
            break
        assert body["next_offset"] == offset + len(body["items"])
        offset = body["next_offset"]

    assert len(seen_offset_skus) == all_body["total"]
    assert len(set(seen_offset_skus)) == all_body["total"]

    # Also verify page-based pagination on "Đồ uống nhiều trang QA" (30 items with page_size=12 -> 12, 12, 6)
    paged_skus: list[str] = []
    for p_num in (1, 2, 3):
        rp = c.get(
            "/api/v1/storefront/catalog",
            params={
                "category": "Đồ uống nhiều trang QA",
                "location_id": env.loc_a_pub,
                "page": p_num,
                "page_size": 12,
                "sort_by": "price_asc",
            },
        )
        assert rp.status_code == 200
        pd = rp.json()
        assert pd["total"] == 30
        assert pd["total_pages"] == 3
        assert pd["has_more"] is (p_num < 3)
        paged_skus.extend([it["sku"] for it in pd["items"]])
    assert len(paged_skus) == 30
    assert len(set(paged_skus)) == 30

    # 5. Search + pagination combination
    r_search = c.get(
        "/api/v1/storefront/catalog",
        params={"q": "thung 24 lon", "location_id": env.loc_a_pub, "page_size": 5, "page": 1},
    )
    assert r_search.status_code == 200
    s_body = r_search.json()
    assert s_body["total"] >= 10
    assert len(s_body["items"]) == 5
    assert s_body["has_more"] is True
    assert sum(x["count"] for x in s_body["category_counts"]) == s_body["total"]

    # 6. Cache invalidation after admin unpublishes a product
    target_sku = skus_by_cat["Danh mục bốn QA"][0]
    r_before = c.get(
        "/api/v1/storefront/catalog",
        params={"category": "Danh mục bốn QA", "location_id": env.loc_a_pub},
    )
    assert r_before.json()["total"] == 4

    r_unpub = c.put(
        f"/api/v1/commerce/admin/products/{target_sku}/profile",
        headers=env.admin_user,
        json={
            "slug": f"qa-prod-{target_sku.lower()}",
            "is_published_online": False,
            "is_featured": False,
        },
    )
    assert r_unpub.status_code == 200, r_unpub.text

    r_after = c.get(
        "/api/v1/storefront/catalog",
        params={"category": "Danh mục bốn QA", "location_id": env.loc_a_pub},
    )
    assert r_after.status_code == 200
    assert r_after.json()["total"] == 3
    after_cat_map = {x["name"]: x["count"] for x in r_after.json()["category_counts"]}
    assert after_cat_map["Danh mục bốn QA"] == 3


def test_buy_now_preserves_cart_handles_sale_variants_oos_and_idempotency(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client
    cust = env.customer_a
    admin = env.admin_user
    ns = env.source_namespace
    now = datetime.now(timezone.utc)
    today = date.today()

    # Seed 3 extra SKUs: a multipack SKU, an out-of-stock SKU, and a variant-required SKU
    with session_scope(env.settings) as session:
        cat = session.scalar(select(ProductCategory).where(ProductCategory.source_namespace == ns))
        assert cat is not None

        p_pack = Product(
            public_id=f"prd_{secrets.token_hex(9)}",
            source_namespace=ns,
            external_product_id="BN-PACK-6",
            product_name="Bia Heineken Silver (Lốc 6 lon 330ml)",
            category_id=cat.id,
            unit="lốc",
            pack_spec="Lốc 6 lon x 330 ml",
            search_text_normalized="bia heineken silver loc 6 lon 330ml",
            selling_price=Decimal("120000"),
            cost_price=Decimal("90000"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_oos = Product(
            public_id=f"prd_{secrets.token_hex(9)}",
            source_namespace=ns,
            external_product_id="BN-OOS-1",
            product_name="Sữa hết hàng tạm thời 1L",
            category_id=cat.id,
            unit="hộp",
            pack_spec="Hộp 1L",
            search_text_normalized="sua het hang 1l",
            selling_price=Decimal("35000"),
            cost_price=Decimal("25000"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_var = Product(
            public_id=f"prd_{secrets.token_hex(9)}",
            source_namespace=ns,
            external_product_id="BN-VAR-1",
            product_name="Nước ngọt có biến thể",
            category_id=cat.id,
            unit="chai",
            pack_spec="Chai 500 ml",
            search_text_normalized="nuoc ngot co bien the",
            selling_price=Decimal("10000"),
            cost_price=Decimal("6000"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add_all([p_pack, p_oos, p_var])
        session.flush()

        var_row = ProductVariant(
            public_id=f"var_{secrets.token_hex(8)}",
            source_namespace=ns,
            product_id=p_var.id,
            variant_sku="BN-VAR-1-L6",
            variant_name="Lốc 6 chai 500ml",
            selling_unit="lốc",
            unit_conversion_factor=Decimal("6"),
            selling_price=Decimal("55000"),
            status="ACTIVE",
        )
        session.add(var_row)

        for prod, slug in ((p_pack, "bn-pack-6"), (p_oos, "bn-oos-1"), (p_var, "bn-var-1")):
            session.add(
                CommerceProductProfile(
                    source_namespace=ns,
                    product_id=prod.id,
                    slug=slug,
                    is_published_online=True,
                    min_order_qty=1,
                    max_order_qty=20,
                    qty_step=1,
                    published_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )
        session.add_all(
            [
                StockBalance(source_namespace=ns, location_id=env.loc_a_id, product_id=p_pack.id, opening_quantity=1, posted_movements_net=0, on_hand_quantity=1, reserved_quantity=0, updated_at=now),
                StockBalance(source_namespace=ns, location_id=env.loc_a_id, product_id=p_oos.id, opening_quantity=0, posted_movements_net=0, on_hand_quantity=0, reserved_quantity=0, updated_at=now),
                StockBalance(source_namespace=ns, location_id=env.loc_a_id, product_id=p_var.id, opening_quantity=30, posted_movements_net=0, on_hand_quantity=30, reserved_quantity=0, updated_at=now),
            ]
        )
        session.commit()
        var_pub_id = var_row.public_id

    invalidate_catalog_cache()

    # 1. Customer already has env.prod_sku (qty=2) in their shopping cart
    r_add = c.put(
        "/api/v1/storefront/cart/items",
        headers=cust,
        json={"product_sku": env.prod_sku, "quantity": 2},
    )
    assert r_add.status_code == 200, r_add.text
    assert r_add.json()["total_items_count"] == 2

    # 2. Add a 10% Sale campaign targeting BN-PACK-6
    r_camp = c.post(
        "/api/v1/commerce/admin/promotions",
        headers=admin,
        json={
            "campaign_code": "BN-SALE-10",
            "campaign_name": "Sale Mua Ngay 10%",
            "campaign_type": "PERCENT_DISCOUNT",
            "status": "ACTIVE",
            "start_date": today.isoformat(),
            "end_date": (today + timedelta(days=3)).isoformat(),
            "discount_value": 10,
            "target_scope_mode": "PRODUCT",
            "product_refs": ["BN-PACK-6"],
        },
    )
    assert r_camp.status_code == 201, r_camp.text

    # 3. Preview Buy Now for BN-PACK-6 (only 1 unit in stock, with 10% Sale -> 108,000đ, pack_spec preserved!)
    r_prev = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "buy_now_item": {"product_sku": "BN-PACK-6", "quantity": 1},
        },
    )
    assert r_prev.status_code == 200, r_prev.text
    prev = r_prev.json()
    assert prev["can_place_order"] is True
    assert len(prev["lines"]) == 1
    assert prev["lines"][0]["product_sku"] == "BN-PACK-6"
    assert prev["lines"][0]["pack_spec"] == "Lốc 6 lon x 330 ml"
    assert prev["lines"][0]["unit_label"] == "lốc"
    assert prev["lines"][0]["unit_price_vnd"] == 108000
    assert prev["lines"][0]["original_unit_price_vnd"] == 120000
    assert prev["total_payable_vnd"] == 108000

    # 4. Buy Now for variant product WITHOUT variant_id -> rejected 422 VARIANT_REQUIRED; WITH variant_id -> succeeds!
    r_var_miss = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "buy_now_item": {"product_sku": "BN-VAR-1", "quantity": 1},
        },
    )
    assert r_var_miss.status_code == 422
    assert r_var_miss.json()["error_code"] == "VARIANT_REQUIRED"

    r_var_ok = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "buy_now_item": {"product_sku": "BN-VAR-1", "variant_id": var_pub_id, "quantity": 1},
        },
    )
    assert r_var_ok.status_code == 200
    assert r_var_ok.json()["can_place_order"] is True
    assert r_var_ok.json()["lines"][0]["unit_price_vnd"] == 55000
    assert r_var_ok.json()["lines"][0]["unit_label"] == "lốc"

    # 5. Buy Now for Out-of-Stock SKU -> preview blocks & order creation fails 409 OUT_OF_STOCK
    r_oos_prev = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "buy_now_item": {"product_sku": "BN-OOS-1", "quantity": 1},
        },
    )
    assert r_oos_prev.status_code == 200
    assert r_oos_prev.json()["can_place_order"] is False

    r_oos_ord = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"bn_oos_{secrets.token_hex(6)}",
            "buy_now_item": {"product_sku": "BN-OOS-1", "quantity": 1},
        },
    )
    assert r_oos_ord.status_code == 409

    # 6. Place Buy Now order for the LAST 1 unit of BN-PACK-6 + duplicate idempotency replay -> NO double order/reservation!
    idemp = f"bn_pack_{secrets.token_hex(6)}"
    r_ord1 = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": idemp,
            "buy_now_item": {"product_sku": "BN-PACK-6", "quantity": 1},
        },
    )
    assert r_ord1.status_code == 201, r_ord1.text
    ord1 = r_ord1.json()
    assert ord1["checkout_source"] == "BUY_NOW"
    assert ord1["total_payable_vnd"] == 108000
    assert len(ord1["items"]) == 1
    assert ord1["items"][0]["sku"] == "BN-PACK-6"

    # Replay same idempotency_key -> returns exact same order, never double-reserves!
    r_ord_dup = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": idemp,
            "buy_now_item": {"product_sku": "BN-PACK-6", "quantity": 1},
        },
    )
    assert r_ord_dup.status_code == 201
    assert r_ord_dup.json()["order_id"] == ord1["order_id"]

    # Second distinct Buy Now on BN-PACK-6 fails 409 because the only 1 unit is already reserved!
    r_ord2 = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust,
        json={
            "location_id": env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"bn_pack_second_{secrets.token_hex(6)}",
            "buy_now_item": {"product_sku": "BN-PACK-6", "quantity": 1},
        },
    )
    assert r_ord2.status_code == 409

    # 7. Verify existing shopping cart is 100% PRESERVED (still has env.prod_sku × 2, untouched!)
    r_cart = c.get("/api/v1/storefront/cart", headers=cust)
    assert r_cart.status_code == 200
    cart = r_cart.json()
    assert cart["total_items_count"] == 2
    assert len(cart["items"]) == 1
    assert cart["items"][0]["product_sku"] == env.prod_sku
    assert cart["items"][0]["quantity"] == 2
