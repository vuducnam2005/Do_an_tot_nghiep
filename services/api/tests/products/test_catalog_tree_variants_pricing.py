from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from decimal import Decimal
import os
from pathlib import Path
import secrets
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Engine, create_engine, inspect, pool, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import dispose_cached_engines
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import bootstrap_admin_user
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import ProductPriceAudit
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    ValidatedTestTarget,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

pytestmark = pytest.mark.postgres_integration

_API_DIR = Path(__file__).resolve().parents[2]


class _CatalogPgCtx:
    def __init__(self, scoped_dsn: str, schema_name: str) -> None:
        self.scoped_dsn = scoped_dsn
        self.schema_name = schema_name


@pytest.fixture
def catalog_pg_schema() -> Iterator[_CatalogPgCtx]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for PostgreSQL Catalog integration tests.")

    target: ValidatedTestTarget = validate_test_database_url(
        raw_test_url,
        raw_app_url=os.getenv("DATABASE_URL", ""),
    )
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine: Engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    previous_overrides = app.dependency_overrides.copy()

    try:
        with admin_engine.connect() as setup_conn:
            schema_name = create_owned_test_schema(
                setup_conn,
                target=target,
                registry=registry,
                run_id=run_id,
            )

        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        schema_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with schema_engine.connect() as mig_conn:
                mig_conn.execute(text(f'SET search_path TO "{schema_name}"'))
                mig_conn.commit()
                cfg = Config(str(_API_DIR / "alembic.ini"))
                cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
                cfg.attributes["skip_logging_config"] = True
                cfg.attributes["connection"] = mig_conn
                cfg.attributes["target_schema"] = schema_name
                cfg.attributes["database_url"] = scoped_dsn
                command.upgrade(cfg, "head")
        finally:
            schema_engine.dispose()

        app.dependency_overrides[get_settings] = lambda: Settings(
            api_env="development",
            database_url=scoped_dsn,
            sales_worker_enabled=False,
        )
        yield _CatalogPgCtx(scoped_dsn=scoped_dsn, schema_name=schema_name)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        dispose_cached_engines()
        if schema_name is not None and registry.is_owned(run_id, target, schema_name):
            with admin_engine.connect() as cleanup_conn:
                drop_owned_test_schema(
                    cleanup_conn,
                    target=target,
                    registry=registry,
                    run_id=run_id,
                    schema_name=schema_name,
                )
        admin_engine.dispose()


def _bootstrap_admin_token(client: TestClient, scoped_dsn: str) -> str:
    eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(eng) as session:
            user, _ = bootstrap_admin_user(
                session,
                username="cat_admin",
                display_name="Quản trị danh mục",
                password="AdminCatalogPass#2026",
            )
            user.must_change_password = False
            session.commit()
    finally:
        eng.dispose()

    res = client.post(
        "/api/v1/auth/login",
        json={"username": "cat_admin", "password": "AdminCatalogPass#2026"},
    )
    assert res.status_code == 200
    return str(res.json()["access_token"])


def _create_user_token(
    client: TestClient,
    *,
    admin_token: str,
    username: str,
    role: str,
    scoped_dsn: str | None = None,
    location_access_mode: str = "ALL_LOCATIONS",
) -> tuple[int, str]:
    temp_pw = f"TempPass_{username}_2026!"
    created = client.post(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "username": username,
            "display_name": f"Nhân sự {username}",
            "role": role,
            "temporary_password": temp_pw,
            # Head-office accounts are named as such: without this a new account sees no store at all
            "location_access_mode": "ALL_LOCATIONS",
        },
    )
    assert created.status_code == 201
    user_id = int(created.json()["id"])

    if location_access_mode != "ALL_LOCATIONS":
        upd = client.put(
            f"/api/v1/org/memberships/{user_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"location_access_mode": location_access_mode, "location_ids": ["loc_hanoi_01"]},
        )
        assert upd.status_code == 200

    init_login = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": temp_pw},
    )
    assert init_login.status_code == 200
    init_token = init_login.json()["access_token"]

    final_pw = f"FinalPass_{username}_2026!!"
    chg = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {init_token}"},
        json={"current_password": temp_pw, "new_password": final_pw},
    )
    assert chg.status_code == 200
    return user_id, str(chg.json()["access_token"])


