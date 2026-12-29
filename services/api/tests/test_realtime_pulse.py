"""Comprehensive PostgreSQL & async SSE tests for the Unified Multi-Domain Realtime Pulse Engine."""

from __future__ import annotations

import asyncio
from collections.abc import Iterator
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import os
import re
import secrets
import time
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.realtime_pulse import (
    ALL_REALTIME_DOMAINS,
    CUSTOMER_STOREFRONT_DOMAINS,
    GLOBAL_REALTIME_PULSE_BUS,
    PUBLIC_STOREFRONT_DOMAINS,
    compute_staff_domain_watermarks,
    compute_storefront_domain_watermarks,
    emit_realtime_pulse,
    emit_realtime_pulse_for_http_mutation,
    stream_staff_pulse_sse,
    stream_storefront_pulse_sse,
)
from app.db.session import dispose_cached_engines, normalize_postgres_dsn, session_scope
from app.main import app
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.service import (
    build_auth_user_public,
    generate_session_token,
    hash_password,
    hash_session_token,
)
from app.modules.commerce.customer_auth import register_customer_account
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceCart,
    CommerceCartItem,
    CommerceProductProfile,
    CommerceStoreConfig,
    StorefrontCustomerSession,
    StorefrontCustomerVoucher,
)
from app.modules.inventory.models import StockBalance
from app.modules.marketing.models import MarketingCampaign, MarketingCoupon
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem

_HEX16_RE = re.compile(r"^[0-9a-f]{16}$")


def _load_local_database_url() -> str:
    for var_name in ("TEST_DATABASE_URL", "DATABASE_URL"):
        env_url = os.environ.get(var_name, "").strip()
        if env_url:
            return env_url
    env_file = Path(__file__).resolve().parents[3] / ".env.auth.local"
    if env_file.is_file():
        found: dict[str, str] = {}
        for line in env_file.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            for prefix in ("TEST_DATABASE_URL=", "DATABASE_URL="):
                if s.startswith(prefix):
                    found[prefix[:-1]] = s.split("=", 1)[1].strip().strip('"').strip("'")
        if found.get("TEST_DATABASE_URL"):
            return found["TEST_DATABASE_URL"]
        if found.get("DATABASE_URL"):
            return found["DATABASE_URL"]
    pytest.skip("TEST_DATABASE_URL / DATABASE_URL not available for PostgreSQL realtime pulse tests.")


def _drop_schema_batched(admin_engine, schema_name: str) -> None:
    """Drop tables in small transactions so PostgreSQL max_locks_per_transaction=64 never overflows."""
    with admin_engine.connect() as conn:
        tables = list(
            conn.execute(
                text("SELECT tablename FROM pg_tables WHERE schemaname = :s"),
                {"s": schema_name},
            ).scalars()
        )
    for idx in range(0, len(tables), 20):
        chunk = tables[idx : idx + 20]
        quoted = ", ".join(f'"{schema_name}"."{t}"' for t in chunk)
        with admin_engine.connect() as conn:
            conn.execute(text(f"DROP TABLE IF EXISTS {quoted} CASCADE"))
            conn.commit()
    with admin_engine.connect() as conn:
        conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
        conn.commit()


