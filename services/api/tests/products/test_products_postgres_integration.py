from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date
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
from app.modules.auth.service import bootstrap_admin_user
from app.modules.products.models import InventoryAdjustment, InventoryItem, Product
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


class _ProductsPgCtx:
    def __init__(self, scoped_dsn: str, schema_name: str) -> None:
        self.scoped_dsn = scoped_dsn
        self.schema_name = schema_name


@pytest.fixture
def products_pg_schema() -> Iterator[_ProductsPgCtx]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for PostgreSQL Products integration tests.")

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
            platform_job_worker_enabled=False,
        )
        yield _ProductsPgCtx(scoped_dsn=scoped_dsn, schema_name=schema_name)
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
                username="prod_admin",
                display_name="Quản trị viên",
                password="AdminInitPassword#2026",
            )
            user.must_change_password = False
            session.commit()
    finally:
        eng.dispose()

    login_ready = client.post(
        "/api/v1/auth/login",
        json={"username": "prod_admin", "password": "AdminInitPassword#2026"},
    )
    assert login_ready.status_code == 200
    return str(login_ready.json()["access_token"])


def _create_role_token(
    client: TestClient,
    *,
    admin_token: str,
    username: str,
    display_name: str,
    role: str,
) -> str:
    temp_pw = f"TempPass_{role}_2026!"
    created = client.post(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "username": username,
            "display_name": display_name,
            "role": role,
            "temporary_password": temp_pw,
            # Head-office accounts are named as such: without this a new account sees no store at all
            "location_access_mode": "ALL_LOCATIONS",
        },
    )
    assert created.status_code == 201

    login_init = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": temp_pw},
    )
    assert login_init.status_code == 200
    init_token = login_init.json()["access_token"]

    final_pw = f"FinalPass_{role}_2026!!"
    chg = client.post(
        "/api/v1/auth/change-password",
        headers={"Authorization": f"Bearer {init_token}"},
        json={"current_password": temp_pw, "new_password": final_pw},
    )
    assert chg.status_code == 200
    login_final = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": final_pw},
    )
    assert login_final.status_code == 200
    return str(login_final.json()["access_token"])


def test_migration_downgrade_and_reupgrade_for_products_0004(
    products_pg_schema: _ProductsPgCtx,
) -> None:
    eng = create_engine(products_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with eng.connect() as conn:
            conn.execute(text(f'SET search_path TO "{products_pg_schema.schema_name}"'))
            conn.commit()
            cfg = Config(str(_API_DIR / "alembic.ini"))
            cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
            cfg.attributes["skip_logging_config"] = True
            cfg.attributes["connection"] = conn
            cfg.attributes["target_schema"] = products_pg_schema.schema_name
            cfg.attributes["database_url"] = products_pg_schema.scoped_dsn

            command.downgrade(cfg, "20261123_0003")
            tables_after_down = {
                row[0]
                for row in conn.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = :schema"),
                    {"schema": products_pg_schema.schema_name},
                ).all()
            }
            assert "products" not in tables_after_down
            assert "inventory_adjustments" not in tables_after_down
            assert "auth_users" in tables_after_down
            assert "sales_orders" in tables_after_down

            command.upgrade(cfg, "head")
            tables_after_up = {
                row[0]
                for row in conn.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = :schema"),
                    {"schema": products_pg_schema.schema_name},
                ).all()
            }
            assert {
                "product_categories",
                "products",
                "inventory_items",
                "inventory_adjustments",
                "product_import_batches",
                "product_import_errors",
            }.issubset(tables_after_up)
    finally:
        eng.dispose()


