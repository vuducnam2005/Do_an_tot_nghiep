from __future__ import annotations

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
from sqlalchemy import Engine, create_engine, pool, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import dispose_cached_engines
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import bootstrap_admin_user, hash_password
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.products.models import (
    InventoryItem,
    InventoryLocationStock,
    InventorySnapshotRecord,
    Product,
    ProductCategory,
)
from app.modules.sales.models import SalesOrder, SalesOrderItem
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


class _OrgPgCtx:
    def __init__(self, scoped_dsn: str, schema_name: str, csv_path: Path) -> None:
        self.scoped_dsn = scoped_dsn
        self.schema_name = schema_name
        self.csv_path = csv_path


@pytest.fixture
def org_pg_env(tmp_path: Path) -> Iterator[_OrgPgCtx]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for PostgreSQL organization tests.")

    target: ValidatedTestTarget = validate_test_database_url(
        raw_test_url,
        raw_app_url=os.getenv("DATABASE_URL", ""),
    )
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine: Engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    previous_overrides = app.dependency_overrides.copy()

    csv_path = tmp_path / "org_test_sales.csv"
    csv_path.write_text(
        "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,currency,channel",
                "ORD-A1,2026-10-01,SKU-A,Cà phê An Bình,Đồ uống,2,50000,VND,CH_AN_BINH",
                "ORD-A2,2026-10-02,SKU-A,Cà phê An Bình,Đồ uống,1,50000,VND,CH_AN_BINH",
                "ORD-B1,2026-10-01,SKU-B,Trà Bình Minh,Đồ uống,3,40000,VND,CH_BINH_MINH",
                "ORD-U1,2026-10-02,SKU-A,Cà phê An Bình,Đồ uống,1,50000,VND,Tại cửa hàng",
            ]
        ),
        encoding="utf-8",
    )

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
                # Upgrade to 0006 first so we can verify 0007 backfill against real pre-existing rows
                command.upgrade(cfg, "20261123_0006")
                admin_pw = hash_password("AdminPassword#2026")
                mgr_pw = hash_password("MgrPassword#2026")
                analyst_pw = hash_password("AnalystPassword#2026")
                mig_conn.execute(
                    text(
                        """
                        INSERT INTO auth_users (username, display_name, password_hash, role, is_admin, is_active, must_change_password)
                        VALUES
                          (:u1, :d1, :p1, 'admin', TRUE, TRUE, FALSE),
                          (:u2, :d2, :p2, 'manager', FALSE, TRUE, FALSE),
                          (:u3, :d3, :p3, 'analyst', FALSE, TRUE, FALSE)
                        """
                    ),
                    {
                        "u1": "admin_org",
                        "d1": "Quản trị Tổ chức",
                        "p1": admin_pw,
                        "u2": "mgr_store_a",
                        "d2": "Quản lý An Bình",
                        "p2": mgr_pw,
                        "u3": "analyst_none",
                        "d3": "Phân tích viên chưa gán",
                        "p3": analyst_pw,
                    },
                )
                mig_conn.commit()
                admin_id = int(
                    mig_conn.execute(
                        text("SELECT id FROM auth_users WHERE username = 'admin_org'")
                    ).scalar_one()
                )
                cat_id = int(
                    mig_conn.execute(
                        text(
                            "INSERT INTO product_categories (source_namespace, name, normalized_name, is_active) "
                            "VALUES ('demo_synthetic', 'Đồ uống', 'đồ uống', TRUE) RETURNING id"
                        )
                    ).scalar_one()
                )
                prod_a_id = int(
                    mig_conn.execute(
                        text(
                            """
                            INSERT INTO products (
                                public_id, source_namespace, external_product_id, product_name,
                                category_id, unit, selling_price, cost_price, currency,
                                reorder_point, status, data_classification, provenance_confirmed_by
                            ) VALUES (
                                'prd_000000000000000a', 'demo_synthetic', 'SKU-A', 'Cà phê An Bình',
                                :cat_id, 'Ly', 50000, 25000, 'VND', 5, 'ACTIVE', 'DEMO_SYNTHETIC_DATA', 'test'
                            ) RETURNING id
                            """
                        ),
                        {"cat_id": cat_id},
                    ).scalar_one()
                )
                prod_b_id = int(
                    mig_conn.execute(
                        text(
                            """
                            INSERT INTO products (
                                public_id, source_namespace, external_product_id, product_name,
                                category_id, unit, selling_price, cost_price, currency,
                                reorder_point, status, data_classification, provenance_confirmed_by
                            ) VALUES (
                                'prd_000000000000000b', 'demo_synthetic', 'SKU-B', 'Trà Bình Minh',
                                :cat_id, 'Ly', 40000, 20000, 'VND', 5, 'ACTIVE', 'DEMO_SYNTHETIC_DATA', 'test'
                            ) RETURNING id
                            """
                        ),
                        {"cat_id": cat_id},
                    ).scalar_one()
                )
                mig_conn.commit()

            with Session(schema_engine) as session:
                session.add_all(
                    [
                        InventoryItem(
                            product_id=prod_a_id,
                            source_namespace="demo_synthetic",
                            on_hand_quantity=20,
                        ),
                        InventoryItem(
                            product_id=prod_b_id,
                            source_namespace="demo_synthetic",
                            on_hand_quantity=15,
                        ),
                        InventoryLocationStock(
                            source_namespace="demo_synthetic",
                            product_id=prod_a_id,
                            location="Cửa hàng An Bình",
                            snapshot_date=date(2026, 10, 2),
                            quantity_on_hand=20,
                            reorder_level=5,
                            unit="Ly",
                            currency="VND",
                        ),
                        InventoryLocationStock(
                            source_namespace="demo_synthetic",
                            product_id=prod_b_id,
                            location="Cửa hàng Bình Minh",
                            snapshot_date=date(2026, 10, 2),
                            quantity_on_hand=15,
                            reorder_level=5,
                            unit="Ly",
                            currency="VND",
                        ),
                    ]
                )

                batch_id = int(
                    session.execute(
                        text(
                            """
                            INSERT INTO sales_import_batches (
                                public_id, source_namespace, source_profile, data_classification,
                                provenance_confirmed_by, currency, original_filename,
                                file_checksum_sha256, file_size_bytes, raw_artifact_relpath,
                                import_status, publish_status, total_rows, valid_rows,
                                error_rows, warning_count, total_orders_in_file, new_orders_count,
                                duplicate_orders_count, conflict_orders_count, inserted_orders_count,
                                inserted_items_count, skipped_duplicate_orders_count, created_by_user_id
                            ) VALUES (
                                'sib_0000000000000001', 'demo_synthetic', 'standard_retail_vnd',
                                'DEMO_SYNTHETIC_DATA', 'test', 'VND', 'org_test_sales.csv',
                                :chk, 128, 'bronze/test.csv', 'COMMITTED', 'PUBLISHED',
                                0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, :uid
                            ) RETURNING id
                            """
                        ),
                        {"chk": "a" * 64, "uid": admin_id},
                    ).scalar_one()
                )

                o1 = SalesOrder(
                    public_id="ord_0000000000000001",
                    source_namespace="demo_synthetic",
                    external_order_id="ORD-A1",
                    order_date=date(2026, 10, 1),
                    channel="CH_AN_BINH",
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    item_count=1,
                    total_quantity=2,
                    total_revenue=Decimal("100000"),
                    content_hash_sha256="1" * 64,
                    import_batch_id=batch_id,
                )
                o2 = SalesOrder(
                    public_id="ord_0000000000000002",
                    source_namespace="demo_synthetic",
                    external_order_id="ORD-A2",
                    order_date=date(2026, 10, 2),
                    channel="CH_AN_BINH",
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    item_count=1,
                    total_quantity=1,
                    total_revenue=Decimal("50000"),
                    content_hash_sha256="2" * 64,
                    import_batch_id=batch_id,
                )
                o3 = SalesOrder(
                    public_id="ord_0000000000000003",
                    source_namespace="demo_synthetic",
                    external_order_id="ORD-B1",
                    order_date=date(2026, 10, 1),
                    channel="CH_BINH_MINH",
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    item_count=1,
                    total_quantity=3,
                    total_revenue=Decimal("120000"),
                    content_hash_sha256="3" * 64,
                    import_batch_id=batch_id,
                )
                o4 = SalesOrder(
                    public_id="ord_0000000000000004",
                    source_namespace="demo_synthetic",
                    external_order_id="ORD-U1",
                    order_date=date(2026, 10, 2),
                    channel="Tại cửa hàng",
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    item_count=1,
                    total_quantity=1,
                    total_revenue=Decimal("50000"),
                    content_hash_sha256="4" * 64,
                    import_batch_id=batch_id,
                )
                session.add_all([o1, o2, o3, o4])
                session.flush()
                session.add_all(
                    [
                        SalesOrderItem(
                            order_id=o1.id,
                            product_id="SKU-A",
                            product_name="Cà phê An Bình",
                            category="Đồ uống",
                            quantity=2,
                            unit_price=Decimal("50000"),
                            line_revenue=Decimal("100000"),
                            source_row_number=2,
                        ),
                        SalesOrderItem(
                            order_id=o2.id,
                            product_id="SKU-A",
                            product_name="Cà phê An Bình",
                            category="Đồ uống",
                            quantity=1,
                            unit_price=Decimal("50000"),
                            line_revenue=Decimal("50000"),
                            source_row_number=3,
                        ),
                        SalesOrderItem(
                            order_id=o3.id,
                            product_id="SKU-B",
                            product_name="Trà Bình Minh",
                            category="Đồ uống",
                            quantity=3,
                            unit_price=Decimal("40000"),
                            line_revenue=Decimal("120000"),
                            source_row_number=4,
                        ),
                        SalesOrderItem(
                            order_id=o4.id,
                            product_id="SKU-A",
                            product_name="Cà phê An Bình",
                            category="Đồ uống",
                            quantity=1,
                            unit_price=Decimal("50000"),
                            line_revenue=Decimal("50000"),
                            source_row_number=5,
                        ),
                    ]
                )
                session.commit()

            with schema_engine.connect() as mig_conn2:
                mig_conn2.execute(text(f'SET search_path TO "{schema_name}"'))
                mig_conn2.commit()
                cfg2 = Config(str(_API_DIR / "alembic.ini"))
                cfg2.set_main_option("script_location", str(_API_DIR / "migrations"))
                cfg2.attributes["skip_logging_config"] = True
                cfg2.attributes["connection"] = mig_conn2
                cfg2.attributes["target_schema"] = schema_name
                cfg2.attributes["database_url"] = scoped_dsn
                command.upgrade(cfg2, "head")
                # Verify downgrade and re-upgrade succeed cleanly
                command.downgrade(cfg2, "20261123_0006")
                command.upgrade(cfg2, "head")
        finally:
            schema_engine.dispose()

        app.dependency_overrides[get_settings] = lambda: Settings(
            api_env="development",
            database_url=scoped_dsn,
            data_source_path=csv_path,
            analytics_source_mode="demo_csv",
            sales_default_namespace="demo_synthetic",
            sales_worker_enabled=False,
        )
        yield _OrgPgCtx(scoped_dsn=scoped_dsn, schema_name=schema_name, csv_path=csv_path)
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


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return str(res.json()["access_token"])