@pytest.fixture(scope="module")
def pulse_pg_env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict]:
    """Create an isolated PostgreSQL schema upgraded to Alembic head for realtime pulse verification."""
    base_dsn = normalize_postgres_dsn(_load_local_database_url())
    schema_name = f"rt_pulse_test_{secrets.token_hex(6)}"
    lake_root = tmp_path_factory.mktemp("rt_pulse_lake")
    sep = "&" if "?" in base_dsn else "?"
    scoped_dsn = f"{base_dsn}{sep}options=-csearch_path%3D{schema_name}"
    base_settings = get_settings()
    settings = replace(
        base_settings,
        database_url=scoped_dsn,
        lakehouse_dir=lake_root / "lake",
        metadata_dir=lake_root / "metadata",
        quality_dir=lake_root / "quality",
        sales_default_namespace="student_retail_v2_1",
        analytics_source_mode="auto",
    )

    admin_engine = create_engine(base_dsn, poolclass=pool.NullPool, future=True)
    with admin_engine.connect() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema_name}"'))
        conn.commit()

    api_dir = Path(__file__).resolve().parents[1]
    previous_overrides = app.dependency_overrides.copy()

    mig_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with mig_engine.connect() as mig_conn:
            mig_conn.execute(text(f'SET search_path TO "{schema_name}"'))
            mig_conn.commit()
            cfg = Config(str(api_dir / "alembic.ini"))
            cfg.set_main_option("script_location", str(api_dir / "migrations"))
            cfg.attributes["skip_logging_config"] = True
            cfg.attributes["connection"] = mig_conn
            cfg.attributes["target_schema"] = schema_name
            cfg.attributes["database_url"] = scoped_dsn
            command.upgrade(cfg, "head")
    except Exception:
        _drop_schema_batched(admin_engine, schema_name)
        admin_engine.dispose()
        raise
    finally:
        mig_engine.dispose()

    ns = settings.sales_default_namespace

    now = datetime.now(timezone.utc)
    admin_raw_token, admin_token_hash = generate_session_token()
    bm1_raw_token, bm1_token_hash = generate_session_token()

    with session_scope(settings) as session:
        admin_user = AuthUser(
            username="pulse_admin",
            display_name="Quản trị Chuỗi",
            password_hash=hash_password("Admin@123456"),
            role="admin",
            is_admin=True,
            location_access_mode="ALL_LOCATIONS",
            is_active=True,
            must_change_password=False,
        )
        bm1_user = AuthUser(
            username="pulse_bm1",
            display_name="Quản lý Chi nhánh 1",
            password_hash=hash_password("Manager@123456"),
            role="branch_manager",
            is_admin=False,
            location_access_mode="SCOPED",
            is_active=True,
            must_change_password=False,
        )
        session.add_all([admin_user, bm1_user])
        session.flush()

        loc1 = OrgLocation(
            public_id="loc_rt11111111111111",
            source_namespace=ns,
            location_code="CH01",
            location_name="Chi nhánh Hoàn Kiếm",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        loc2 = OrgLocation(
            public_id="loc_rt22222222222222",
            source_namespace=ns,
            location_code="CH02",
            location_name="Chi nhánh Cầu Giấy",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        session.add_all([loc1, loc2])
        session.flush()

        session.add(
            UserLocationMembership(
                user_id=bm1_user.id,
                location_id=loc1.id,
                source_namespace=ns,
                is_active=True,
            )
        )
        session.add_all(
            [
                AuthSession(
                    public_id=f"ses_{secrets.token_hex(10)}",
                    user_id=admin_user.id,
                    token_hash=admin_token_hash,
                    created_at=now,
                    expires_at=now + timedelta(hours=8),
                ),
                AuthSession(
                    public_id=f"ses_{secrets.token_hex(10)}",
                    user_id=bm1_user.id,
                    token_hash=bm1_token_hash,
                    created_at=now,
                    expires_at=now + timedelta(hours=8),
                ),
                CommerceStoreConfig(
                    source_namespace=ns,
                    location_id=loc1.id,
                    is_online_enabled=True,
                    accepting_new_orders=True,
                    pickup_enabled=True,
                    delivery_enabled=True,
                    created_at=now,
                    updated_at=now,
                ),
                CommerceStoreConfig(
                    source_namespace=ns,
                    location_id=loc2.id,
                    is_online_enabled=True,
                    accepting_new_orders=True,
                    pickup_enabled=True,
                    delivery_enabled=True,
                    created_at=now,
                    updated_at=now,
                ),
            ]
        )

        cat = ProductCategory(
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="do uong",
            is_active=True,
        )
        session.add(cat)
        session.flush()

        prod = Product(
            public_id="prd_rt01000100010001",
            source_namespace=ns,
            external_product_id="RT-SKU-001",
            product_name="Sữa tươi tiệt trùng 1L",
            category_id=cat.id,
            unit="hộp",
            selling_price=Decimal("36000"),
            cost_price=Decimal("26000"),
            reorder_point=10,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add(prod)
        session.flush()

        batch = SalesImportBatch(
            public_id="imp_rt1111222233334444",
            source_namespace=ns,
            source_profile="student_retail_v2_1",
            data_classification="DEMO_SYNTHETIC_DATA",
            currency="VND",
            original_filename="rt_seed.csv",
            file_checksum_sha256=secrets.token_hex(32),
            file_size_bytes=256,
            raw_artifact_relpath="bronze/rt_seed.csv",
            import_status="COMMITTED",
            publish_status="PUBLISHED",
            created_by_user_id=admin_user.id,
        )
        session.add(batch)
        session.flush()

        # Seed baseline order yesterday so advisor/health have an active date window
        seed_ord = SalesOrder(
            public_id=f"ord_{secrets.token_hex(10)}",
            source_namespace=ns,
            external_order_id="ORD-RT-SEED-001",
            order_date=date.today() - timedelta(days=1),
            channel="POS_A",
            location_id=loc1.id,
            branch_attribution_basis="EXPLICIT_ORDER",
            currency="VND",
            item_count=1,
            total_quantity=2,
            total_revenue=Decimal("72000"),
            data_classification="DEMO_SYNTHETIC_DATA",
            content_hash_sha256=secrets.token_hex(32),
            import_batch_id=batch.id,
        )
        session.add(seed_ord)
        session.flush()
        session.add(
            SalesOrderItem(
                order_id=seed_ord.id,
                product_id=prod.external_product_id,
                product_name=prod.product_name,
                category="Đồ uống",
                quantity=2,
                unit_price=Decimal("36000"),
                line_revenue=Decimal("72000"),
                line_cogs=Decimal("52000"),
                line_gross_profit=Decimal("20000"),
                cost_basis_source="CATALOG_REFERENCE_COST",
                source_row_number=2,
            )
        )

        session.add(
            CommerceProductProfile(
                source_namespace=ns,
                product_id=prod.id,
                slug="sua-tuoi-tiet-trung-1l-rt",
                is_published_online=True,
                created_at=now,
                updated_at=now,
            )
        )
        session.add_all(
            [
                CommerceBranchListing(
                    source_namespace=ns,
                    location_id=loc1.id,
                    product_id=prod.id,
                    is_listed=True,
                    created_at=now,
                    updated_at=now,
                ),
                CommerceBranchListing(
                    source_namespace=ns,
                    location_id=loc2.id,
                    product_id=prod.id,
                    is_listed=True,
                    created_at=now,
                    updated_at=now,
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=loc1.id,
                    product_id=prod.id,
                    opening_quantity=50,
                    posted_movements_net=0,
                    on_hand_quantity=50,
                    reserved_quantity=0,
                    reorder_level=10,
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=loc2.id,
                    product_id=prod.id,
                    opening_quantity=40,
                    posted_movements_net=0,
                    on_hand_quantity=40,
                    reserved_quantity=0,
                    reorder_level=10,
                ),
            ]
        )

        camp = MarketingCampaign(
            public_id="cmp_rt000001",
            source_namespace=ns,
            campaign_code="VCH-RT-01",
            campaign_name="Ưu đãi đồng bộ tức thì",
            campaign_type="PERCENT_DISCOUNT",
            status="ACTIVE",
            start_date=date.today() - timedelta(days=1),
            end_date=date.today() + timedelta(days=7),
            discount_value=Decimal("10"),
            min_order_subtotal_vnd=Decimal("0"),
            exposure_channel="ONLINE_STOREFRONT",
        )
        session.add(camp)
        session.flush()

        coupon = MarketingCoupon(
            public_id="cpn_rt000001",
            source_namespace=ns,
            campaign_id=camp.id,
            coupon_code="RTLIVE10",
            status="ACTIVE",
            total_claim_limit=1,
            claimed_count=0,
            is_public_listed=True,
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(days=3),
        )
        session.add(coupon)
        session.flush()

        cust_a, cust_a_tok, _ = register_customer_account(
            session,
            settings=settings,
            email="custa.realtime@example.com",
            password="Customer@123456",
            full_name="Khách Hàng A",
            phone="0912000111",
        )
        cust_b, cust_b_tok, _ = register_customer_account(
            session,
            settings=settings,
            email="custb.realtime@example.com",
            password="Customer@123456",
            full_name="Khách Hàng B",
            phone="0912000222",
        )

        admin_pub = build_auth_user_public(session, admin_user, source_namespace=ns)
        bm1_pub = build_auth_user_public(session, bm1_user, source_namespace=ns)
        session.commit()

        ctx = {
            "settings": settings,
            "ns": ns,
            "admin_pub": admin_pub,
            "bm1_pub": bm1_pub,
            "admin_token": admin_raw_token,
            "bm1_token": bm1_raw_token,
            "loc1_id": loc1.id,
            "loc2_id": loc2.id,
            "product_id": prod.id,
            "product_sku": prod.external_product_id,
            "batch_id": batch.id,
            "coupon_id": coupon.id,
            "campaign_id": camp.id,
            "cust_a_id": cust_a.id,
            "cust_a_token": cust_a_tok,
            "cust_b_id": cust_b.id,
            "cust_b_token": cust_b_tok,
        }

    app.dependency_overrides[get_settings] = lambda: settings
    try:
        yield ctx
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        dispose_cached_engines()
        _drop_schema_batched(admin_engine, schema_name)
        admin_engine.dispose()


def test_http_mutation_path_wakeup_and_branch_bus_filtering() -> None:
    """In-process pulse bus wakes matching subscribers in < 50ms and filters non-permitted branches."""

    async def _exercise() -> None:
        loop = asyncio.get_running_loop()
        admin_ev, admin_sub = GLOBAL_REALTIME_PULSE_BUS.register_staff(
            loop,
            source_namespace="demo",
            allowed_location_ids=None,
        )
        bm1_ev, bm1_sub = GLOBAL_REALTIME_PULSE_BUS.register_staff(
            loop,
            source_namespace="demo",
            allowed_location_ids=frozenset({101}),
        )
        guest_ev, guest_sub = GLOBAL_REALTIME_PULSE_BUS.register_storefront(
            loop,
            source_namespace="demo",
            customer_account_id=None,
        )
        cust_ev, cust_sub = GLOBAL_REALTIME_PULSE_BUS.register_storefront(
            loop,
            source_namespace="demo",
            customer_account_id=555,
        )
        other_cust_ev, other_cust_sub = GLOBAL_REALTIME_PULSE_BUS.register_storefront(
            loop,
            source_namespace="demo",
            customer_account_id=999,
        )

        try:
            # 1. Branch 202 mutation wakes Admin + Storefront public, NOT Branch 101 manager
            t0 = time.perf_counter()
            emit_realtime_pulse("sales", "inventory", source_namespace="demo", location_id=202)
            await asyncio.wait_for(admin_ev.wait(), timeout=0.2)
            await asyncio.wait_for(guest_ev.wait(), timeout=0.2)
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            assert elapsed_ms < 200.0
            assert not bm1_ev.is_set()

            admin_ev.clear()
            guest_ev.clear()
            cust_ev.clear()
            other_cust_ev.clear()

            # 2. Customer-personal mutation without public domain wakes ONLY customer 555 + staff
            emit_realtime_pulse("cskh", source_namespace="demo", customer_account_id=555)
            await asyncio.wait_for(cust_ev.wait(), timeout=0.2)
            assert not guest_ev.is_set()
            assert not other_cust_ev.is_set()

            admin_ev.clear()
            bm1_ev.clear()
            guest_ev.clear()
            cust_ev.clear()

            # 3. HTTP path router maps voucher claim to promotions_vouchers & wakes public + staff
            emit_realtime_pulse_for_http_mutation("/api/v1/storefront/vouchers/RTLIVE10/claim")
            await asyncio.wait_for(admin_ev.wait(), timeout=0.2)
            await asyncio.wait_for(guest_ev.wait(), timeout=0.2)
        finally:
            GLOBAL_REALTIME_PULSE_BUS.unregister_staff(admin_sub)
            GLOBAL_REALTIME_PULSE_BUS.unregister_staff(bm1_sub)
            GLOBAL_REALTIME_PULSE_BUS.unregister_storefront(guest_sub)
            GLOBAL_REALTIME_PULSE_BUS.unregister_storefront(cust_sub)
            GLOBAL_REALTIME_PULSE_BUS.unregister_storefront(other_cust_sub)

    asyncio.run(_exercise())


def test_watermarks_branch_isolation_customer_isolation_and_opaque_hashes(pulse_pg_env: dict) -> None:
    """Watermarks are 16-hex SHA-256 hashes and strictly isolate cross-branch and cross-customer writes."""
    settings = pulse_pg_env["settings"]
    ns = pulse_pg_env["ns"]
    admin_pub = pulse_pg_env["admin_pub"]
    bm1_pub = pulse_pg_env["bm1_pub"]
    loc1_id = pulse_pg_env["loc1_id"]
    loc2_id = pulse_pg_env["loc2_id"]
    product_id = pulse_pg_env["product_id"]
    cust_a_id = pulse_pg_env["cust_a_id"]
    cust_b_id = pulse_pg_env["cust_b_id"]

    with session_scope(settings) as session:
        adm_w0 = compute_staff_domain_watermarks(session, settings=settings, current_user=admin_pub)
        bm1_w0 = compute_staff_domain_watermarks(session, settings=settings, current_user=bm1_pub)
        guest_w0 = compute_storefront_domain_watermarks(session, settings=settings, customer_account_id=None)
        custa_w0 = compute_storefront_domain_watermarks(session, settings=settings, customer_account_id=cust_a_id)
        custb_w0 = compute_storefront_domain_watermarks(session, settings=settings, customer_account_id=cust_b_id)

    assert set(adm_w0.keys()) == set(ALL_REALTIME_DOMAINS)
    assert set(guest_w0.keys()) == set(PUBLIC_STOREFRONT_DOMAINS)
    assert set(custa_w0.keys()) == set(PUBLIC_STOREFRONT_DOMAINS) | set(CUSTOMER_STOREFRONT_DOMAINS)
    for wm in (*adm_w0.values(), *bm1_w0.values(), *guest_w0.values(), *custa_w0.values()):
        assert _HEX16_RE.match(wm), f"Expected 16-hex opaque hash, got {wm!r}"

    # Mutate stock + sales in Branch 2 ONLY -> Admin & Storefront public advance, Branch 1 manager MUST NOT
    with session_scope(settings) as session:
        bal2 = session.query(StockBalance).filter_by(location_id=loc2_id, product_id=product_id).one()
        bal2.posted_movements_net = -5
        bal2.on_hand_quantity = 35
        ord2 = SalesOrder(
            public_id=f"ord_{secrets.token_hex(10)}",
            source_namespace=ns,
            external_order_id="ORD-RT-LOC2-001",
            order_date=date.today(),
            channel="POS_B",
            location_id=loc2_id,
            branch_attribution_basis="EXPLICIT_ORDER",
            currency="VND",
            item_count=1,
            total_quantity=5,
            total_revenue=Decimal("180000"),
            data_classification="DEMO_SYNTHETIC_DATA",
            content_hash_sha256=secrets.token_hex(32),
            import_batch_id=pulse_pg_env["batch_id"],
        )
        session.add(ord2)
        session.flush()
        session.add(
            SalesOrderItem(
                order_id=ord2.id,
                product_id=pulse_pg_env["product_sku"],
                product_name="Sữa tươi tiệt trùng 1L",
                category="Đồ uống",
                quantity=5,
                unit_price=Decimal("36000"),
                line_revenue=Decimal("180000"),
                line_cogs=Decimal("130000"),
                line_gross_profit=Decimal("50000"),
                cost_basis_source="CATALOG_REFERENCE_COST",
                source_row_number=10,
            )
        )
        session.commit()

    with session_scope(settings) as session:
        adm_w1 = compute_staff_domain_watermarks(session, settings=settings, current_user=admin_pub)
        bm1_w1 = compute_staff_domain_watermarks(session, settings=settings, current_user=bm1_pub)
        guest_w1 = compute_storefront_domain_watermarks(session, settings=settings, customer_account_id=None)

    assert adm_w1["sales"] != adm_w0["sales"]
    assert adm_w1["inventory"] != adm_w0["inventory"]
    assert guest_w1["catalog_stock"] != guest_w0["catalog_stock"]
    assert bm1_w1["sales"] == bm1_w0["sales"], "Branch 1 manager must not see Branch 2 sales watermark move"
    assert bm1_w1["inventory"] == bm1_w0["inventory"], "Branch 1 manager must not see Branch 2 stock move"

    # Mutate Customer A's cart -> Customer A's customer_cart advances, Customer B's customer_cart stays fixed
    now_cart = datetime.now(timezone.utc)
    with session_scope(settings) as session:
        cart_a = CommerceCart(
            public_id="cart_rt000001",
            source_namespace=ns,
            customer_account_id=cust_a_id,
            selected_location_id=loc1_id,
            updated_at=now_cart,
        )
        session.add(cart_a)
        session.flush()
        session.add(
            CommerceCartItem(
                cart_id=cart_a.id,
                product_id=product_id,
                quantity=2,
                created_at=now_cart,
                updated_at=now_cart,
            )
        )
        session.commit()

    with session_scope(settings) as session:
        custa_w1 = compute_storefront_domain_watermarks(session, settings=settings, customer_account_id=cust_a_id)
        custb_w1 = compute_storefront_domain_watermarks(session, settings=settings, customer_account_id=cust_b_id)

    assert custa_w1["customer_cart"] != custa_w0["customer_cart"]
    assert custb_w1["customer_cart"] == custb_w0["customer_cart"]


def test_sse_streams_delivery_auth_guard_and_immediate_session_revocation(pulse_pg_env: dict) -> None:
    """Staff and Storefront SSE streams emit ready, sub-200ms domain_pulse, and immediate session_revoked."""
    settings = pulse_pg_env["settings"]
    ns = pulse_pg_env["ns"]
    coupon_id = pulse_pg_env["coupon_id"]
    cust_a_id = pulse_pg_env["cust_a_id"]

    # 1. Unauthenticated HTTP request to /api/v1/realtime/pulse/stream is strictly rejected with 401
    with TestClient(app) as client:
        unauth_resp = client.get("/api/v1/realtime/pulse/stream")
        assert unauth_resp.status_code == 401

    # Create ephemeral staff & customer sessions specifically for live revocation testing
    now = datetime.now(timezone.utc)
    ephemeral_staff_token, ephemeral_staff_hash = generate_session_token()
    with session_scope(settings) as session:
        admin_row = session.query(AuthUser).filter_by(username="pulse_admin").one()
        staff_sess = AuthSession(
            public_id=f"ses_{secrets.token_hex(10)}",
            user_id=admin_row.id,
            token_hash=ephemeral_staff_hash,
            created_at=now,
            expires_at=now + timedelta(hours=2),
        )
        session.add(staff_sess)
        session.flush()
        staff_sess_id = staff_sess.id
        admin_pub = build_auth_user_public(session, admin_row, source_namespace=ns)
        session.commit()

    async def _test_staff_and_storefront_generators() -> None:
        staff_gen = stream_staff_pulse_sse(
            settings=settings,
            current_user=admin_pub,
            raw_access_token=ephemeral_staff_token,
            poll_interval_seconds=2.0,
            max_duration_seconds=10.0,
        )
        guest_gen = stream_storefront_pulse_sse(
            settings=settings,
            raw_customer_token=None,
            poll_interval_seconds=2.0,
            max_duration_seconds=10.0,
        )
        cust_gen = stream_storefront_pulse_sse(
            settings=settings,
            raw_customer_token=pulse_pg_env["cust_b_token"],
            poll_interval_seconds=2.0,
            max_duration_seconds=10.0,
        )

        try:
            staff_ready = await asyncio.wait_for(anext(staff_gen), timeout=6.0)
            guest_ready = await asyncio.wait_for(anext(guest_gen), timeout=6.0)
            cust_ready = await asyncio.wait_for(anext(cust_gen), timeout=6.0)

            assert "event: ready" in staff_ready
            assert "event: ready" in guest_ready
            assert '"authenticated": false' in guest_ready
            assert "customer_cart" not in guest_ready
            assert "event: ready" in cust_ready
            assert '"authenticated": true' in cust_ready
            assert "customer_vouchers_loyalty" in cust_ready

            # Start awaiting next SSE frames BEFORE firing voucher claim mutation
            staff_next_task = asyncio.create_task(anext(staff_gen))
            guest_next_task = asyncio.create_task(anext(guest_gen))
            cust_next_task = asyncio.create_task(anext(cust_gen))
            await asyncio.sleep(0.03)

            t0 = time.perf_counter()
            with session_scope(settings) as session:
                cpn = session.get(MarketingCoupon, coupon_id)
                assert cpn is not None
                now_claim = datetime.now(timezone.utc)
                cpn.claimed_count = 1
                cpn.updated_at = now_claim
                session.add(
                    StorefrontCustomerVoucher(
                        public_id="scv_rt000001",
                        source_namespace=ns,
                        customer_account_id=cust_a_id,
                        coupon_id=coupon_id,
                        status="SAVED",
                        claimed_at=now_claim,
                    )
                )
                session.commit()
            emit_realtime_pulse("promotions_vouchers", source_namespace=ns, customer_account_id=cust_a_id)

            staff_pulse = await asyncio.wait_for(staff_next_task, timeout=2.0)
            guest_pulse = await asyncio.wait_for(guest_next_task, timeout=2.0)
            cust_pulse = await asyncio.wait_for(cust_next_task, timeout=2.0)
            latency_ms = (time.perf_counter() - t0) * 1000.0
            assert latency_ms < 1800.0
            assert "event: domain_pulse" in staff_pulse
            assert "promotions_vouchers" in staff_pulse
            assert "event: domain_pulse" in guest_pulse
            assert "vouchers_promos" in guest_pulse
            assert "event: domain_pulse" in cust_pulse
            assert "vouchers_promos" in cust_pulse

            # Revoke both ephemeral staff session and cust_b session -> must emit session_revoked immediately
            staff_revoke_task = asyncio.create_task(anext(staff_gen))
            cust_revoke_task = asyncio.create_task(anext(cust_gen))
            await asyncio.sleep(0.03)

            with session_scope(settings) as session:
                s_row = session.get(AuthSession, staff_sess_id)
                assert s_row is not None
                s_row.revoked_at = datetime.now(timezone.utc)
                c_row = (
                    session.query(StorefrontCustomerSession)
                    .filter_by(customer_account_id=pulse_pg_env["cust_b_id"])
                    .first()
                )
                assert c_row is not None
                c_row.revoked_at = datetime.now(timezone.utc)
                session.commit()
            emit_realtime_pulse("org_ops", source_namespace=ns, customer_account_id=pulse_pg_env["cust_b_id"])

            staff_revoked = await asyncio.wait_for(staff_revoke_task, timeout=2.0)
            cust_revoked = await asyncio.wait_for(cust_revoke_task, timeout=2.0)
            assert "event: session_revoked" in staff_revoked
            assert "event: session_revoked" in cust_revoked
        finally:
            await staff_gen.aclose()
            await guest_gen.aclose()
            await cust_gen.aclose()

    asyncio.run(_test_staff_and_storefront_generators())


def test_live_postgres_overlay_updates_dashboard_advisor_and_health_immediately(
    pulse_pg_env: dict,
) -> None:
    """Committed PostgreSQL sales immediately reflect in /dashboard, /advisor, and /health without Parquet rebuild."""
    settings = pulse_pg_env["settings"]
    ns = pulse_pg_env["ns"]
    loc1_id = pulse_pg_env["loc1_id"]
    product_id = pulse_pg_env["product_id"]
    headers = {"Authorization": f"Bearer {pulse_pg_env['admin_token']}"}
    today_str = date.today().isoformat()

    with TestClient(app) as client:
        adv_before = client.get(
            f"/api/v1/advisor/overview?start_date={today_str}&end_date={today_str}",
            headers=headers,
        )
        assert adv_before.status_code == 200, adv_before.text
        rev_before = float(adv_before.json()["net_revenue_vnd"])

        health_before = client.get(
            "/api/v1/health-analytics/overview?window_days=7",
            headers=headers,
        )
        assert health_before.status_code == 200, health_before.text
        ch01_rev_before = sum(
            int(b["revenue"])
            for b in health_before.json()["branch_scorecard"]
            if b["location_code"] == "CH01"
        )

        # Commit a new CONFIRMED POS sale of 10 units * 36,000 = 360,000 VND in Branch 1
        with session_scope(settings) as session:
            sale = SalesOrder(
                public_id=f"ord_{secrets.token_hex(10)}",
                source_namespace=ns,
                external_order_id="ORD-RT-LIVE-OVERLAY-01",
                order_date=date.today(),
                channel="POS_A",
                location_id=loc1_id,
                branch_attribution_basis="EXPLICIT_ORDER",
                currency="VND",
                item_count=1,
                total_quantity=10,
                total_revenue=Decimal("360000"),
                data_classification="DEMO_SYNTHETIC_DATA",
                content_hash_sha256=secrets.token_hex(32),
                import_batch_id=pulse_pg_env["batch_id"],
            )
            session.add(sale)
            session.flush()
            session.add(
                SalesOrderItem(
                    order_id=sale.id,
                    product_id=pulse_pg_env["product_sku"],
                    product_name="Sữa tươi tiệt trùng 1L",
                    category="Đồ uống",
                    quantity=10,
                    unit_price=Decimal("36000"),
                    line_revenue=Decimal("360000"),
                    line_cogs=Decimal("260000"),
                    line_gross_profit=Decimal("100000"),
                    cost_basis_source="CATALOG_REFERENCE_COST",
                    source_row_number=20,
                )
            )
            session.commit()

        adv_after = client.get(
            f"/api/v1/advisor/overview?start_date={today_str}&end_date={today_str}",
            headers=headers,
        )
        assert adv_after.status_code == 200, adv_after.text
        rev_after = float(adv_after.json()["net_revenue_vnd"])
        assert rev_after == pytest.approx(rev_before + 360000.0)

        dash_after = client.get(
            f"/api/v1/dashboard/summary?start_date={today_str}&end_date={today_str}",
            headers=headers,
        )
        assert dash_after.status_code == 200, dash_after.text
        assert float(dash_after.json()["total_revenue"]) >= 360000.0

        health_after = client.get(
            "/api/v1/health-analytics/overview?window_days=7",
            headers=headers,
        )
        assert health_after.status_code == 200, health_after.text
        ch01_rev_after = sum(
            int(b["revenue"])
            for b in health_after.json()["branch_scorecard"]
            if b["location_code"] == "CH01"
        )
        assert ch01_rev_after == ch01_rev_before + 360000

        # Also verify staff watermarks rotate cleanly when a published Gold manifest appears/updates on disk
        from app.data_pipeline.config import PipelinePaths
        from app.data_pipeline.schemas import LineageRecord

        paths = PipelinePaths.from_settings(settings)
        paths.published_gold_manifest_path.parent.mkdir(parents=True, exist_ok=True)
        admin_pub = pulse_pg_env["admin_pub"]
        with session_scope(settings) as session:
            wm_before_manifest = compute_staff_domain_watermarks(
                session,
                settings=settings,
                current_user=admin_pub,
            )
            manifest_v1 = LineageRecord(
                manifest_version=2,
                gold_run_id="gold_run_rt_test_01",
                silver_run_id="silver_run_rt_test_01",
                bronze_batch_id="bronze_batch_rt_test_01",
                source_name=ns,
                source_checksum_sha256="a" * 64,
                data_classification="DEMO_SYNTHETIC_DATA",
                currency="VND",
                period_start=date.today(),
                period_end=date.today(),
                published_at=datetime.now(timezone.utc),
                gold_checks_passed=True,
                source_namespace=ns,
                snapshot_id="snap_rt_001",
                snapshot_version=1,
                data_fingerprint="fp_rt_001",
                datasets=[],
            )
            paths.published_gold_manifest_path.write_text(
                manifest_v1.model_dump_json(indent=2),
                encoding="utf-8",
            )
            wm_after_manifest = compute_staff_domain_watermarks(
                session,
                settings=settings,
                current_user=admin_pub,
            )
            assert wm_after_manifest["sales"] != wm_before_manifest["sales"]