def test_products_rbac_crud_decimal_and_not_found(products_pg_schema: _ProductsPgCtx) -> None:
    with TestClient(app) as client:
        admin_token = _bootstrap_admin_token(client, products_pg_schema.scoped_dsn)
        manager_token = _create_role_token(
            client,
            admin_token=admin_token,
            username="mgr_one",
            display_name="Quản lý",
            role="manager",
        )
        analyst_token = _create_role_token(
            client,
            admin_token=admin_token,
            username="analyst_one",
            display_name="Phân tích",
            role="analyst",
        )
        viewer_token = _create_role_token(
            client,
            admin_token=admin_token,
            username="viewer_one",
            display_name="Người xem",
            role="viewer",
        )

        # Unauthenticated blocked
        assert client.get("/api/v1/products").status_code == 401

        # Manager creates product with Decimal precision and initial stock
        created = client.post(
            "/api/v1/products",
            headers={"Authorization": f"Bearer {manager_token}"},
            json={
                "external_product_id": "SP-CF-101",
                "product_name": "Cà phê Moka Cầu Đất",
                "category": "Cà phê hạt",
                "selling_price": "185000.50",
                "cost_price": None,
                "currency": "VND",
                "reorder_point": 15,
                "status": "ACTIVE",
                "initial_stock": 20,
            },
        )
        assert created.status_code == 201
        prod = created.json()
        prd_id = prod["product_id"]
        assert prod["selling_price"] == "185000.5"
        assert prod["cost_price"] is None
        assert prod["on_hand_quantity"] == 20
        assert prod["needs_attention"] is True
        assert prod["attention_reasons"] == ["MISSING_COST_PRICE"]

        # Duplicate external_product_id rejected with 409 PRODUCT_CONFLICT
        dup = client.post(
            "/api/v1/products",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "external_product_id": "SP-CF-101",
                "product_name": "Tên khác",
                "category": "Cà phê hạt",
            },
        )
        assert dup.status_code == 409
        assert dup.json()["error_code"] == "PRODUCT_CONFLICT"

        # Analyst & Viewer can read catalog/detail/inventory/history, CANNOT write/adjust
        for ro_token in (analyst_token, viewer_token):
            r_list = client.get(
                "/api/v1/products",
                headers={"Authorization": f"Bearer {ro_token}"},
            )
            assert r_list.status_code == 200
            assert r_list.json()["total"] == 1

            r_detail = client.get(
                f"/api/v1/products/{prd_id}",
                headers={"Authorization": f"Bearer {ro_token}"},
            )
            assert r_detail.status_code == 200

            r_inv = client.get(
                "/api/v1/inventory",
                headers={"Authorization": f"Bearer {ro_token}"},
            )
            assert r_inv.status_code == 200

            r_hist = client.get(
                f"/api/v1/inventory/{prd_id}/history",
                headers={"Authorization": f"Bearer {ro_token}"},
            )
            assert r_hist.status_code == 200
            assert r_hist.json()["total"] == 1

            r_create = client.post(
                "/api/v1/products",
                headers={"Authorization": f"Bearer {ro_token}"},
                json={"external_product_id": "SP-NO", "product_name": "Bị chặn", "category": "Khác"},
            )
            assert r_create.status_code == 403

            r_patch = client.patch(
                f"/api/v1/products/{prd_id}",
                headers={"Authorization": f"Bearer {ro_token}"},
                json={"status": "INACTIVE"},
            )
            assert r_patch.status_code == 403

            r_preview = client.post(
                "/api/v1/products/preview",
                headers={"Authorization": f"Bearer {ro_token}"},
                json={
                    "filename": "p.csv",
                    "csv_text": "product_id,product_name\nSP-NO,Blocked",
                    "source_confirmed": True,
                },
            )
            assert r_preview.status_code == 403

            r_adj = client.post(
                "/api/v1/inventory/adjustments",
                headers={"Authorization": f"Bearer {ro_token}"},
                json={
                    "product_id": prd_id,
                    "adjustment_type": "RESTOCK",
                    "quantity_delta": 5,
                    "reason": "Thử vượt quyền",
                },
            )
            assert r_adj.status_code == 403

        # Admin soft-deactivates product and supplies cost_price
        patched = client.patch(
            f"/api/v1/products/{prd_id}",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={
                "cost_price": "110000",
                "status": "INACTIVE",
            },
        )
        assert patched.status_code == 200
        assert patched.json()["status"] == "INACTIVE"
        assert patched.json()["cost_price"] == "110000"
        assert patched.json()["needs_attention"] is False

        # Non-existent product_id clearly returns 404 PRODUCT_NOT_FOUND
        missing_prod = client.get(
            "/api/v1/products/SP-DOES-NOT-EXIST",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert missing_prod.status_code == 404
        assert missing_prod.json()["error_code"] == "PRODUCT_NOT_FOUND"

        missing_hist = client.get(
            "/api/v1/inventory/SP-DOES-NOT-EXIST/history",
            headers={"Authorization": f"Bearer {admin_token}"},
        )
        assert missing_hist.status_code == 404
        assert missing_hist.json()["error_code"] == "PRODUCT_NOT_FOUND"


def test_products_csv_preview_commit_and_sales_immutability(
    products_pg_schema: _ProductsPgCtx,
) -> None:
    # Seed a historical committed Sales order in isolated schema ONLY to verify linkage + immutability
    eng = create_engine(products_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(eng) as session:
            admin, _ = bootstrap_admin_user(
                session,
                username="sales_admin",
                display_name="Admin Sales",
                password="SalesAdminInit#2026",
            )
            admin.must_change_password = False
            batch = SalesImportBatch(
                public_id="imp_0123456789abcdef01",
                source_namespace="default_retail",
                source_profile="standard_retail_vnd",
                data_classification="DEMO_SYNTHETIC_DATA",
                currency="VND",
                original_filename="hist_sales.csv",
                file_checksum_sha256="a" * 64,
                file_size_bytes=120,
                raw_artifact_relpath="bronze/sales_uploads/batch=imp_0123/raw.csv",
                import_status="COMMITTED",
                publish_status="PUBLISHED",
                total_rows=2,
                valid_rows=2,
                created_by_user_id=admin.id,
            )
            session.add(batch)
            session.flush()

            order = SalesOrder(
                public_id="ord_0123456789abcdef01",
                source_namespace="default_retail",
                external_order_id="DH-OLD-01",
                order_date=date(2026, 11, 20),
                channel="Cửa hàng",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=2,
                total_quantity=5,
                total_revenue=Decimal("250000"),
                content_hash_sha256="b" * 64,
                import_batch_id=batch.id,
            )
            session.add(order)
            session.flush()

            session.add_all(
                [
                    SalesOrderItem(
                        order_id=order.id,
                        product_id="SP-LINKED",
                        product_name="Tên Lịch Sử Trên Hóa Đơn",
                        category="Đồ uống",
                        quantity=2,
                        unit_price=Decimal("50000"),
                        line_revenue=Decimal("100000"),
                        source_row_number=2,
                    ),
                    SalesOrderItem(
                        order_id=order.id,
                        product_id="SP-MISSING-CAT",
                        product_name="Sản phẩm chưa vào danh mục",
                        category="Đồ uống",
                        quantity=3,
                        unit_price=Decimal("50000"),
                        line_revenue=Decimal("150000"),
                        source_row_number=3,
                    ),
                ]
            )
            session.commit()
    finally:
        eng.dispose()

    with TestClient(app) as client:
        # Finish admin password change on sales_admin
        l0 = client.post(
            "/api/v1/auth/login",
            json={"username": "sales_admin", "password": "SalesAdminInit#2026"},
        )
        t0 = l0.json()["access_token"]
        client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {t0}"},
            json={
                "current_password": "SalesAdminInit#2026",
                "new_password": "SalesAdminStrong#2026!",
            },
        )
        token = client.post(
            "/api/v1/auth/login",
            json={"username": "sales_admin", "password": "SalesAdminStrong#2026!"},
        ).json()["access_token"]

        # Catalog initially empty -> detects BOTH unmatched Sales products safely
        list_before = client.get("/api/v1/products", headers={"Authorization": f"Bearer {token}"})
        assert list_before.status_code == 200
        assert list_before.json()["unmatched_sales_count"] == 2

        # Step 1: Invalid CSV preview blocks commit
        bad_prev = client.post(
            "/api/v1/products/preview",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "filename": "bad_items.csv",
                "csv_text": "ma_san_pham,ten_san_pham,gia_ban\nSP-X,Tên A,-100\n",
                "source_confirmed": True,
            },
        )
        assert bad_prev.status_code == 200
        assert bad_prev.json()["can_commit"] is False
        bad_id = bad_prev.json()["import_id"]
        bad_commit = client.post(
            f"/api/v1/products/preview/{bad_id}/commit",
            headers={"Authorization": f"Bearer {token}"},
            json={},
        )
        assert bad_commit.status_code == 409

        # Step 2: Valid CSV imports SP-LINKED with different catalog name/price
        valid_csv = (
            "ma_san_pham,ten_san_pham,danh_muc,gia_ban,gia_von,ton_kho,muc_toi_thieu\n"
            "SP-LINKED,Tên Danh Mục Hiện Tại,Đồ uống,75000,45000,30,5\n"
            "SP-NEW-2,Bánh quy bơ,Bánh kẹo,42000,25000,0,5\n"
        )
        prev_ok = client.post(
            "/api/v1/products/preview",
            headers={"Authorization": f"Bearer {token}"},
            json={"filename": "valid_catalog.csv", "csv_text": valid_csv, "source_confirmed": True},
        )
        assert prev_ok.status_code == 200
        assert prev_ok.json()["can_commit"] is True
        imp_id = prev_ok.json()["import_id"]

        commit_ok = client.post(
            f"/api/v1/products/preview/{imp_id}/commit",
            headers={"Authorization": f"Bearer {token}"},
            json={},
        )
        assert commit_ok.status_code == 200
        assert commit_ok.json()["batch"]["inserted_products_count"] == 2
        assert commit_ok.json()["batch"]["stock_initialized_count"] == 1

        # Re-commit is idempotent
        recommit = client.post(
            f"/api/v1/products/preview/{imp_id}/commit",
            headers={"Authorization": f"Bearer {token}"},
            json={},
        )
        assert recommit.status_code == 200
        assert recommit.json()["idempotent_replay"] is True

        # Re-upload exact duplicate file -> DUPLICATE_SKIP (0 new inserts)
        dup_prev = client.post(
            "/api/v1/products/preview",
            headers={"Authorization": f"Bearer {token}"},
            json={"filename": "dup_catalog.csv", "csv_text": valid_csv, "source_confirmed": True},
        )
        assert dup_prev.status_code == 200
        assert dup_prev.json()["duplicate_products_count"] == 2
        assert dup_prev.json()["new_products_count"] == 0

        # Modified price for SP-LINKED in CSV -> flagged CONFLICT
        conflict_csv = (
            "ma_san_pham,ten_san_pham,danh_muc,gia_ban\n"
            "SP-LINKED,Tên Danh Mục Hiện Tại,Đồ uống,99000\n"
        )
        conf_prev = client.post(
            "/api/v1/products/preview",
            headers={"Authorization": f"Bearer {token}"},
            json={"filename": "conf.csv", "csv_text": conflict_csv, "source_confirmed": True},
        )
        assert conf_prev.status_code == 200
        assert conf_prev.json()["conflict_products_count"] == 1
        assert conf_prev.json()["can_commit"] is False

        # Detail check: Sales link reflects historical order while preserving original sales_order_items name/price!
        detail = client.get(
            "/api/v1/products/SP-LINKED",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert detail.status_code == 200
        payload = detail.json()
        assert payload["sales_link"]["linked_orders_count"] == 1
        assert payload["sales_link"]["linked_quantity_sold"] == 2
        assert payload["sales_link"]["linked_revenue"] == "100000"
        assert payload["sales_link"]["historical_name_mismatch"] is True
        assert payload["sales_link"]["historical_names"] == ["Tên Lịch Sử Trên Hóa Đơn"]
        # Updating SP-LINKED in catalog must NOT mutate sales_order_items!
        client.patch(
            "/api/v1/products/SP-LINKED",
            headers={"Authorization": f"Bearer {token}"},
            json={"product_name": "Tên Mới Sau Đổi Giá", "selling_price": "95000"},
        )

    eng2 = create_engine(products_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(eng2) as session:
            sales_item = session.execute(
                select(SalesOrderItem).where(SalesOrderItem.product_id == "SP-LINKED")
            ).scalar_one()
            assert sales_item.product_name == "Tên Lịch Sử Trên Hóa Đơn"
            assert sales_item.unit_price == Decimal("50000")
            # Stock must remain 30 (never deduced automatically from historical revenue)
            inv = session.execute(
                select(InventoryItem)
                .join(Product, Product.id == InventoryItem.product_id)
                .where(Product.external_product_id == "SP-LINKED")
            ).scalar_one()
            assert inv.on_hand_quantity == 30
    finally:
        eng2.dispose()


def test_inventory_adjustment_audit_idempotency_and_concurrency_lock(
    products_pg_schema: _ProductsPgCtx,
) -> None:
    with TestClient(app) as client:
        token = _bootstrap_admin_token(client, products_pg_schema.scoped_dsn)
        created = client.post(
            "/api/v1/products",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "external_product_id": "SP-STOCK-01",
                "product_name": "Sữa tươi thanh trùng",
                "category": "Sữa",
                "selling_price": "38000",
                "initial_stock": 10,
            },
        )
        assert created.status_code == 201
        prd_id = created.json()["product_id"]

        # Negative overflow adjustment fails cleanly and rolls back
        over = client.post(
            "/api/v1/inventory/adjustments",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "product_id": prd_id,
                "adjustment_type": "DAMAGE_LOSS",
                "quantity_delta": -15,
                "reason": "Thử trừ vượt tồn",
            },
        )
        assert over.status_code == 409
        assert over.json()["error_code"] == "INSUFFICIENT_STOCK"

        # Idempotency key prevents duplicate application
        adj1 = client.post(
            "/api/v1/inventory/adjustments",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "product_id": prd_id,
                "adjustment_type": "RESTOCK",
                "quantity_delta": 5,
                "reason": "Nhập bổ sung 5 hộp",
                "idempotency_key": "idem_restock_5_box",
            },
        )
        assert adj1.status_code == 200
        assert adj1.json()["on_hand_quantity"] == 15
        assert adj1.json()["idempotent_replay"] is False

        adj1_replay = client.post(
            "/api/v1/inventory/adjustments",
            headers={"Authorization": f"Bearer {token}"},
            json={
                "product_id": prd_id,
                "adjustment_type": "RESTOCK",
                "quantity_delta": 5,
                "reason": "Nhập bổ sung 5 hộp",
                "idempotency_key": "idem_restock_5_box",
            },
        )
        assert adj1_replay.status_code == 200
        assert adj1_replay.json()["idempotent_replay"] is True
        assert adj1_replay.json()["on_hand_quantity"] == 15

        # Concurrent stock deductions (-9 twice against stock=15) -> strictly 1 succeeds, 1 gets 409
        def _worker(idx: int) -> int:
            with TestClient(app) as local_client:
                resp = local_client.post(
                    "/api/v1/inventory/adjustments",
                    headers={"Authorization": f"Bearer {token}"},
                    json={
                        "product_id": prd_id,
                        "adjustment_type": "CORRECTION",
                        "quantity_delta": -9,
                        "reason": f"Xuất đồng thời {idx}",
                    },
                )
                return resp.status_code

        with ThreadPoolExecutor(max_workers=2) as pool_exec:
            statuses = sorted(pool_exec.map(_worker, [1, 2]))
        assert statuses == [200, 409]

        hist = client.get(
            f"/api/v1/inventory/{prd_id}/history",
            headers={"Authorization": f"Bearer {token}"},
        )
        assert hist.status_code == 200
        assert hist.json()["on_hand_quantity"] == 6
        assert hist.json()["total"] == 3  # initial(10) + restock(+5) + 1 successful (-9)