def test_migration_backfill_conservatism_and_org_crud(org_pg_env: _OrgPgCtx) -> None:
    client = TestClient(app)
    admin_token = _login(client, "admin_org", "AdminPassword#2026")
    headers = {"Authorization": f"Bearer {admin_token}"}

    # Profile read & validation (currency must stay VND, timezone must be valid IANA)
    prof_res = client.get("/api/v1/org/profile", headers=headers)
    assert prof_res.status_code == 200
    assert prof_res.json()["default_timezone"] == "Asia/Ho_Chi_Minh"
    assert prof_res.json()["default_currency"] == "VND"

    bad_cur = client.patch(
        "/api/v1/org/profile",
        headers=headers,
        json={"default_currency": "USD"},
    )
    assert bad_cur.status_code == 422

    bad_tz = client.patch(
        "/api/v1/org/profile",
        headers=headers,
        json={"default_timezone": "Invalid/Mars"},
    )
    assert bad_tz.status_code == 422

    ok_prof = client.patch(
        "/api/v1/org/profile",
        headers=headers,
        json={"business_name": "Chuỗi Bán Lẻ Retail Signal", "reporting_calendar": "RETAIL_7DAY"},
    )
    assert ok_prof.status_code == 200
    assert ok_prof.json()["business_name"] == "Chuỗi Bán Lẻ Retail Signal"
    assert ok_prof.json()["reporting_calendar"] == "RETAIL_7DAY"

    # Locations backfilled: UNKNOWN + 2 stores from InventoryLocationStock
    loc_res = client.get("/api/v1/org/locations", headers=headers)
    assert loc_res.status_code == 200
    locs = loc_res.json()["items"]
    names = {item["location_name"] for item in locs}
    assert "Cửa hàng An Bình" in names
    assert "Cửa hàng Bình Minh" in names
    unknown_loc = next(item for item in locs if item["is_system_unknown"])
    assert unknown_loc["location_type"] == "UNKNOWN"

    # Protecting UNKNOWN bucket from deactivation
    deact_unknown = client.patch(
        f"/api/v1/org/locations/{unknown_loc['location_id']}",
        headers=headers,
        json={"status": "INACTIVE"},
    )
    assert deact_unknown.status_code == 422

    # Create warehouse + duplicate check
    create_wh = client.post(
        "/api/v1/org/locations",
        headers=headers,
        json={
            "location_code": "WH-CENTER",
            "location_name": "Kho Trung Tâm Test",
            "location_type": "WAREHOUSE",
            "region_name": "Miền Nam",
        },
    )
    assert create_wh.status_code == 201
    dup_wh = client.post(
        "/api/v1/org/locations",
        headers=headers,
        json={
            "location_code": "WH-CENTER",
            "location_name": "Kho Khác",
            "location_type": "WAREHOUSE",
        },
    )
    assert dup_wh.status_code == 409

    # Calendar CRUD
    cal_put = client.put(
        "/api/v1/org/calendar/days",
        headers=headers,
        json={
            "calendar_date": "2026-10-02",
            "day_status": "HOLIDAY",
            "label": "Ngày lễ nội bộ",
        },
    )
    assert cal_put.status_code == 200
    cal_id = cal_put.json()["calendar_id"]
    cal_list = client.get("/api/v1/org/calendar", headers=headers)
    assert cal_list.status_code == 200
    assert any(d["calendar_id"] == cal_id for d in cal_list.json()["items"])
    cal_del = client.delete(f"/api/v1/org/calendar/days/{cal_id}", headers=headers)
    assert cal_del.status_code == 204

    # Conservative channel mappings: no blind store assignment
    map_res = client.get("/api/v1/org/channel-mappings", headers=headers)
    assert map_res.status_code == 200
    map_data = map_res.json()
    assert map_data["verified_count"] == 0
    assert map_data["unmapped_count"] >= 3
    for m in map_data["items"]:
        assert m["mapping_status"] == "UNMAPPED"
        assert m["location_id"] == unknown_loc["location_id"]

    # Honest NOT_APPLICABLE branch performance before verified mappings exist
    bp_unmapped = client.get("/api/v1/org/branch-performance", headers=headers)
    assert bp_unmapped.status_code == 200
    bp_json = bp_unmapped.json()
    assert bp_json["status"] == "NOT_APPLICABLE"
    assert bp_json["coverage_pct"] == 0.0
    assert bp_json["total_revenue"] == 320_000
    assert bp_json["mapped_revenue"] == 0
    assert bp_json["unmapped_revenue"] == 320_000
    assert bp_json["reconciliation_delta"] == 0