def test_migration_downgrade_and_reupgrade_for_catalog_0008(
    catalog_pg_schema: _CatalogPgCtx,
) -> None:
    eng = create_engine(catalog_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with eng.connect() as conn:
            conn.execute(text(f'SET search_path TO "{catalog_pg_schema.schema_name}"'))
            conn.commit()
            cfg = Config(str(_API_DIR / "alembic.ini"))
            cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
            cfg.attributes["skip_logging_config"] = True
            cfg.attributes["connection"] = conn
            cfg.attributes["target_schema"] = catalog_pg_schema.schema_name
            cfg.attributes["database_url"] = catalog_pg_schema.scoped_dsn

            command.downgrade(cfg, "20261124_0007")
            insp_down = inspect(conn)
            assert "product_variants" not in set(insp_down.get_table_names(schema=catalog_pg_schema.schema_name))

            # Insert pre-0008 category to verify backfill upon re-upgrade
            conn.execute(
                text(
                    "INSERT INTO product_categories (source_namespace, name, normalized_name, is_active) "
                    "VALUES ('default_retail', 'Đồ uống cũ', 'đồ uống cũ', true)"
                )
            )
            conn.commit()

            command.upgrade(cfg, "head")
            insp_up = inspect(conn)
            tables = set(insp_up.get_table_names(schema=catalog_pg_schema.schema_name))
            assert {
                "product_variants",
                "product_price_lists",
                "product_price_list_items",
                "product_price_audits",
            }.issubset(tables)

            pub_id = conn.execute(
                text("SELECT public_id FROM product_categories WHERE normalized_name = 'đồ uống cũ'")
            ).scalar_one()
            assert str(pub_id).startswith("cat_")
    finally:
        eng.dispose()


def test_category_tree_hierarchy_descendant_filter_and_cycle_prevention(
    catalog_pg_schema: _CatalogPgCtx,
) -> None:
    client = TestClient(app)
    admin_token = _bootstrap_admin_token(client, catalog_pg_schema.scoped_dsn)
    headers = {"Authorization": f"Bearer {admin_token}"}

    root_res = client.post(
        "/api/v1/products/categories",
        headers=headers,
        json={"name": "Đồ uống", "sort_order": 1},
    )
    assert root_res.status_code == 201
    root_id = root_res.json()["category_id"]

    child_res = client.post(
        "/api/v1/products/categories",
        headers=headers,
        json={"name": "Trà giải khát", "parent_category_id": root_id, "sort_order": 2},
    )
    assert child_res.status_code == 201
    child_id = child_res.json()["category_id"]
    assert child_res.json()["path_label"] == "Đồ uống > Trà giải khát"
    assert child_res.json()["depth"] == 1

    prod_res = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "external_product_id": "TEA-001",
            "product_name": "Trà ô long nguyên lá",
            "category": "Trà giải khát",
            "unit": "chai",
            "purchase_unit": "thùng",
            "unit_conversion_factor": "24",
            "selling_price": "15000",
            "cost_price": "9500",
            "initial_stock": 24,
        },
    )
    assert prod_res.status_code == 201
    assert prod_res.json()["parent_category"] == "Đồ uống"
    assert prod_res.json()["purchase_unit"] == "thùng"
    assert prod_res.json()["unit_conversion_factor"] == "24"

    # Filtering by parent category MUST match products in descendant child categories
    listed = client.get(
        "/api/v1/products",
        headers=headers,
        params={"category": "Đồ uống"},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["external_product_id"] == "TEA-001"

    # Attempt cycle: make root's parent point to child -> 422
    cycle_res = client.patch(
        f"/api/v1/products/categories/{root_id}",
        headers=headers,
        json={"parent_category_id": child_id},
    )
    assert cycle_res.status_code == 422


def test_variants_price_audit_and_historical_sales_immutability(
    catalog_pg_schema: _CatalogPgCtx,
) -> None:
    client = TestClient(app)
    admin_token = _bootstrap_admin_token(client, catalog_pg_schema.scoped_dsn)
    headers = {"Authorization": f"Bearer {admin_token}"}

    created = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "external_product_id": "MILK-01",
            "product_name": "Sữa tươi tiệt trùng 1L",
            "category": "Sữa",
            "unit": "hộp",
            "purchase_unit": "thùng",
            "unit_conversion_factor": "12",
            "selling_price": "38000",
            "cost_price": "28000",
            "initial_stock": 10,
        },
    )
    assert created.status_code == 201
    product_id = created.json()["product_id"]

    # Insert historical Sales order referencing MILK-01 at old price 38000
    eng = create_engine(catalog_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(eng) as session:
            admin_user = session.execute(
                select(AuthUser).where(AuthUser.username == "cat_admin")
            ).scalar_one()
            batch = SalesImportBatch(
                public_id="sib_cat01",
                source_namespace="default_retail",
                source_profile="standard_retail_vnd",
                data_classification="DEMO_SYNTHETIC_DATA",
                currency="VND",
                original_filename="hist.csv",
                file_checksum_sha256="a" * 64,
                file_size_bytes=120,
                raw_artifact_relpath="bronze/hist.csv",
                import_status="COMMITTED",
                total_rows=1,
                valid_rows=1,
                error_rows=0,
                inserted_orders_count=1,
                created_by_user_id=admin_user.id,
            )
            session.add(batch)
            session.flush()
            order = SalesOrder(
                public_id="ord_hist01",
                source_namespace="default_retail",
                external_order_id="ORD-HIST-01",
                order_date=date(2026, 11, 1),
                channel="Cửa hàng trung tâm",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=1,
                total_quantity=2,
                total_revenue=Decimal("76000"),
                content_hash_sha256="b" * 64,
                import_batch_id=batch.id,
            )
            session.add(order)
            session.flush()
            item = SalesOrderItem(
                order_id=order.id,
                product_id="MILK-01",
                product_name="Sữa tươi tiệt trùng 1L",
                category="Sữa",
                quantity=2,
                unit_price=Decimal("38000"),
                line_revenue=Decimal("76000"),
                source_row_number=2,
            )
            session.add(item)
            session.commit()
    finally:
        eng.dispose()

    # Add variant + update catalog selling price & name
    var_res = client.post(
        f"/api/v1/products/{product_id}/variants",
        headers=headers,
        json={
            "variant_sku": "MILK-01-CASE",
            "variant_name": "Thùng 12 hộp 1L",
            "attributes": {"Quy cách": "12 hộp"},
            "selling_unit": "thùng",
            "purchase_unit": "pallet",
            "unit_conversion_factor": "12",
            "selling_price": "440000",
            "cost_price": "330000",
        },
    )
    assert var_res.status_code == 201
    variant_id = var_res.json()["variant_id"]
    assert variant_id.startswith("var_")

    upd_var = client.patch(
        f"/api/v1/products/{product_id}/variants/{variant_id}",
        headers=headers,
        json={"selling_price": "435000", "price_change_reason": "Giảm giá thùng tháng 11"},
    )
    assert upd_var.status_code == 200
    assert upd_var.json()["variant_id"] == variant_id
    assert upd_var.json()["selling_price"] == "435000"

    upd_prod = client.patch(
        f"/api/v1/products/{product_id}",
        headers=headers,
        json={
            "product_name": "Sữa tươi ít đường mới 1L",
            "selling_price": "42000",
            "price_change_reason": "Điều chỉnh giá niêm yết quý 4",
        },
    )
    assert upd_prod.status_code == 200

    detail = client.get(f"/api/v1/products/{product_id}", headers=headers)
    assert detail.status_code == 200
    body = detail.json()
    assert len(body["variants"]) == 1
    assert len(body["price_history"]) >= 4
    assert body["sales_link"]["historical_name_mismatch"] is True
    assert "Sữa tươi tiệt trùng 1L" in body["sales_link"]["historical_names"]

    # Verify historical SalesOrderItem stayed completely immutable
    eng2 = create_engine(catalog_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(eng2) as session:
            hist_row = session.execute(
                select(SalesOrderItem).where(SalesOrderItem.product_id == "MILK-01")
            ).scalar_one()
            assert hist_row.product_name == "Sữa tươi tiệt trùng 1L"
            assert hist_row.unit_price == Decimal("38000.00")
            assert hist_row.line_revenue == Decimal("76000.00")
            audits = session.execute(select(ProductPriceAudit)).scalars().all()
            assert any(
                a.old_price == Decimal("38000.00") and a.new_price == Decimal("42000.00")
                for a in audits
            )
    finally:
        eng2.dispose()


def test_price_lists_scope_overlap_effective_price_and_concurrency(
    catalog_pg_schema: _CatalogPgCtx,
) -> None:
    client = TestClient(app)
    admin_token = _bootstrap_admin_token(client, catalog_pg_schema.scoped_dsn)
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Setup 2 locations for ORG-45 scope testing
    eng = create_engine(catalog_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(eng) as session:
            loc_a = OrgLocation(
                public_id="loc_hanoi_01",
                source_namespace="default_retail",
                location_code="HN01",
                location_name="Cửa hàng Hà Nội",
                location_type="STORE",
                status="ACTIVE",
                legacy_inventory_location="Cửa hàng Hà Nội",
                is_system_unknown=False,
            )
            loc_b = OrgLocation(
                public_id="loc_hcm_01",
                source_namespace="default_retail",
                location_code="HCM01",
                location_name="Cửa hàng TP.HCM",
                location_type="STORE",
                status="ACTIVE",
                legacy_inventory_location="Cửa hàng TP.HCM",
                is_system_unknown=False,
            )
            session.add_all([loc_a, loc_b])
            session.flush()
            session.add(
                OrgChannelLocationMapping(
                    public_id="ocm_hanoi_01",
                    source_namespace="default_retail",
                    legacy_channel="Cửa hàng Hà Nội",
                    location_id=loc_a.id,
                    mapping_status="VERIFIED",
                )
            )
            session.add(
                OrgChannelLocationMapping(
                    public_id="ocm_hcm_01",
                    source_namespace="default_retail",
                    legacy_channel="Cửa hàng TP.HCM",
                    location_id=loc_b.id,
                    mapping_status="VERIFIED",
                )
            )
            session.commit()
            loc_a_id = loc_a.id
    finally:
        eng.dispose()

    _, mgr_token = _create_user_token(
        client,
        admin_token=admin_token,
        username="scoped_mgr",
        role="manager",
        location_access_mode="SCOPED",
    )

    prod_res = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "external_product_id": "COF-01",
            "product_name": "Cà phê rang xay 250g",
            "category": "Cà phê",
            "selling_price": "95000",
        },
    )
    assert prod_res.status_code == 201
    product_id = prod_res.json()["product_id"]

    # Create GLOBAL, CHANNEL, and LOCATION price lists
    pl_global = client.post(
        "/api/v1/products/price-lists",
        headers=headers,
        json={"price_list_code": "GLB_Q4", "price_list_name": "Bảng giá chung Q4", "scope_type": "GLOBAL"},
    ).json()["price_list_id"]
    pl_ch = client.post(
        "/api/v1/products/price-lists",
        headers=headers,
        json={
            "price_list_code": "CH_HN",
            "price_list_name": "Bảng giá kênh Hà Nội",
            "scope_type": "CHANNEL",
            "channel": "Cửa hàng Hà Nội",
        },
    ).json()["price_list_id"]
    pl_loc_hn = client.post(
        "/api/v1/products/price-lists",
        headers=headers,
        json={
            "price_list_code": "LOC_HN01",
            "price_list_name": "Bảng giá riêng HN01",
            "scope_type": "LOCATION",
            "location_id": "loc_hanoi_01",
        },
    ).json()["price_list_id"]

    # Scoped manager CANNOT create price list for HCM -> 403 LOCATION_ACCESS_DENIED
    denied_create = client.post(
        "/api/v1/products/price-lists",
        headers={"Authorization": f"Bearer {mgr_token}"},
        json={
            "price_list_code": "LOC_HCM01",
            "price_list_name": "Bảng giá HCM trái quyền",
            "scope_type": "LOCATION",
            "location_id": "loc_hcm_01",
        },
    )
    assert denied_create.status_code == 403

    # Scoped manager CANNOT query effective price for HCM -> 403
    denied_eff = client.get(
        f"/api/v1/products/{product_id}/effective-price",
        headers={"Authorization": f"Bearer {mgr_token}"},
        params={"location_id": "loc_hcm_01", "effective_on": "2026-11-25"},
    )
    assert denied_eff.status_code == 403

    # Add items & test precedence: LOCATION (88000) > CHANNEL (90000) > GLOBAL (92000) > BASE (95000)
    assert (
        client.post(
            f"/api/v1/products/price-lists/{pl_global}/items",
            headers=headers,
            json={
                "product_id": product_id,
                "unit_price": "92000",
                "effective_from": "2026-11-20",
                "effective_to": "2026-11-30",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/products/price-lists/{pl_ch}/items",
            headers=headers,
            json={
                "product_id": product_id,
                "unit_price": "90000",
                "effective_from": "2026-11-20",
                "effective_to": "2026-11-30",
            },
        ).status_code
        == 201
    )
    assert (
        client.post(
            f"/api/v1/products/price-lists/{pl_loc_hn}/items",
            headers=headers,
            json={
                "product_id": product_id,
                "unit_price": "88000",
                "effective_from": "2026-11-20",
                "effective_to": "2026-11-30",
            },
        ).status_code
        == 201
    )

    eff_loc = client.get(
        f"/api/v1/products/{product_id}/effective-price",
        headers=headers,
        params={
            "effective_on": "2026-11-24",
            "channel": "Cửa hàng Hà Nội",
            "location_id": "loc_hanoi_01",
        },
    )
    assert eff_loc.status_code == 200
    assert eff_loc.json()["resolved_price"] == "88000"
    assert eff_loc.json()["price_source"] == "LOCATION_PRICE_LIST"

    # Outside effective window falls back to base selling price (95000)
    eff_base = client.get(
        f"/api/v1/products/{product_id}/effective-price",
        headers=headers,
        params={"effective_on": "2026-12-05", "location_id": "loc_hanoi_01"},
    )
    assert eff_base.status_code == 200
    assert eff_base.json()["resolved_price"] == "95000"
    assert eff_base.json()["price_source"] == "PRODUCT_BASE"

    # Concurrent overlapping price list interval insertions MUST yield exactly 409 conflict
    def _post_overlap() -> int:
        res = client.post(
            f"/api/v1/products/price-lists/{pl_global}/items",
            headers=headers,
            json={
                "product_id": product_id,
                "unit_price": "91000",
                "effective_from": "2026-11-25",
                "effective_to": "2026-12-02",
            },
        )
        return res.status_code

    with ThreadPoolExecutor(max_workers=2) as pool_exec:
        statuses = list(pool_exec.map(lambda _: _post_overlap(), range(2)))
    assert all(code == 409 for code in statuses)


def test_catalog_csv_export_and_roundtrip_reimport(
    catalog_pg_schema: _CatalogPgCtx,
) -> None:
    client = TestClient(app)
    admin_token = _bootstrap_admin_token(client, catalog_pg_schema.scoped_dsn)
    headers = {"Authorization": f"Bearer {admin_token}"}
    _, viewer_token = _create_user_token(
        client,
        admin_token=admin_token,
        username="cat_viewer",
        role="viewer",
    )

    p1 = client.post(
        "/api/v1/products",
        headers=headers,
        json={
            "external_product_id": "ROUND-01",
            "product_name": "Nước ép táo 1L",
            "category": "Nước ép",
            "unit": "hộp",
            "purchase_unit": "thùng",
            "unit_conversion_factor": "12",
            "selling_price": "45000",
            "cost_price": "31000",
            "reorder_point": 15,
            "initial_stock": 25,
        },
    )
    assert p1.status_code == 201

    export_res = client.get(
        "/api/v1/products/export.csv",
        headers={"Authorization": f"Bearer {viewer_token}"},
    )
    assert export_res.status_code == 200
    assert export_res.headers.get("x-content-type-options") == "nosniff"
    assert export_res.content.startswith(b"\xef\xbb\xbf")

    csv_text = export_res.content.decode("utf-8-sig")
    assert "ROUND-01" in csv_text
    assert "Nước ép táo 1L" in csv_text

    # Viewer cannot import CSV -> 403
    denied_import = client.post(
        "/api/v1/products/preview",
        headers={"Authorization": f"Bearer {viewer_token}"},
        json={"filename": "roundtrip.csv", "csv_text": csv_text, "source_confirmed": True},
    )
    assert denied_import.status_code == 403

    # Admin round-trips exported CSV back into preview + commit -> clean DUPLICATE_SKIP
    preview_res = client.post(
        "/api/v1/products/preview",
        headers=headers,
        json={"filename": "roundtrip.csv", "csv_text": csv_text, "source_confirmed": True},
    )
    assert preview_res.status_code == 200
    pv = preview_res.json()
    assert pv["can_commit"] is True
    assert pv["conflict_products_count"] == 0
    assert pv["duplicate_products_count"] == 1

    commit_res = client.post(
        f"/api/v1/products/preview/{pv['import_id']}/commit",
        headers=headers,
        json={},
    )
    assert commit_res.status_code == 200
    assert commit_res.json()["batch"]["skipped_duplicate_products_count"] == 1
