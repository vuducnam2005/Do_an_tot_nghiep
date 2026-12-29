"""Verify Cart, Checkout Preview (cart & buy-now), and Order APIs return public product images & specifications safely."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import secrets

from sqlalchemy import select

from app.db.session import session_scope
from app.modules.commerce.models import CommerceProductMedia, CommerceProductProfile
from app.modules.products.models import Product
from tests.commerce.conftest import CommerceTestEnv, _login_customer

_FORBIDDEN_PRIVATE_KEYS = {"cost_price", "margin", "supplier", "supplier_id", "unit_cost"}


def _seed_media_and_specs(env: CommerceTestEnv) -> str:
    now = datetime.now(timezone.utc)
    media_pub = f"cmed_{secrets.token_hex(10)}"
    with session_scope(env.settings) as s:
        prod = s.get(Product, env.prod_id)
        assert prod is not None
        prod.brand_name = "Lộc Trời"
        prod.pack_spec = "Túi 5 kg"
        prod.unit = "túi"
        prof = s.scalar(
            select(CommerceProductProfile).where(
                CommerceProductProfile.source_namespace == env.source_namespace,
                CommerceProductProfile.product_id == env.prod_id,
            )
        )
        assert prof is not None
        prof.specifications_json = json.dumps(
            {
                "Thương hiệu": "Lộc Trời",
                "Quy cách": "Túi 5 kg",
                "Xuất xứ": "Việt Nam",
                "Bảo quản": "Nơi khô ráo, thoáng mát",
            },
            ensure_ascii=False,
        )
        s.add(
            CommerceProductMedia(
                public_id=media_pub,
                source_namespace=env.source_namespace,
                product_id=env.prod_id,
                variant_id=None,
                storage_relpath=f"products/{media_pub}.webp",
                thumbnail_relpath=f"products/{media_pub}_thumb.webp",
                mime_type="image/webp",
                size_bytes=1234,
                sha256_hex=secrets.token_hex(32),
                width=480,
                height=480,
                alt_text=prod.product_name,
                sort_order=0,
                is_primary=True,
                source_type="UPLOAD_STAFF",
                match_level="EXACT_BRANDED_SKU",
                created_at=now,
            )
        )
        s.commit()
    return f"/api/v1/storefront/media/{media_pub}/thumb"


def test_cart_checkout_and_order_return_product_image_and_specs_without_private_fields(
    commerce_env: CommerceTestEnv,
) -> None:
    expected_thumb = _seed_media_and_specs(commerce_env)
    c = commerce_env.client
    cust = _login_customer(c, commerce_env.customer_a["email"], commerce_env.customer_a["password"])

    # 1. Cart view returns image_url, brand, pack_spec, category, and deduplicated specifications
    r_add = c.put(
        "/api/v1/storefront/cart/items",
        headers=cust,
        json={"product_sku": commerce_env.prod_sku, "quantity": 1},
    )
    assert r_add.status_code == 200, r_add.text
    cart_line = r_add.json()["items"][0]
    assert cart_line["image_url"] == expected_thumb
    assert cart_line["brand_name"] == "Lộc Trời"
    assert cart_line["pack_spec"] == "Túi 5 kg"
    assert cart_line["slug"] == commerce_env.prod_slug
    assert cart_line["specifications"]["Thương hiệu"] == "Lộc Trời"
    assert cart_line["specifications"]["Quy cách"] == "Túi 5 kg"
    assert cart_line["specifications"]["Xuất xứ"] == "Việt Nam"
    assert cart_line["specifications"]["Đơn vị bán"] == "túi"
    assert not (_FORBIDDEN_PRIVATE_KEYS & set(cart_line.keys()))

    # 2. Checkout preview (cart mode) returns image_url, slug, brand_name, pack_spec, and specifications
    r_prev = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust,
        json={
            "location_id": commerce_env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
        },
    )
    assert r_prev.status_code == 200, r_prev.text
    prev_line = r_prev.json()["lines"][0]
    assert prev_line["image_url"] == expected_thumb
    assert prev_line["slug"] == commerce_env.prod_slug
    assert prev_line["brand_name"] == "Lộc Trời"
    assert prev_line["pack_spec"] == "Túi 5 kg"
    assert prev_line["specifications"]["Xuất xứ"] == "Việt Nam"
    assert prev_line["specifications"]["Bảo quản"] == "Nơi khô ráo, thoáng mát"
    assert not (_FORBIDDEN_PRIVATE_KEYS & set(prev_line.keys()))

    # 3. Checkout preview (buy_now mode) also returns image_url & specifications
    r_bn_prev = c.post(
        "/api/v1/storefront/checkout/preview",
        headers=cust,
        json={
            "location_id": commerce_env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "buy_now_item": {"product_sku": commerce_env.prod_sku, "quantity": 1},
        },
    )
    assert r_bn_prev.status_code == 200, r_bn_prev.text
    bn_line = r_bn_prev.json()["lines"][0]
    assert bn_line["image_url"] == expected_thumb
    assert bn_line["specifications"]["Thương hiệu"] == "Lộc Trời"

    # 4. Placed order & GET /orders/{id} & GET /orders list all include image_url & specifications
    r_ord = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=cust,
        json={
            "location_id": commerce_env.loc_a_pub,
            "fulfillment_mode": "PICKUP_IN_STOCK",
            "idempotency_key": f"media_spec_{secrets.token_hex(6)}",
        },
    )
    assert r_ord.status_code == 201, r_ord.text
    ord_data = r_ord.json()
    oi = ord_data["items"][0]
    assert oi["image_url"] == expected_thumb
    assert oi["slug"] == commerce_env.prod_slug
    assert oi["brand_name"] == "Lộc Trời"
    assert oi["pack_spec"] == "Túi 5 kg"
    assert oi["specifications"]["Xuất xứ"] == "Việt Nam"
    assert not (_FORBIDDEN_PRIVATE_KEYS & set(oi.keys()))

    r_get = c.get(f"/api/v1/storefront/orders/{ord_data['order_id']}", headers=cust)
    assert r_get.status_code == 200
    assert r_get.json()["items"][0]["image_url"] == expected_thumb
    assert r_get.json()["items"][0]["specifications"]["Thương hiệu"] == "Lộc Trời"

    r_list = c.get("/api/v1/storefront/orders", headers=cust)
    assert r_list.status_code == 200
    assert r_list.json()[0]["items"][0]["image_url"] == expected_thumb

    # 5. If product is unpublished later, historical order safely omits image_url/slug while retaining specs
    with session_scope(commerce_env.settings) as s:
        prof = s.scalar(
            select(CommerceProductProfile).where(
                CommerceProductProfile.source_namespace == commerce_env.source_namespace,
                CommerceProductProfile.product_id == commerce_env.prod_id,
            )
        )
        assert prof is not None
        prof.is_published_online = False
        s.commit()

    r_after = c.get(f"/api/v1/storefront/orders/{ord_data['order_id']}", headers=cust)
    assert r_after.status_code == 200
    oi_after = r_after.json()["items"][0]
    assert oi_after["image_url"] is None
    assert oi_after["slug"] is None
    assert oi_after["specifications"]["Thương hiệu"] == "Lộc Trời"
    assert oi_after["specifications"]["Quy cách"] == "Túi 5 kg"