def test_controlled_product_repair_and_inventory_snapshot_import_e2e(
    products_pg_schema: _ProductsPgCtx,
) -> None:
    """Verify migration downgrade/upgrade, controlled DEMO repair, inventory CSV 2-step import, and RBAC."""
    # Check reversible migration 20261123_0005 -> 20261123_0004 -> head on isolated schema
    mig_engine = create_engine(products_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with mig_engine.connect() as mig_conn:
            mig_conn.execute(text(f'SET search_path TO "{products_pg_schema.schema_name}"'))
            mig_conn.commit()
            cfg = Config(str(_API_DIR / "alembic.ini"))
            cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
            cfg.attributes["skip_logging_config"] = True
            cfg.attributes["connection"] = mig_conn
            cfg.attributes["target_schema"] = products_pg_schema.schema_name
            cfg.attributes["database_url"] = products_pg_schema.scoped_dsn
            command.downgrade(cfg, "20261123_0004")
            command.upgrade(cfg, "head")
    finally:
        mig_engine.dispose()

    with TestClient(app) as client:
        admin_token = _bootstrap_admin_token(client, products_pg_schema.scoped_dsn)
        viewer_token = _create_role_token(
            client,
            admin_token=admin_token,
            username="inv_viewer",
            display_name="Người xem kho",
            role="viewer",
        )
        manager_token = _create_role_token(
            client,
            admin_token=admin_token,
            username="inv_manager",
            display_name="Quản lý kho",
            role="manager",
        )

        # 1. Seed a legacy imported product missing selling_price & unit (like pre-fix list_price import) + linked Sales order
        eng = create_engine(products_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(eng) as session:
                admin_id = session.execute(
                    select(AuthUser.id).where(AuthUser.username == "prod_admin")
                ).scalar_one()
                sales_batch = SalesImportBatch(
                    public_id="sib_fix_test_0001",
                    source_profile="standard_retail_vnd",
                    source_namespace="default_retail",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    currency="VND",
                    original_filename="sales_fix.csv",
                    file_checksum_sha256="c" * 64,
                    file_size_bytes=120,
                    raw_artifact_relpath="bronze/sales_uploads/batch=sib_fix_test_0001/raw.csv",
                    import_status="COMMITTED",
                    publish_status="PUBLISHED",
                    total_rows=1,
                    valid_rows=1,
                    error_rows=0,
                    inserted_orders_count=1,
                    inserted_items_count=1,
                    created_by_user_id=admin_id,
                )
                session.add(sales_batch)
                session.flush()
                order = SalesOrder(
                    public_id="ord_fix_test_0001",
                    source_namespace="default_retail",
                    external_order_id="ORD-FIX-1",
                    order_date=date(2026, 11, 20),
                    channel="Cửa hàng",
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    item_count=1,
                    total_quantity=2,
                    total_revenue=Decimal("76000"),
                    content_hash_sha256="d" * 64,
                    import_batch_id=sales_batch.id,
                )
                session.add(order)
                session.flush()
                session.add(
                    SalesOrderItem(
                        order_id=order.id,
                        product_id="P-0001",
                        product_name="Sữa tươi ít đường",
                        category="Sữa",
                        quantity=2,
                        unit_price=Decimal("38000"),
                        line_revenue=Decimal("76000"),
                        source_row_number=2,
                    )
                )
                session.commit()
        finally:
            eng.dispose()

        # Import legacy-style CSV without list_price/selling_price (simulates pre-fix DB state)
        pre_fix_csv = (
            "product_id,product_name,category,currency,cost_price\n"
            "P-0001,Sữa tươi ít đường,Sữa,VND,29000\n"
            "P-0002,Trà ô long lạnh,Đồ uống,VND,9000\n"
        )
        p0 = client.post(
            "/api/v1/products/preview",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={"filename": "prefixed.csv", "csv_text": pre_fix_csv, "source_confirmed": True},
        )
        assert p0.status_code == 200
        client.post(
            f"/api/v1/products/preview/{p0.json()['import_id']}/commit",
            headers={"Authorization": f"Bearer {admin_token}"},
            json={},
        )

        # 2. Re-import with list_price + unit + is_active -> REPAIR_UPDATE fixes both products cleanly!
        repaired_csv = (
            "product_id,product_name,category,unit,currency,list_price,cost_price,is_active\n"
            "P-0001,Sữa tươi ít đường,Sữa,hộp,VND,38000,29000,true\n"
            "P-0002,Trà ô long lạnh,Đồ uống,chai,VND,15000,9000,false\n"
        )
        p_repair = client.post(
            "/api/v1/products/preview",
            headers={"Authorization": f"Bearer {manager_token}"},
            json={"filename": "products_master.csv", "csv_text": repaired_csv, "source_confirmed": True},
        )
        assert p_repair.status_code == 200
        assert p_repair.json()["can_commit"] is True
        assert p_repair.json()["repaired_products_count"] == 2
        c_repair = client.post(
            f"/api/v1/products/preview/{p_repair.json()['import_id']}/commit",
            headers={"Authorization": f"Bearer {manager_token}"},
            json={},
        )
        assert c_repair.status_code == 200
        assert c_repair.json()["batch"]["repaired_products_count"] == 2

        d1 = client.get("/api/v1/products/P-0001", headers={"Authorization": f"Bearer {viewer_token}"})
        d2 = client.get("/api/v1/products/P-0002", headers={"Authorization": f"Bearer {viewer_token}"})
        assert d1.status_code == 200
        assert d1.json()["product"]["selling_price"] == "38000"
        assert d1.json()["product"]["unit"] == "hộp"
        assert d1.json()["product"]["status"] == "ACTIVE"
        assert d2.json()["product"]["selling_price"] == "15000"
        assert d2.json()["product"]["unit"] == "chai"
        assert d2.json()["product"]["status"] == "INACTIVE"

        # 3. RBAC check on inventory snapshot CSV endpoints: viewer blocked 403
        snap_csv = (
            "snapshot_date,product_id,location,quantity_on_hand,reorder_level,unit,currency\n"
            "2026-11-22,P-0001,Kho trung tâm,40,10,hộp,VND\n"
            "2026-11-22,P-0001,Cửa hàng trung tâm,15,5,hộp,VND\n"
            "2026-11-22,P-0002,Kho trung tâm,20,8,chai,VND\n"
        )
        v_prev = client.post(
            "/api/v1/inventory/imports/preview",
            headers={"Authorization": f"Bearer {viewer_token}"},
            json={"filename": "inventory_snapshot.csv", "csv_text": snap_csv, "source_confirmed": True},
        )
        assert v_prev.status_code == 403

        # 4. Invalid inventory CSV preview blocks commit and returns row errors
        bad_inv_csv = (
            "snapshot_date,product_id,location,quantity_on_hand,reorder_level,unit,currency\n"
            "2026-11-22,P-0001,Kho trung tâm,-5,10,hộp,VND\n"
            "2026-11-22,P-9999,Kho trung tâm,10,5,hộp,VND\n"
        )
        bad_inv = client.post(
            "/api/v1/inventory/imports/preview",
            headers={"Authorization": f"Bearer {manager_token}"},
            json={"filename": "inventory_invalid.csv", "csv_text": bad_inv_csv, "source_confirmed": True},
        )
        assert bad_inv.status_code == 200
        assert bad_inv.json()["can_commit"] is False
        assert bad_inv.json()["error_rows"] == 2
        bad_inv_id = bad_inv.json()["import_id"]
        assert (
            client.post(
                f"/api/v1/inventory/imports/{bad_inv_id}/commit",
                headers={"Authorization": f"Bearer {manager_token}"},
                json={},
            ).status_code
            == 409
        )
        errs = client.get(
            f"/api/v1/inventory/imports/{bad_inv_id}/errors",
            headers={"Authorization": f"Bearer {viewer_token}"},
        )
        assert errs.status_code == 200
        assert errs.json()["total"] == 2

        # 5. Valid inventory snapshot CSV preview + commit + idempotent replay
        good_inv = client.post(
            "/api/v1/inventory/imports/preview",
            headers={"Authorization": f"Bearer {manager_token}"},
            json={"filename": "inventory_snapshot.csv", "csv_text": snap_csv, "source_confirmed": True},
        )
        assert good_inv.status_code == 200
        assert good_inv.json()["can_commit"] is True
        assert good_inv.json()["total_quantity_in_file"] == 75
        inv_id = good_inv.json()["import_id"]
        inv_commit = client.post(
            f"/api/v1/inventory/imports/{inv_id}/commit",
            headers={"Authorization": f"Bearer {manager_token}"},
            json={},
        )
        assert inv_commit.status_code == 200
        assert inv_commit.json()["batch"]["updated_products_count"] == 2
        assert inv_commit.json()["batch"]["adjustments_created_count"] == 2
        assert inv_commit.json()["batch"]["locations_count"] == 2
        assert inv_commit.json()["batch"]["new_snapshots_count"] == 3

        # Re-commit same batch -> idempotent replay
        inv_replay = client.post(
            f"/api/v1/inventory/imports/{inv_id}/commit",
            headers={"Authorization": f"Bearer {manager_token}"},
            json={},
        )
        assert inv_replay.status_code == 200
        assert inv_replay.json()["idempotent_replay"] is True

        # Verify P-0001 stock aggregated across 2 locations (40 + 15 = 55) and adjustment history recorded
        d1_after = client.get("/api/v1/products/P-0001", headers={"Authorization": f"Bearer {viewer_token}"})
        assert d1_after.status_code == 200
        assert d1_after.json()["product"]["on_hand_quantity"] == 55
        assert len(d1_after.json()["location_stocks"]) == 2
        assert d1_after.json()["sales_link"]["linked_revenue"] == "76000"

        h1 = client.get(
            f"/api/v1/inventory/{d1_after.json()['product']['product_id']}/history",
            headers={"Authorization": f"Bearer {viewer_token}"},
        )
        assert h1.status_code == 200
        assert h1.json()["total"] == 1
        assert h1.json()["items"][0]["adjustment_type"] == "SNAPSHOT_IMPORT"
        assert h1.json()["items"][0]["quantity_delta"] == 55
