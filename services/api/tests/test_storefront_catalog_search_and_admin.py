"""Real PostgreSQL tests for storefront instant search, media security, admin CMS, cart rules & RBAC."""

from __future__ import annotations

from datetime import date, timedelta
from dataclasses import replace
from decimal import Decimal
import io
import json
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.customer_auth import register_customer_account
from app.modules.commerce.models import (
    CommerceBankTransferRequest,
    CommerceBranchListing,
    CommerceOrder,
    CommerceProductMedia,
    CommerceProductProfile,
    CommerceStoreConfig,
)
from app.modules.commerce.search_utils import (
    build_product_search_text,
    extract_pack_spec_from_name,
    invalidate_catalog_cache,
)
from app.modules.inventory.models import StockBalance
from app.modules.marketing.models import MarketingCampaign, MarketingCampaignTarget
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product, ProductCategory, ProductVariant
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401

pytestmark = pytest.mark.postgres_integration


def _make_png_bytes(color: tuple[int, int, int], size: tuple[int, int] = (120, 120)) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", size, color)
    img.save(buf, format="PNG")
    return buf.getvalue()


def _seed_catalog_fixture(env: SalesPgTestContext, engine):
    ns = env.settings.sales_default_namespace
    with Session(engine) as session:
        admin = AuthUser(
            username="sf_admin",
            display_name="Admin Chuỗi",
            password_hash="unused-test-fixture",
            role="admin",
            is_admin=True,
            location_access_mode="ALL_LOCATIONS",
            is_active=True,
            must_change_password=False,
        )
        bm1 = AuthUser(
            username="sf_bm1",
            display_name="QL Chi nhánh 1",
            password_hash="unused-test-fixture",
            role="branch_manager",
            is_admin=False,
            location_access_mode="SCOPED",
            is_active=True,
            must_change_password=False,
        )
        session.add_all([admin, bm1])
        session.flush()

        loc1 = OrgLocation(
            public_id="loc_1111111111111111",
            source_namespace=ns,
            location_code="CH01",
            location_name="Cửa hàng An Bình",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        loc2 = OrgLocation(
            public_id="loc_2222222222222222",
            source_namespace=ns,
            location_code="CH02",
            location_name="Cửa hàng Bình Minh",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        session.add_all([loc1, loc2])
        session.flush()

        session.add(
            UserLocationMembership(
                user_id=bm1.id,
                location_id=loc1.id,
                source_namespace=ns,
                is_active=True,
            )
        )

        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        for loc in (loc1, loc2):
            session.add(
                CommerceStoreConfig(
                    source_namespace=ns,
                    location_id=loc.id,
                    is_online_enabled=True,
                    accepting_new_orders=True,
                    pickup_enabled=True,
                    delivery_enabled=True,
                    open_time_hhmm="07:30",
                    close_time_hhmm="21:30",
                    order_cutoff_hhmm="20:00",
                    prep_time_minutes=30,
                    pickup_hold_hours=48,
                    max_daily_online_orders=200,
                    base_shipping_fee_vnd=Decimal("20000"),
                    free_shipping_threshold_vnd=Decimal("300000"),
                    created_at=now,
                    updated_at=now,
                )
            )

        cat_rice = ProductCategory(
            public_id="cat_rice0000000001",
            source_namespace=ns,
            name="Gạo và ngũ cốc đóng gói",
            normalized_name="gao va ngu coc dong goi",
        )
        cat_drink = ProductCategory(
            public_id="cat_drnk0000000001",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="do uong",
        )
        session.add_all([cat_rice, cat_drink])
        session.flush()

        p_rice = Product(
            public_id="prod_rice00000001",
            source_namespace=ns,
            external_product_id="GAO-01",
            product_name="Gạo thơm túi 5kg",
            category_id=cat_rice.id,
            unit="túi",
            pack_spec="Túi 5 kg",
            search_text_normalized=build_product_search_text(
                product_name="Gạo thơm túi 5kg",
                sku="GAO-01",
                category_name=cat_rice.name,
                pack_spec="Túi 5 kg",
            ),
            selling_price=Decimal("147000"),
            cost_price=Decimal("110000"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_draft = Product(
            public_id="prod_draft0000001",
            source_namespace=ns,
            external_product_id="GAO-DRAFT",
            product_name="Gạo lứt nháp chưa xuất bản",
            category_id=cat_rice.id,
            unit="túi",
            pack_spec="Túi 1 kg",
            search_text_normalized=build_product_search_text(
                product_name="Gạo lứt nháp chưa xuất bản",
                sku="GAO-DRAFT",
                category_name=cat_rice.name,
            ),
            selling_price=Decimal("40000"),
            cost_price=Decimal("25000"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_inactive = Product(
            public_id="prod_inact0000001",
            source_namespace=ns,
            external_product_id="GAO-OFF",
            product_name="Gạo ngừng kinh doanh",
            category_id=cat_rice.id,
            unit="túi",
            search_text_normalized=build_product_search_text(
                product_name="Gạo ngừng kinh doanh",
                sku="GAO-OFF",
                category_name=cat_rice.name,
            ),
            selling_price=Decimal("50000"),
            cost_price=Decimal("30000"),
            currency="VND",
            status="INACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_var = Product(
            public_id="prod_var000000001",
            source_namespace=ns,
            external_product_id="DRK-VAR",
            product_name="Nước tinh khiết 500ml",
            category_id=cat_drink.id,
            unit="chai",
            pack_spec="Chai 500 ml",
            search_text_normalized=build_product_search_text(
                product_name="Nước tinh khiết 500ml",
                sku="DRK-VAR",
                category_name=cat_drink.name,
            ),
            selling_price=Decimal("5000"),
            cost_price=Decimal("3000"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add_all([p_rice, p_draft, p_inactive, p_var])
        session.flush()

        session.add(
            ProductVariant(
                public_id="var_pack60000000001",
                source_namespace=ns,
                product_id=p_var.id,
                variant_sku="DRK-VAR-L6",
                variant_name="Lốc 6 chai",
                selling_unit="lốc",
                unit_conversion_factor=Decimal("6.0000"),
                selling_price=Decimal("28000"),
                status="ACTIVE",
            )
        )

        session.add_all(
            [
                CommerceProductProfile(
                    source_namespace=ns,
                    product_id=p_rice.id,
                    slug="gao-thom-tui-5kg",
                    is_published_online=True,
                    is_featured=True,
                    min_order_qty=1,
                    max_order_qty=10,
                    qty_step=1,
                    specifications_json=json.dumps({"Quy cách": "Túi 5 kg"}, ensure_ascii=False),
                    published_at=now,
                    created_at=now,
                    updated_at=now,
                ),
                CommerceProductProfile(
                    source_namespace=ns,
                    product_id=p_draft.id,
                    slug="gao-lut-nhap",
                    is_published_online=False,
                    created_at=now,
                    updated_at=now,
                ),
                CommerceProductProfile(
                    source_namespace=ns,
                    product_id=p_inactive.id,
                    slug="gao-ngung-kd",
                    is_published_online=True,
                    published_at=now,
                    created_at=now,
                    updated_at=now,
                ),
                CommerceProductProfile(
                    source_namespace=ns,
                    product_id=p_var.id,
                    slug="nuoc-tinh-khiet-500ml",
                    is_published_online=True,
                    is_featured=False,
                    min_order_qty=2,
                    max_order_qty=12,
                    qty_step=2,
                    published_at=now,
                    created_at=now,
                    updated_at=now,
                ),
            ]
        )

        for loc, qty in ((loc1, 15), (loc2, 0)):
            session.add(
                StockBalance(
                    source_namespace=ns,
                    location_id=loc.id,
                    product_id=p_rice.id,
                    opening_quantity=qty,
                    posted_movements_net=0,
                    on_hand_quantity=qty,
                    reserved_quantity=0,
                    updated_at=now,
                )
            )
            var_qty = 20 if loc.id == loc1.id else 5
            session.add(
                StockBalance(
                    source_namespace=ns,
                    location_id=loc.id,
                    product_id=p_var.id,
                    opening_quantity=var_qty,
                    posted_movements_net=0,
                    on_hand_quantity=var_qty,
                    reserved_quantity=0,
                    updated_at=now,
                )
            )

        # Hide p_rice at loc2 via branch listing
        session.add(
            CommerceBranchListing(
                source_namespace=ns,
                location_id=loc2.id,
                product_id=p_rice.id,
                is_listed=False,
                allow_preorder_local=False,
                max_qty_per_order=10,
                created_at=now,
                updated_at=now,
            )
        )

        _, cust_token, _ = register_customer_account(
            session,
            settings=env.settings,
            email="khach.test@example.com",
            password="StrongPassword!123",
            full_name="Khách Kiểm Thử",
            phone="0909123456",
            client_ip="127.0.0.1",
            user_agent="pytest",
        )
        session.commit()

        admin_pub = AuthUserPublic(
            id=int(admin.id),
            username=admin.username,
            display_name=admin.display_name,
            role="admin",
            is_admin=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        bm1_pub = AuthUserPublic(
            id=int(bm1.id),
            username=bm1.username,
            display_name=bm1.display_name,
            role="branch_manager",
            is_admin=False,
            location_access_mode="SCOPED",
            must_change_password=False,
        )
        return {
            "ns": ns,
            "admin": admin_pub,
            "bm1": bm1_pub,
            "loc1": loc1.public_id,
            "loc2": loc2.public_id,
            "p_rice_pub": p_rice.public_id,
            "p_draft_pub": p_draft.public_id,
            "p_inactive_pub": p_inactive.public_id,
            "p_var_pub": p_var.public_id,
            "cust_token": cust_token,
        }


def test_storefront_search_media_security_cart_rbac_and_manual_transfer(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
):
    env = sales_pg_env
    settings = replace(
        env.settings,
        commerce_storage_dir=tmp_path / "commerce_media",
        bank_transfer_manual_enabled=True,
    )
    from sqlalchemy import create_engine

    engine = create_engine(env.scoped_dsn)
    fx = _seed_catalog_fixture(env, engine)
    invalidate_catalog_cache(fx["ns"])

    current_staff = fx["admin"]
    prev = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_current_user] = lambda: current_staff

    try:
        with TestClient(app) as client:
            # 1. Accent-insensitive Vietnamese search + SKU boost + LIKE escaping + limit cap + branch filter
            r_gao = client.get("/api/v1/storefront/catalog/suggest", params={"q": "gao", "location_id": fx["loc1"]})
            assert r_gao.status_code == 200, r_gao.text
            sug = r_gao.json()["suggestions"]
            assert [s["sku"] for s in sug] == ["GAO-01"]  # Excludes DRAFT and INACTIVE!
            assert "cost_price" not in json.dumps(r_gao.json())
            assert "margin" not in json.dumps(r_gao.json())

            # Branch 2 hides GAO-01
            r_gao_b2 = client.get("/api/v1/storefront/catalog/suggest", params={"q": "gao", "location_id": fx["loc2"]})
            assert r_gao_b2.status_code == 200
            assert r_gao_b2.json()["suggestions"] == []

            # LIKE metacharacters escaped safely
            r_pct = client.get("/api/v1/storefront/catalog/suggest", params={"q": "%_\\"})
            assert r_pct.status_code == 200
            assert r_pct.json()["suggestions"] == []

            # Cap > 10 rejected by query validation
            assert client.get("/api/v1/storefront/catalog/suggest", params={"q": "gao", "limit": 50}).status_code == 422

            # Zero internal fields leak on catalog list
            r_cat = client.get("/api/v1/storefront/catalog", params={"location_id": fx["loc1"], "sort_by": "featured"})
            assert r_cat.status_code == 200
            cat_json = json.dumps(r_cat.json())
            assert "cost_price" not in cat_json and "supplier" not in cat_json
            assert r_cat.json()["has_real_sales_data"] is False

            # 2. Media upload (fixed width/height!), SVG reject, unpublished leak 404, patch/reorder/promote, media-audit
            r_svg = client.post(
                f"/api/v1/commerce/admin/products/{fx['p_rice_pub']}/media",
                files={"file": ("evil.svg", b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>", "image/svg+xml")},
            )
            assert r_svg.status_code == 415

            png1 = _make_png_bytes((20, 120, 110))
            png2 = _make_png_bytes((220, 180, 60))
            r_up1 = client.post(
                f"/api/v1/commerce/admin/products/{fx['p_rice_pub']}/media",
                params={"alt_text": "Ảnh gạo 1", "is_primary": "true", "source_type": "AI_GENERATED_STUDIO"},
                files={"file": ("gao1.png", png1, "image/png")},
            )
            assert r_up1.status_code == 201, r_up1.text
            m1_id = r_up1.json()["media_id"]
            assert r_up1.json()["width"] == 120 and r_up1.json()["height"] == 120

            r_up2 = client.post(
                f"/api/v1/commerce/admin/products/{fx['p_rice_pub']}/media",
                params={"alt_text": "Ảnh gạo 2", "is_primary": "false"},
                files={"file": ("gao2.png", png2, "image/png")},
            )
            assert r_up2.status_code == 201
            m2_id = r_up2.json()["media_id"]

            # Draft product media upload -> MUST 404 on public storefront endpoint, 200 on admin endpoint!
            r_draft_up = client.post(
                f"/api/v1/commerce/admin/products/{fx['p_draft_pub']}/media",
                files={"file": ("draft.png", png1, "image/png")},
            )
            assert r_draft_up.status_code == 201
            m_draft_id = r_draft_up.json()["media_id"]
            assert client.get(f"/api/v1/storefront/media/{m_draft_id}/thumb").status_code == 404
            assert client.get(f"/api/v1/commerce/admin/media/{m_draft_id}/thumb").status_code == 200
            assert client.get(f"/api/v1/storefront/media/{m1_id}/thumb").status_code == 200

            # Media audit detects duplicate SHA-256 (png1 reused on p_rice & p_draft)
            r_audit = client.get("/api/v1/commerce/admin/media-audit")
            assert r_audit.status_code == 200
            assert r_audit.json()["summary"]["duplicate_sha256_groups_count"] >= 1

            # Reorder & delete primary -> auto-promotes m2
            r_re = client.put(
                f"/api/v1/commerce/admin/products/{fx['p_rice_pub']}/media/reorder",
                json={"media_ids": [m2_id, m1_id]},
            )
            assert r_re.status_code == 200
            r_del = client.delete(f"/api/v1/commerce/admin/products/{fx['p_rice_pub']}/media/{m1_id}")
            assert r_del.status_code == 200
            assert r_del.json()["promoted_primary_media_id"] == m2_id

            # Bulk action skips inactive SKU cleanly
            r_bulk = client.post(
                "/api/v1/commerce/admin/products/bulk-action",
                json={"product_refs": [fx["p_inactive_pub"], fx["p_rice_pub"]], "action": "PUBLISH"},
            )
            assert r_bulk.status_code == 200
            assert r_bulk.json()["updated_count"] == 1
            assert len(r_bulk.json()["skipped"]) == 1

            # 3. RBAC: branch_manager cannot edit chain profile or another branch's store config
            current_staff = fx["bm1"]
            assert (
                client.put(
                    f"/api/v1/commerce/admin/products/{fx['p_rice_pub']}/profile",
                    json={"slug": "hacked-slug", "is_published_online": False},
                ).status_code
                == 403
            )
            assert (
                client.put(
                    f"/api/v1/commerce/admin/stores/{fx['loc2']}/config",
                    json={"is_online_enabled": False},
                ).status_code
                == 403
            )
            current_staff = fx["admin"]

            # 4. Customer cart rules: mandatory variant + min_order_qty/step + price_changed
            cust_hdr = {"Authorization": f"Bearer {fx['cust_token']}"}
            assert (
                client.put(
                    "/api/v1/storefront/cart/items",
                    headers=cust_hdr,
                    json={"product_sku": "DRK-VAR", "quantity": 2},
                ).status_code
                == 422
            )
            assert (
                client.put(
                    "/api/v1/storefront/cart/items",
                    headers=cust_hdr,
                    json={"product_sku": "DRK-VAR", "variant_id": "var_pack60000000001", "quantity": 1},
                ).status_code
                == 422
            )
            r_add = client.put(
                "/api/v1/storefront/cart/items",
                headers=cust_hdr,
                json={"product_sku": "GAO-01", "quantity": 1},
            )
            assert r_add.status_code == 200, r_add.text

            # Price change detected on cart read
            with Session(engine) as s:
                prod_row = s.scalar(select(Product).where(Product.public_id == fx["p_rice_pub"]))
                prod_row.selling_price = Decimal("155000")
                s.commit()
            r_cart = client.get("/api/v1/storefront/cart", headers=cust_hdr)
            assert r_cart.status_code == 200
            line = r_cart.json()["items"][0]
            assert line["price_changed"] is True
            assert line["previous_unit_price_vnd"] == 147000
            assert line["unit_price_vnd"] == 155000

            # 5. Checkout & manual bank transfer MUST stay CUSTOMER_REPORTED / PENDING (never PAID, never deduct stock)
            r_ord = client.post(
                "/api/v1/storefront/checkout/orders",
                headers=cust_hdr,
                json={
                    "location_id": fx["loc1"],
                    "fulfillment_mode": "PICKUP_IN_STOCK",
                    "idempotency_key": "pytest_idemp_001",
                    "payment_method": "BANK_TRANSFER_MANUAL",
                },
            )
            assert r_ord.status_code == 201, r_ord.text
            order_id = r_ord.json()["order_id"]

            r_bt = client.post(f"/api/v1/storefront/orders/{order_id}/bank-transfer", headers=cust_hdr)
            assert r_bt.status_code == 200
            r_rep = client.post(
                f"/api/v1/storefront/orders/{order_id}/bank-transfer/report",
                headers=cust_hdr,
                json={"note": "Đã chuyển khoản thử nghiệm"},
            )
            assert r_rep.status_code == 200
            assert r_rep.json()["status"] == "CUSTOMER_REPORTED"

            with Session(engine) as s:
                ord_db = s.scalar(select(CommerceOrder).where(CommerceOrder.public_id == order_id))
                assert ord_db.payment_status == "PENDING"
                assert ord_db.order_status == "AWAITING_PAYMENT"
                btr_db = s.scalar(select(CommerceBankTransferRequest).where(CommerceBankTransferRequest.order_id == ord_db.id))
                assert btr_db.status == "CUSTOMER_REPORTED"
                sb = s.scalar(
                    select(StockBalance).where(
                        StockBalance.source_namespace == fx["ns"],
                        StockBalance.location_id == ord_db.fulfilling_location_id,
                        StockBalance.product_id == s.scalar(select(Product.id).where(Product.public_id == fx["p_rice_pub"])),
                    )
                )
                assert sb.on_hand_quantity == 15  # Never deducted on customer report!
                assert sb.reserved_quantity == 1
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)
        invalidate_catalog_cache(fx["ns"])


def test_extract_pack_spec_from_name_cases():
    cases = [
        ("Bánh quy bơ 120g", "gói", "Gói 120 g"),
        ("Bánh quy yến mạch 160g", "gói", "Gói 160 g"),
        ("Bánh gạo 150g", "gói", "Gói 150 g"),
        ("Bánh xốp 150g", "gói", "Gói 150 g"),
        ("Bánh quy hộp 350g", "hộp", "Hộp 350 g"),
        ("Mì ly 65g", "gói", "Ly 65 g"),
        ("Mì lốc 5 gói", "lốc", "Lốc 5 gói"),
        ("Bột giặt túi 800g", "túi", "Túi 800 g"),
        ("Xà phòng bánh 90g", "chai", "Bánh 90 g"),
        ("Hộp đựng đồ nhỏ chiếc", "chiếc", "Chiếc"),
        ("Nước tinh khiết 1.5l", "chai", "Chai 1.5 lít"),
        ("Sữa tươi hộp 1l", "hộp", "Hộp 1 lít"),
    ]
    for name, unit, expected in cases:
        assert extract_pack_spec_from_name(name, unit) == expected, f"{name} ({unit})"


def test_storefront_homepage_feed_promotions_skus_and_cms_banners(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
):
    env = sales_pg_env
    settings = replace(
        env.settings,
        commerce_storage_dir=tmp_path / "commerce_media_feed",
        bank_transfer_manual_enabled=True,
    )
    from sqlalchemy import create_engine

    engine = create_engine(env.scoped_dsn)
    fx = _seed_catalog_fixture(env, engine)
    invalidate_catalog_cache(fx["ns"])

    with Session(engine) as s:
        p_rice = s.scalar(select(Product).where(Product.public_id == fx["p_rice_pub"]))
        p_rice.brand_name = "Lúa Vàng Demo"
        cat_rice_id = p_rice.category_id
        # Add 6 more published products in the rice category to verify highlight + shelf dedup
        from datetime import datetime, timezone

        now = datetime.now(timezone.utc)
        for i in range(2, 8):
            extra = Product(
                public_id=f"prod_extra00000{i}",
                source_namespace=fx["ns"],
                external_product_id=f"GAO-0{i}",
                product_name=f"Gạo đặc sản số {i}",
                category_id=cat_rice_id,
                unit="túi",
                pack_spec="Túi 2 kg",
                search_text_normalized=build_product_search_text(
                    product_name=f"Gạo đặc sản số {i}",
                    sku=f"GAO-0{i}",
                    category_name="Gạo và ngũ cốc đóng gói",
                ),
                selling_price=Decimal("60000"),
                cost_price=Decimal("40000"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            s.add(extra)
            s.flush()
            s.add(
                CommerceProductProfile(
                    source_namespace=fx["ns"],
                    product_id=extra.id,
                    slug=f"gao-dac-san-{i}",
                    is_published_online=True,
                    is_featured=False,
                    display_order=i,
                    published_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )
        # Active online percentage promotion targeting DRK-VAR
        p_var = s.scalar(select(Product).where(Product.public_id == fx["p_var_pub"]))
        today = date.today()
        camp = MarketingCampaign(
            public_id="cmp_test_online_10",
            source_namespace=fx["ns"],
            campaign_code="PROMO10",
            campaign_name="Ưu đãi nước uống 10%",
            description="Giảm 10% nước tinh khiết",
            campaign_type="PERCENT_DISCOUNT",
            status="ACTIVE",
            start_date=today - timedelta(days=1),
            end_date=today + timedelta(days=2),
            discount_value=Decimal("10.00"),
            min_order_subtotal_vnd=Decimal("0"),
            location_scope_mode="ALL_LOCATIONS",
            target_scope_mode="PRODUCT",
            exposure_channel="IN_STORE_SIGNAGE",
        )
        s.add(camp)
        s.flush()
        s.add(
            MarketingCampaignTarget(
                public_id="ctgt_test_01",
                campaign_id=camp.id,
                target_type="PRODUCT",
                product_id=p_var.id,
            )
        )
        s.commit()

    current_staff = fx["admin"]
    prev = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_current_user] = lambda: current_staff

    try:
        with TestClient(app) as client:
            # 1. Homepage feed returns categories, real brands, active promos, and zero duplicate SKUs across shelves
            r_feed = client.get("/api/v1/storefront/homepage-feed", params={"location_id": fx["loc1"]})
            assert r_feed.status_code == 200, r_feed.text
            feed = r_feed.json()
            assert "cost_price" not in json.dumps(feed)
            assert any(b["name"] == "Lúa Vàng Demo" for b in feed["brands"])
            assert len(feed["active_promotions"]) == 1
            assert feed["active_promotions"][0]["items"][0]["sku"] == "DRK-VAR"
            # Sold online only as "Lốc 6 chai" (the cart refuses the bare product), so the card quotes that pack.
            assert feed["active_promotions"][0]["items"][0]["price_unit_label"] == "lốc"
            assert feed["active_promotions"][0]["items"][0]["original_price_vnd"] == 28000
            assert feed["active_promotions"][0]["items"][0]["selling_price_vnd"] == 25200
            assert feed["active_promotions"][0]["items"][0]["promo_discount_pct"] == 10

            hl_ids = {i["product_id"] for i in feed["highlight_items"]}
            shelf_ids = [i["product_id"] for sh in feed["category_shelves"] for i in sh["items"]]
            assert len(shelf_ids) == len(set(shelf_ids))
            assert hl_ids.isdisjoint(set(shelf_ids))

            # 2. Bounded ?skus= query returns only published ACTIVE SKUs (skips draft & inactive)
            r_skus = client.get(
                "/api/v1/storefront/catalog",
                params={"skus": "GAO-01,GAO-DRAFT,GAO-OFF,DRK-VAR", "location_id": fx["loc1"]},
            )
            assert r_skus.status_code == 200
            got_skus = {it["sku"] for it in r_skus.json()["items"]}
            assert got_skus == {"GAO-01", "DRK-VAR"}

            # 3. CMS banner upload RBAC + validation + public serving
            current_staff = fx["bm1"]
            png_bytes = _make_png_bytes((21, 128, 61), (320, 120))
            assert (
                client.post(
                    "/api/v1/commerce/admin/cms/banners/upload",
                    files={"file": ("banner.png", png_bytes, "image/png")},
                ).status_code
                == 403
            )
            current_staff = fx["admin"]
            assert (
                client.post(
                    "/api/v1/commerce/admin/cms/banners/upload",
                    files={"file": ("evil.svg", b"<svg></svg>", "image/svg+xml")},
                ).status_code
                == 415
            )
            r_bup = client.post(
                "/api/v1/commerce/admin/cms/banners/upload",
                files={"file": ("banner.png", png_bytes, "image/png")},
            )
            assert r_bup.status_code == 201, r_bup.text
            asset_name = r_bup.json()["asset_name"]
            r_get = client.get(f"/api/v1/storefront/cms-media/{asset_name}")
            assert r_get.status_code == 200
            assert r_get.headers["content-type"].startswith("image/webp")

            # 4. CMS draft validates relative links & image paths
            r_bad_cms = client.post(
                "/api/v1/commerce/admin/cms/drafts",
                json={
                    "content_key": "homepage",
                    "content_type": "HOMEPAGE_BLOCKS",
                    "title": "Bad link test",
                    "payload": {
                        "slides": [{"title": "X", "cta_href": "https://evil.example/phish"}],
                    },
                },
            )
            assert r_bad_cms.status_code == 422

            r_ok_cms = client.post(
                "/api/v1/commerce/admin/cms/drafts",
                json={
                    "content_key": "homepage",
                    "content_type": "HOMEPAGE_BLOCKS",
                    "title": "Good homepage v2",
                    "payload": {
                        "hero_title": "Mua sắm dễ dàng",
                        "slides": [
                            {
                                "id": "s1",
                                "title": "Mua sắm dễ dàng",
                                "cta_label": "Mua ngay",
                                "cta_href": "/products",
                                "desktop_image_url": r_bup.json()["storefront_url"],
                                "mobile_image_url": "/images/banners/hero-mobile-1.webp",
                            }
                        ],
                    },
                },
            )
            assert r_ok_cms.status_code == 201
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)
        invalidate_catalog_cache(fx["ns"])
