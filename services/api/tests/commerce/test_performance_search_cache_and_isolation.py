"""PostgreSQL integration tests for performance indexes, Vietnamese search, Sale suggest pricing, cache invalidation & branch isolation."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import get_engine
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceProductProfile,
    CommerceStoreConfig,
)
from app.modules.commerce.search_utils import (
    build_product_search_text,
    invalidate_catalog_cache,
)
from app.modules.inventory.models import StockBalance
from app.modules.marketing.models import MarketingCampaign, MarketingCampaignTarget
from app.modules.organization.models import OrgLocation
from app.modules.products.models import InventoryItem, Product, ProductCategory
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401

pytestmark = pytest.mark.postgres_integration


def _admin_public(user_id: int) -> AuthUserPublic:
    return AuthUserPublic(
        id=user_id,
        username="perf_admin",
        display_name="Quản trị hiệu năng",
        role="admin",
        is_admin=True,
        must_change_password=False,
        location_access_mode="ALL_LOCATIONS",
    )


def test_migration_0060_indexes_and_health_readiness(sales_pg_env: SalesPgTestContext) -> None:
    expected_indexes = {
        "ix_products_search_norm_trgm",
        "ix_com_profile_keywords_trgm",
        "ix_com_branch_listing_ns_prod",
    }
    preexisting_catalog_indexes = {
        "ix_com_prod_profile_ns_pub_feat",
        "ix_com_media_product_sort",
    }
    api_root = Path(__file__).resolve().parents[2]
    mig_engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with mig_engine.connect() as mig_conn:
            mig_conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            mig_conn.commit()
            found = {
                str(r[0])
                for r in mig_conn.execute(
                    text(
                        "SELECT indexname FROM pg_indexes "
                        "WHERE schemaname = current_schema() "
                        "AND indexname = ANY(:names)"
                    ),
                    {"names": list(expected_indexes | preexisting_catalog_indexes)},
                ).fetchall()
            }
            mig_conn.commit()
            assert (expected_indexes | preexisting_catalog_indexes).issubset(found)

            alembic_cfg = Config(str(api_root / "alembic.ini"))
            alembic_cfg.set_main_option("script_location", str(api_root / "migrations"))
            alembic_cfg.attributes["skip_logging_config"] = True
            alembic_cfg.attributes["connection"] = mig_conn
            alembic_cfg.attributes["target_schema"] = sales_pg_env.schema_name
            alembic_cfg.attributes["database_url"] = sales_pg_env.scoped_dsn

            command.downgrade(alembic_cfg, "20261226_0059")
            mig_conn.commit()
            after_down = {
                str(r[0])
                for r in mig_conn.execute(
                    text(
                        "SELECT indexname FROM pg_indexes "
                        "WHERE schemaname = current_schema() "
                        "AND indexname = ANY(:names)"
                    ),
                    {"names": list(expected_indexes)},
                ).fetchall()
            }
            mig_conn.commit()
            assert after_down == set()

            command.upgrade(alembic_cfg, "head")
            mig_conn.commit()
            after_up = {
                str(r[0])
                for r in mig_conn.execute(
                    text(
                        "SELECT indexname FROM pg_indexes "
                        "WHERE schemaname = current_schema() "
                        "AND indexname = ANY(:names)"
                    ),
                    {"names": list(expected_indexes)},
                ).fetchall()
            }
            mig_conn.commit()
            assert expected_indexes.issubset(after_up)
    finally:
        mig_engine.dispose()

    from app.modules.ops.telemetry import evaluate_dependency_readiness

    probe = evaluate_dependency_readiness(sales_pg_env.settings)
    assert probe.readiness_status in ("READY", "DEGRADED")
    by_comp = {c.component: c.status for c in probe.checks}
    assert by_comp["operational_db"] == "HEALTHY"
    assert by_comp["schema_alignment"] == "HEALTHY"


def test_suggest_vietnamese_promo_pricing_cache_invalidation_and_branch_scope(
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = get_engine(sales_pg_env.settings.database_url)
    ns = sales_pg_env.settings.sales_default_namespace
    invalidate_catalog_cache()
    now = datetime.now(timezone.utc)
    today_vn = (now + timedelta(hours=7)).date()

    with Session(engine) as session:
        admin = AuthUser(
            username="perf_admin",
            display_name="Quản trị hiệu năng",
            password_hash="unused-test-fixture",
            role="admin",
            is_admin=True,
            location_access_mode="ALL_LOCATIONS",
            is_active=True,
            must_change_password=False,
        )
        session.add(admin)
        session.flush()
        admin_id = int(admin.id)

        loc1 = OrgLocation(
            public_id="loc_perf1111111111",
            source_namespace=ns,
            location_code="HN01",
            location_name="Cơ sở Hoàn Kiếm",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        loc2 = OrgLocation(
            public_id="loc_perf2222222222",
            source_namespace=ns,
            location_code="HN02",
            location_name="Cơ sở Cầu Giấy",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        session.add_all([loc1, loc2])
        session.flush()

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
                    order_cutoff_hhmm="20:30",
                    prep_time_minutes=30,
                    pickup_hold_hours=48,
                    max_daily_online_orders=200,
                    base_shipping_fee_vnd=Decimal("0"),
                    created_at=now,
                    updated_at=now,
                )
            )

        cat_drink = ProductCategory(
            public_id="cat_perfdrk0000001",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="do uong",
        )
        session.add(cat_drink)
        session.flush()

        p_water = Product(
            public_id="prd_perfwater00001",
            source_namespace=ns,
            external_product_id="DA22-P-0001",
            product_name="Nước khoáng thiên nhiên lốc 6 chai 500ml",
            brand_name="LaVie",
            pack_spec="Lốc 6 chai 500 ml",
            category_id=cat_drink.id,
            unit="lốc",
            search_text_normalized=build_product_search_text(
                product_name="Nước khoáng thiên nhiên lốc 6 chai 500ml",
                sku="DA22-P-0001",
                category_name="Đồ uống",
                brand_name="LaVie",
                pack_spec="Lốc 6 chai 500 ml",
            ),
            selling_price=Decimal("30000"),
            cost_price=Decimal("20000"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_hidden = Product(
            public_id="prd_perfhidden0001",
            source_namespace=ns,
            external_product_id="DA22-P-9999",
            product_name="Nước ép nội bộ chưa xuất bản 500ml",
            category_id=cat_drink.id,
            unit="chai",
            search_text_normalized=build_product_search_text(
                product_name="Nước ép nội bộ chưa xuất bản 500ml",
                sku="DA22-P-9999",
                category_name="Đồ uống",
            ),
            selling_price=Decimal("45000"),
            cost_price=Decimal("28000"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add_all([p_water, p_hidden])
        session.flush()

        session.add_all(
            [
                InventoryItem(
                    product_id=p_water.id,
                    source_namespace=ns,
                    on_hand_quantity=50,
                    updated_at=now,
                ),
                InventoryItem(
                    product_id=p_hidden.id,
                    source_namespace=ns,
                    on_hand_quantity=20,
                    updated_at=now,
                ),
                CommerceProductProfile(
                    source_namespace=ns,
                    product_id=p_water.id,
                    slug="nuoc-khoang-thien-nhien-loc-6-500ml",
                    is_published_online=True,
                    is_featured=True,
                    allow_preorder=False,
                    short_description="Nước khoáng lốc 6 chai 500ml",
                    specifications_json="{}",
                    created_at=now,
                    updated_at=now,
                ),
                CommerceProductProfile(
                    source_namespace=ns,
                    product_id=p_hidden.id,
                    slug="nuoc-ep-noi-bo-chua-xuat-ban",
                    is_published_online=False,
                    is_featured=False,
                    allow_preorder=False,
                    specifications_json="{}",
                    created_at=now,
                    updated_at=now,
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=loc1.id,
                    product_id=p_water.id,
                    opening_quantity=35,
                    posted_movements_net=0,
                    on_hand_quantity=35,
                    reserved_quantity=0,
                    inbound_in_transit_quantity=0,
                    updated_at=now,
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=loc2.id,
                    product_id=p_water.id,
                    opening_quantity=15,
                    posted_movements_net=0,
                    on_hand_quantity=15,
                    reserved_quantity=0,
                    inbound_in_transit_quantity=0,
                    updated_at=now,
                ),
                # Explicitly delist p_water at loc2 to verify branch listing isolation in suggest & catalog!
                CommerceBranchListing(
                    source_namespace=ns,
                    location_id=loc2.id,
                    product_id=p_water.id,
                    is_listed=False,
                    max_qty_per_order=20,
                    allow_preorder_local=False,
                    created_at=now,
                    updated_at=now,
                ),
            ]
        )

        camp = MarketingCampaign(
            public_id="mcamp_perfsale0001",
            source_namespace=ns,
            campaign_code="SALE_NUOC_10",
            campaign_name="Ưu đãi Nước uống 10%",
            description="Giảm 10% nước uống",
            campaign_type="PERCENT_DISCOUNT",
            status="ACTIVE",
            start_date=today_vn - timedelta(days=1),
            end_date=today_vn + timedelta(days=5),
            discount_value=Decimal("10.00"),
            min_order_subtotal_vnd=Decimal("0"),
            location_scope_mode="ALL_LOCATIONS",
            target_scope_mode="PRODUCT",
            exposure_channel="IN_STORE_SIGNAGE",
        )
        session.add(camp)
        session.flush()
        session.add(
            MarketingCampaignTarget(
                public_id="ctgt_perf_nuoc_01",
                campaign_id=camp.id,
                target_type="PRODUCT",
                product_id=p_water.id,
            )
        )
        session.commit()

    app.dependency_overrides[get_settings] = lambda: sales_pg_env.settings
    app.dependency_overrides[get_current_user] = lambda: _admin_public(admin_id)
    try:
        with TestClient(app) as client:
            ready_http = client.get("/health/ready")
            assert ready_http.status_code == 200
            ready_map = {c["component"]: c["status"] for c in ready_http.json()["checks"]}
            assert ready_map["operational_db"] == "HEALTHY"
            assert ready_map["schema_alignment"] == "HEALTHY"

            # 1. Accent-folded Vietnamese, pack spec, capacity, and SKU queries all hit & include active 10% Sale price (27,000 VND)
            for query_term in ("nước", "nuoc", "500ml", "lốc 6", "DA22-P-0001"):
                r = client.get(
                    "/api/v1/storefront/catalog/suggest",
                    params={"q": query_term, "location_id": "loc_perf1111111111", "limit": 8},
                )
                assert r.status_code == 200
                data = r.json()
                skus = [item["sku"] for item in data["suggestions"]]
                assert "DA22-P-0001" in skus
                assert "DA22-P-9999" not in skus  # Unpublished product never leaked!
                hit = next(item for item in data["suggestions"] if item["sku"] == "DA22-P-0001")
                assert hit["selling_price_vnd"] == 27000
                assert hit["original_price_vnd"] == 30000
                assert hit["promo_discount_pct"] == 10
                assert hit["sellable_qty"] == 35

            # 2. Branch isolation: loc2 delisted p_water -> must NOT appear for loc_perf2222222222
            r_loc2 = client.get(
                "/api/v1/storefront/catalog/suggest",
                params={"q": "nước", "location_id": "loc_perf2222222222", "limit": 8},
            )
            assert r_loc2.status_code == 200
            assert [item["sku"] for item in r_loc2.json()["suggestions"]] == []

            # 3. LIKE metacharacter escaping (`%` and `_` must not wildcard-dump catalog)
            r_wild = client.get("/api/v1/storefront/catalog/suggest", params={"q": "%%%"})
            assert r_wild.status_code == 200
            assert r_wild.json()["suggestions"] == []

            # 4. Warm PUBLIC_CATALOG_CACHE on catalog & homepage-feed, then mutate price via Retail /api/v1/products!
            cat_before = client.get(
                "/api/v1/storefront/catalog",
                params={"q": "nuoc", "location_id": "loc_perf1111111111"},
            )
            assert cat_before.status_code == 200
            assert cat_before.json()["items"][0]["selling_price_vnd"] == 27000

            # Retail accent-insensitive search (/api/v1/products?q=nuoc) finds "Nước khoáng..."
            retail_search = client.get("/api/v1/products", params={"q": "nuoc"})
            assert retail_search.status_code == 200
            assert retail_search.json()["total"] == 2

            # Update base selling_price from 30,000 -> 40,000 via Retail API (/api/v1/products/{id})
            patch_res = client.patch(
                "/api/v1/products/prd_perfwater00001",
                json={
                    "selling_price": "40000",
                    "price_change_reason": "Điều chỉnh giá kiểm thử cache invalidation",
                },
            )
            assert patch_res.status_code == 200

            # Both suggest and catalog must immediately reflect 40,000 * 90% = 36,000 VND (zero stale cache!)
            sug_after = client.get(
                "/api/v1/storefront/catalog/suggest",
                params={"q": "nước", "location_id": "loc_perf1111111111"},
            )
            assert sug_after.status_code == 200
            assert sug_after.json()["suggestions"][0]["selling_price_vnd"] == 36000
            assert sug_after.json()["suggestions"][0]["original_price_vnd"] == 40000

            cat_after = client.get(
                "/api/v1/storefront/catalog",
                params={"q": "nước", "location_id": "loc_perf1111111111"},
            )
            assert cat_after.status_code == 200
            assert cat_after.json()["items"][0]["selling_price_vnd"] == 36000

            # 5. Admin products SQL filter & media-audit single-pass directory scan work accurately
            adm_prods = client.get(
                "/api/v1/commerce/admin/products",
                params={"q": "nuoc", "published_status": "published"},
            )
            assert adm_prods.status_code == 200
            adm_body = adm_prods.json()
            assert adm_body["total"] == 1
            assert adm_body["items"][0]["sku"] == "DA22-P-0001"
            assert adm_body["summary_counts"]["total"] == 2
            assert adm_body["summary_counts"]["published"] == 1

            adm_audit = client.get("/api/v1/commerce/admin/media-audit")
            assert adm_audit.status_code == 200
            assert adm_audit.json()["summary"]["missing_image_published_count"] == 1
    finally:
        app.dependency_overrides.clear()