def test_deny_by_default_cross_location_isolation_and_reconciliation(
    org_pg_env: _OrgPgCtx,
) -> None:
    client = TestClient(app)
    admin_token = _login(client, "admin_org", "AdminPassword#2026")
    mgr_token = _login(client, "mgr_store_a", "MgrPassword#2026")
    analyst_token = _login(client, "analyst_none", "AnalystPassword#2026")

    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    mgr_headers = {"Authorization": f"Bearer {mgr_token}"}
    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}

    # 1. SCOPED user with 0 memberships is denied across read/write/export/AI
    assert client.get("/api/v1/org/locations", headers=analyst_headers).json()["total"] == 0
    for method, url, kwargs in [
        ("GET", "/api/v1/inventory", {}),
        ("GET", "/api/v1/products/prd_000000000000000a", {}),
        ("GET", "/api/v1/analytics/overview", {}),
        ("POST", "/api/v1/metrics/query", {"json": {"metric_ids": ["gross_revenue"]}}),
        ("GET", "/api/v1/reports/preview?report_type=current_inventory", {}),
        ("GET", "/api/v1/reports/preview?report_type=daily_revenue", {}),
        (
            "POST",
            "/api/v1/ai/insights",
            {"json": {"question": "Tổng quan doanh thu?", "context_scope": "analytics"}},
        ),
    ]:
        resp = client.request(method, url, headers=analyst_headers, **kwargs)
        assert resp.status_code == 403, f"Expected 403 for {method} {url}, got {resp.status_code}: {resp.text}"
        assert resp.json()["error_code"] == "LOCATION_ACCESS_DENIED"

    assert (
        client.post(
            "/api/v1/inventory/adjustments",
            headers=mgr_headers,
            json={
                "product_id": "prd_000000000000000a",
                "adjustment_type": "CORRECTION",
                "quantity_delta": -1,
                "reason": "Kiểm kê kho",
            },
        ).status_code
        == 403
    )

    # 2. Admin assigns Store A membership to mgr_store_a & verifies CH_AN_BINH -> Store A, CH_BINH_MINH -> Store B
    locs = client.get("/api/v1/org/locations", headers=admin_headers).json()["items"]
    loc_a = next(i for i in locs if i["location_name"] == "Cửa hàng An Bình")
    loc_b = next(i for i in locs if i["location_name"] == "Cửa hàng Bình Minh")

    memberships = client.get("/api/v1/org/memberships", headers=admin_headers).json()["users"]
    mgr_view = next(u for u in memberships if u["username"] == "mgr_store_a")
    put_mem = client.put(
        f"/api/v1/org/memberships/{mgr_view['user_id']}",
        headers=admin_headers,
        json={"location_access_mode": "SCOPED", "location_ids": [loc_a["location_id"]]},
    )
    assert put_mem.status_code == 200
    assert put_mem.json()["location_ids"] == [loc_a["location_id"]]

    mappings = client.get("/api/v1/org/channel-mappings", headers=admin_headers).json()["items"]
    map_a = next(m for m in mappings if m["legacy_channel"] == "CH_AN_BINH")
    map_b = next(m for m in mappings if m["legacy_channel"] == "CH_BINH_MINH")

    assert (
        client.put(
            f"/api/v1/org/channel-mappings/{map_a['mapping_id']}",
            headers=admin_headers,
            json={
                "location_id": loc_a["location_id"],
                "mapping_status": "VERIFIED",
                "notes": "Xác nhận mã kênh Store A",
            },
        ).status_code
        == 200
    )
    assert (
        client.put(
            f"/api/v1/org/channel-mappings/{map_b['mapping_id']}",
            headers=admin_headers,
            json={
                "location_id": loc_b["location_id"],
                "mapping_status": "VERIFIED",
                "notes": "Xác nhận mã kênh Store B",
            },
        ).status_code
        == 200
    )

    # 3. Verify Branch Performance reconciliation (CH_AN_BINH=150k, CH_BINH_MINH=120k, Tại cửa hàng=50k => total=320k, coverage=84.38%)
    bp_res = client.get("/api/v1/org/branch-performance", headers=admin_headers)
    assert bp_res.status_code == 200
    bp = bp_res.json()
    assert bp["status"] == "APPLICABLE"
    assert bp["mapped_revenue"] == 270_000
    assert bp["unmapped_revenue"] == 50_000
    assert bp["total_revenue"] == 320_000
    assert bp["reconciliation_delta"] == 0
    assert bp["coverage_pct"] == 84.38
    assert bp["unknown_bucket"] is not None
    assert bp["unknown_bucket"]["revenue"] == 50_000

    # 4. Store A manager sees ONLY Store A across read/write/export & is rejected (403) on Store B
    inv_a = client.get("/api/v1/inventory", headers=mgr_headers)
    assert inv_a.status_code == 200
    inv_items = inv_a.json()["items"]
    assert [i["external_product_id"] for i in inv_items] == ["SKU-A"]
    assert inv_items[0]["on_hand_quantity"] == 20

    assert client.get("/api/v1/products/prd_000000000000000a", headers=mgr_headers).status_code == 200
    cross_prod = client.get("/api/v1/products/prd_000000000000000b", headers=mgr_headers)
    assert cross_prod.status_code == 403
    assert cross_prod.json()["error_code"] == "LOCATION_ACCESS_DENIED"

    # Write check: Store A adjustment succeeds, Store B adjustment -> 403
    ok_adj = client.post(
        "/api/v1/inventory/adjustments",
        headers=mgr_headers,
        json={
            "product_id": "prd_000000000000000a",
            "adjustment_type": "CORRECTION",
            "quantity_delta": -1,
            "reason": "Kiểm kê Store A",
        },
    )
    assert ok_adj.status_code == 200
    bad_adj = client.post(
        "/api/v1/inventory/adjustments",
        headers=mgr_headers,
        json={
            "product_id": "prd_000000000000000b",
            "adjustment_type": "CORRECTION",
            "quantity_delta": -1,
            "reason": "Kiểm kê trái phép Store B",
        },
    )
    assert bad_adj.status_code == 403

    # Inventory import preview check: Store A CSV ok, Store B CSV -> 403
    ok_imp = client.post(
        "/api/v1/inventory/imports/preview",
        headers=mgr_headers,
        json={
            "filename": "store_a_stock.csv",
            "csv_text": (
                "snapshot_date,product_id,location,quantity_on_hand,currency\n"
                "2026-10-03,SKU-A,Cửa hàng An Bình,22,VND\n"
            ),
            "source_confirmed": True,
        },
    )
    assert ok_imp.status_code == 200
    bad_imp = client.post(
        "/api/v1/inventory/imports/preview",
        headers=mgr_headers,
        json={
            "filename": "store_b_stock.csv",
            "csv_text": (
                "snapshot_date,product_id,location,quantity_on_hand,currency\n"
                "2026-10-03,SKU-B,Cửa hàng Bình Minh,18,VND\n"
            ),
            "source_confirmed": True,
        },
    )
    assert bad_imp.status_code == 403

    # Metrics + Analytics scoped to Store A (150k, NOT 320k), cross-store -> 403
    m_ok = client.post(
        "/api/v1/metrics/query",
        headers=mgr_headers,
        json={"metric_ids": ["gross_revenue", "distinct_orders"]},
    )
    assert m_ok.status_code == 200, m_ok.text
    rev_metric = m_ok.json()["metrics"]["gross_revenue"]
    assert rev_metric["value"] == 150_000

    m_cross = client.post(
        "/api/v1/metrics/query",
        headers=mgr_headers,
        json={
            "metric_ids": ["gross_revenue"],
            "filters": {"location_id": loc_b["location_id"]},
        },
    )
    assert m_cross.status_code == 403

    ov_ok = client.get("/api/v1/analytics/overview", headers=mgr_headers)
    assert ov_ok.status_code == 200
    assert ov_ok.json()["total_revenue"] == 150_000
    assert (
        client.get(
            f"/api/v1/analytics/overview?location_id={loc_b['location_id']}",
            headers=mgr_headers,
        ).status_code
        == 403
    )

    # Reports preview + CSV export scoped to Store A
    rep_rev = client.get(
        "/api/v1/reports/preview?report_type=daily_revenue",
        headers=mgr_headers,
    )
    assert rep_rev.status_code == 200
    assert rep_rev.json()["summary"]["total_revenue"] == 150_000

    rep_cross_inv = client.get(
        "/api/v1/reports/preview?report_type=current_inventory&location=Cửa+hàng+Bình+Minh",
        headers=mgr_headers,
    )
    assert rep_cross_inv.status_code == 403

    csv_inv = client.get(
        "/api/v1/reports/export.csv?report_type=current_inventory",
        headers=mgr_headers,
    )
    assert csv_inv.status_code == 200
    assert "Cửa hàng An Bình" in csv_inv.text
    assert "Cửa hàng Bình Minh" not in csv_inv.text

    # Saved preference persistence + cross-location 403
    pref_bad = client.put(
        "/api/v1/org/preference",
        headers=mgr_headers,
        json={"selected_location_id": loc_b["location_id"]},
    )
    assert pref_bad.status_code == 403

    pref_ok = client.put(
        "/api/v1/org/preference",
        headers=mgr_headers,
        json={"selected_location_id": loc_a["location_id"]},
    )
    assert pref_ok.status_code == 200
    assert pref_ok.json()["selected_location_id"] == loc_a["location_id"]
    assert (
        client.get("/api/v1/org/preference", headers=mgr_headers).json()["selected_location_id"]
        == loc_a["location_id"]
    )
