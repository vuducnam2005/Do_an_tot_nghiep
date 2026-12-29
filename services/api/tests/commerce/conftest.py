"""Shared isolated PostgreSQL fixtures for Commerce, VNPAY, Fulfillment, CSKH & Security regression tests."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import os
from pathlib import Path
import secrets

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, select, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import dispose_cached_engines, session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import bootstrap_admin_user, hash_password
from app.modules.commerce.customer_auth import register_customer_account
from app.modules.commerce.models import CommerceProductProfile, CommerceStoreConfig
from app.modules.inventory.models import StockBalance
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.sales.profiles import resolve_sales_source_profile
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

_API_DIR = Path(__file__).resolve().parents[2]
TEST_VNP_TMN = "TESTTMN1"
TEST_VNP_SECRET = "UnitTestOnlySecretKeyForVnpayCommerceV210NotReal000000"


@dataclass
class CommerceTestEnv:
    settings: Settings
    client: TestClient
    engine: Engine
    schema_name: str
    source_namespace: str
    admin_user: dict[str, str]
    bm_a_user: dict[str, str]
    bm_b_user: dict[str, str]
    staff_a_user: dict[str, str]
    customer_a: dict[str, str]
    customer_b: dict[str, str]
    loc_a_pub: str
    loc_b_pub: str
    loc_a_id: int
    loc_b_id: int
    prod_sku: str
    prod_slug: str
    prod_id: int
    prod_pub: str


def _make_alembic_config(connection, target_schema: str, dsn: str) -> Config:
    cfg = Config(str(_API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
    cfg.attributes["skip_logging_config"] = True
    cfg.attributes["connection"] = connection
    cfg.attributes["target_schema"] = target_schema
    cfg.attributes["database_url"] = dsn
    return cfg


def _login_staff(client: TestClient, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _login_customer(client: TestClient, email: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/storefront/auth/login", json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    token = r.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def commerce_env(tmp_path: Path) -> Iterator[CommerceTestEnv]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for real PostgreSQL commerce tests.")

    target = validate_test_database_url(raw_test_url, raw_app_url=os.getenv("DATABASE_URL", ""))
    run_id = secrets.token_hex(6)
    registry = OwnedSchemaRegistry()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    prev_overrides = app.dependency_overrides.copy()

    try:
        with admin_engine.connect() as conn:
            schema_name = create_owned_test_schema(
                conn,
                target=target,
                registry=registry,
                run_id=run_id,
                prefix="sales_test_",
            )
            command.upgrade(_make_alembic_config(conn, schema_name, target.dsn), "head")
            conn.commit()

        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        settings = Settings(
            database_url=scoped_dsn,
            lakehouse_dir=tmp_path / "lakehouse",
            metadata_dir=tmp_path / "metadata",
            messaging_storage_dir=tmp_path / "messaging",
            commerce_storage_dir=tmp_path / "commerce",
            cskh_storage_dir=tmp_path / "cskh",
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
            commerce_worker_enabled=False,
            vnpay_enabled=True,
            vnpay_env="sandbox",
            vnpay_live_enabled=False,
            vnpay_tmn_code=TEST_VNP_TMN,
            vnpay_hash_secret=TEST_VNP_SECRET,
            vnpay_return_url="http://127.0.0.1:3100/checkout/vnpay-return",
            commerce_payment_methods=("BANK_TRANSFER_MANUAL", "VNPAY"),
            commerce_bank_webhook_secret="UnitTestBankWebhookSecretKeyForHmacSha256_0123456789",
            source_secret_key="CommerceTestKeyForSecretEncryption0123456789ABCDEF=",
            storefront_app_origin="http://127.0.0.1:3100",
        )
        ns = resolve_sales_source_profile(settings).source_namespace
        now = datetime.now(timezone.utc)

        with session_scope(settings) as s:
            admin, _ = bootstrap_admin_user(s, username="owner_com", password="OwnerPassword!123", display_name="Chủ chuỗi")
            admin.must_change_password = False
            s.flush()
            bm_a = AuthUser(
                username="bm_store_a",
                display_name="Quản lý A",
                role="branch_manager",
                password_hash=hash_password("ManagerAPw!123"),
                is_active=True,
                is_admin=False,
                must_change_password=False,
                location_access_mode="SCOPED",
                created_at=now,
                updated_at=now,
            )
            bm_b = AuthUser(
                username="bm_store_b",
                display_name="Quản lý B",
                role="branch_manager",
                password_hash=hash_password("ManagerBPw!123"),
                is_active=True,
                is_admin=False,
                must_change_password=False,
                location_access_mode="SCOPED",
                created_at=now,
                updated_at=now,
            )
            staff_a = AuthUser(
                username="staff_store_a",
                display_name="Nhân viên A",
                role="branch_staff",
                password_hash=hash_password("StaffAPw!123"),
                is_active=True,
                is_admin=False,
                must_change_password=False,
                location_access_mode="SCOPED",
                created_at=now,
                updated_at=now,
            )
            s.add_all([bm_a, bm_b, staff_a])
            s.flush()

            loc_a = OrgLocation(
                public_id=f"loc_{secrets.token_hex(8)}",
                source_namespace=ns,
                location_code="CH-A",
                location_name="Cửa hàng Quận 1",
                location_type="STORE",
                region_name="TP. Hồ Chí Minh",
                address="12 Nguyễn Huệ, Quận 1",
                latitude=Decimal("10.7745000"),
                longitude=Decimal("106.7035000"),
                geo_verification_status="VERIFIED",
                geo_verified_at=now,
                status="ACTIVE",
                is_system_unknown=False,
                created_at=now,
                updated_at=now,
            )
            loc_b = OrgLocation(
                public_id=f"loc_{secrets.token_hex(8)}",
                source_namespace=ns,
                location_code="CH-B",
                location_name="Cửa hàng Quận 3",
                location_type="STORE",
                region_name="TP. Hồ Chí Minh",
                address="45 Võ Văn Tần, Quận 3",
                latitude=Decimal("10.7768000"),
                longitude=Decimal("106.6885000"),
                geo_verification_status="VERIFIED",
                geo_verified_at=now,
                status="ACTIVE",
                is_system_unknown=False,
                created_at=now,
                updated_at=now,
            )
            s.add_all([loc_a, loc_b])
            s.flush()

            s.add_all([
                UserLocationMembership(
                    user_id=bm_a.id, location_id=loc_a.id, source_namespace=ns, is_active=True, created_at=now, updated_at=now
                ),
                UserLocationMembership(
                    user_id=staff_a.id, location_id=loc_a.id, source_namespace=ns, is_active=True, created_at=now, updated_at=now
                ),
                UserLocationMembership(
                    user_id=bm_b.id, location_id=loc_b.id, source_namespace=ns, is_active=True, created_at=now, updated_at=now
                ),
            ])

            for loc in (loc_a, loc_b):
                s.add(
                    CommerceStoreConfig(
                        source_namespace=ns,
                        location_id=loc.id,
                        is_online_enabled=True,
                        accepting_new_orders=True,
                        pickup_enabled=True,
                        delivery_enabled=True,
                        open_time_hhmm="08:00",
                        close_time_hhmm="22:00",
                        order_cutoff_hhmm="21:00",
                        prep_time_minutes=30,
                        pickup_hold_hours=48,
                        max_daily_online_orders=100,
                        base_shipping_fee_vnd=Decimal("25000"),
                        delivery_districts_json='["Quận 1", "Quận 3"]',
                        created_at=now,
                        updated_at=now,
                    )
                )

            cat = ProductCategory(
                public_id=f"cat_{secrets.token_hex(8)}",
                source_namespace=ns,
                name="Đồ uống",
                normalized_name="do uong",
                created_at=now,
                updated_at=now,
            )
            s.add(cat)
            s.flush()

            prod = Product(
                public_id=f"prd_{secrets.token_hex(8)}",
                source_namespace=ns,
                external_product_id="SKU-CAFE-01",
                product_name="Cà phê rang xay 500g",
                category_id=cat.id,
                unit="Gói",
                selling_price=Decimal("120000"),
                cost_price=Decimal("70000"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
                created_at=now,
                updated_at=now,
            )
            s.add(prod)
            s.flush()

            s.add(
                InventoryItem(
                    product_id=prod.id,
                    source_namespace=ns,
                    on_hand_quantity=6,
                    updated_at=now,
                )
            )
            s.add(
                CommerceProductProfile(
                    source_namespace=ns,
                    product_id=prod.id,
                    slug="ca-phe-rang-xay-500g",
                    is_published_online=True,
                    is_featured=True,
                    allow_preorder=True,
                    short_description="Cà phê nguyên chất rang mộc.",
                    tax_rate_pct=Decimal("0"),
                    created_at=now,
                    updated_at=now,
                )
            )
            # Store A has 1 unit left (great for concurrency race!), Store B has 5 units.
            s.add_all([
                StockBalance(
                    source_namespace=ns,
                    location_id=loc_a.id,
                    product_id=prod.id,
                    opening_quantity=1,
                    posted_movements_net=0,
                    on_hand_quantity=1,
                    reserved_quantity=0,
                    updated_at=now,
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=loc_b.id,
                    product_id=prod.id,
                    opening_quantity=5,
                    posted_movements_net=0,
                    on_hand_quantity=5,
                    reserved_quantity=0,
                    updated_at=now,
                ),
            ])
            s.commit()

            register_customer_account(
                s, settings=settings, email="cust_a@example.test", password="CustomerAPw!123", full_name="Khách A", phone="0901000001"
            )
            register_customer_account(
                s, settings=settings, email="cust_b@example.test", password="CustomerBPw!123", full_name="Khách B", phone="0901000002"
            )
            loc_a_pub, loc_b_pub = loc_a.public_id, loc_b.public_id
            loc_a_id, loc_b_id = int(loc_a.id), int(loc_b.id)
            prod_id, prod_pub = int(prod.id), prod.public_id

        app.dependency_overrides[get_settings] = lambda: settings
        with TestClient(app) as client:
            yield CommerceTestEnv(
                settings=settings,
                client=client,
                engine=admin_engine,
                schema_name=schema_name,
                source_namespace=ns,
                admin_user={"username": "owner_com", "password": "OwnerPassword!123", **_login_staff(client, "owner_com", "OwnerPassword!123")},
                bm_a_user={"username": "bm_store_a", "password": "ManagerAPw!123", **_login_staff(client, "bm_store_a", "ManagerAPw!123")},
                bm_b_user={"username": "bm_store_b", "password": "ManagerBPw!123", **_login_staff(client, "bm_store_b", "ManagerBPw!123")},
                staff_a_user={"username": "staff_store_a", "password": "StaffAPw!123", **_login_staff(client, "staff_store_a", "StaffAPw!123")},
                customer_a={"email": "cust_a@example.test", "password": "CustomerAPw!123", **_login_customer(client, "cust_a@example.test", "CustomerAPw!123")},
                customer_b={"email": "cust_b@example.test", "password": "CustomerBPw!123", **_login_customer(client, "cust_b@example.test", "CustomerBPw!123")},
                loc_a_pub=loc_a_pub,
                loc_b_pub=loc_b_pub,
                loc_a_id=loc_a_id,
                loc_b_id=loc_b_id,
                prod_sku="SKU-CAFE-01",
                prod_slug="ca-phe-rang-xay-500g",
                prod_id=prod_id,
                prod_pub=prod_pub,
            )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev_overrides)
        dispose_cached_engines()
        if schema_name is not None:
            with admin_engine.connect() as cleanup_conn:
                if registry.is_owned(run_id, target, schema_name):
                    tbls = [
                        str(r[0])
                        for r in cleanup_conn.execute(
                            text("SELECT tablename FROM pg_tables WHERE schemaname = :s"),
                            {"s": schema_name},
                        ).fetchall()
                    ]
                    for i in range(0, len(tbls), 20):
                        chunk = ", ".join(f'"{schema_name}"."{t}"' for t in tbls[i : i + 20])
                        cleanup_conn.execute(text(f"DROP TABLE IF EXISTS {chunk} CASCADE"))
                        cleanup_conn.commit()
                drop_owned_test_schema(
                    cleanup_conn,
                    target=target,
                    registry=registry,
                    run_id=run_id,
                    schema_name=schema_name,
                )
        admin_engine.dispose()
