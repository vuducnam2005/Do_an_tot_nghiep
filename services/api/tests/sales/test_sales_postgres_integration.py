from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import os
from pathlib import Path
import secrets
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Connection, Engine, create_engine, inspect, pool, select, text
from sqlalchemy.orm import Session

from app.core.config import DEFAULT_DATA_PATH, Settings, get_settings
from app.db.session import dispose_cached_engines
from app.main import app
from app.ml.repository import ForecastRepository
from app.ml.router import get_forecast_repository
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.sales.models import SalesImportBatch, SalesOrder
from app.modules.sales.worker import SalesImportWorker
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


@dataclass(frozen=True)
class SalesPgTestContext:
    scoped_dsn: str
    base_dsn: str
    schema_name: str
    target: ValidatedTestTarget
    registry: OwnedSchemaRegistry
    run_id: str
    admin_engine: Engine
    settings: Settings
    lake_root: Path


def _alembic_config_for_connection(
    connection: Connection,
    *,
    target_schema: str,
    database_url: str,
) -> Config:
    cfg = Config(str(_API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
    cfg.attributes["skip_logging_config"] = True
    cfg.attributes["connection"] = connection
    cfg.attributes["target_schema"] = target_schema
    cfg.attributes["database_url"] = database_url
    return cfg


@pytest.fixture
def sales_pg_env(tmp_path: Path) -> Iterator[SalesPgTestContext]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail(
            "PENDING_USER_ACTION / CONFIG_MISSING: TEST_DATABASE_URL is required for real PostgreSQL "
            "integration tests."
        )

    target = validate_test_database_url(
        raw_test_url,
        raw_app_url=os.getenv("DATABASE_URL", ""),
    )
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)

    schema_name: str | None = None
    previous_overrides = app.dependency_overrides.copy()

    try:
        with admin_engine.connect() as setup_conn:
            schema_name = create_owned_test_schema(
                setup_conn,
                target=target,
                registry=registry,
                run_id=run_id,
                prefix="sales_test_",
            )

        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        schema_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with schema_engine.connect() as mig_conn:
                mig_conn.execute(text(f'SET search_path TO "{schema_name}"'))
                mig_conn.commit()
                cfg = _alembic_config_for_connection(
                    mig_conn,
                    target_schema=schema_name,
                    database_url=scoped_dsn,
                )
                command.upgrade(cfg, "head")
        finally:
            schema_engine.dispose()

        lake_root = tmp_path / "sales_root"
        settings = Settings(
            api_env="development",
            database_url=scoped_dsn,
            data_source_path=DEFAULT_DATA_PATH,
            lakehouse_dir=lake_root / "lake",
            metadata_dir=lake_root / "metadata",
            quality_dir=lake_root / "quality",
            analytics_source_mode="gold",
            sales_default_namespace="sales_test_ns",
            sales_default_classification="DEMO_SYNTHETIC_DATA",
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
        )
        app.dependency_overrides[get_settings] = lambda: settings

        yield SalesPgTestContext(
            scoped_dsn=scoped_dsn,
            base_dsn=target.dsn,
            schema_name=schema_name,
            target=target,
            registry=registry,
            run_id=run_id,
            admin_engine=admin_engine,
            settings=settings,
            lake_root=lake_root,
        )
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


def _create_user_in_schema(
    scoped_dsn: str,
    *,
    username: str,
    display_name: str,
    password: str,
    is_admin: bool,
) -> int:
    engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            user = AuthUser(
                username=username,
                display_name=display_name,
                password_hash=hash_password(password),
                is_active=True,
                is_admin=is_admin,
                role="admin" if is_admin else "analyst",
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            session.add(user)
            session.commit()
            return int(user.id)
    finally:
        engine.dispose()


def _login_bearer(client: TestClient, *, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, f"Login failed for {username}: {res.text}"
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_sales_migration_downgrade_upgrade_and_sentinel_isolation(
    sales_pg_env: SalesPgTestContext,
) -> None:
    sentinel_schema: str | None = None
    try:
        with sales_pg_env.admin_engine.connect() as conn:
            sentinel_schema = create_owned_test_schema(
                conn,
                target=sales_pg_env.target,
                registry=sales_pg_env.registry,
                run_id=sales_pg_env.run_id,
                prefix="sales_sentinel_",
            )
            conn.execute(text(f'CREATE TABLE "{sentinel_schema}".sentinel_keep (label text)'))
            conn.execute(
                text(f'INSERT INTO "{sentinel_schema}".sentinel_keep (label) VALUES (:lbl)'),
                {"lbl": "untouched_sentinel"},
            )
            conn.commit()

        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with engine.connect() as conn:
                conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
                conn.commit()
                cfg = _alembic_config_for_connection(
                    conn,
                    target_schema=sales_pg_env.schema_name,
                    database_url=sales_pg_env.scoped_dsn,
                )
                command.downgrade(cfg, "20261122_0001")
                inspector_down = inspect(conn)
                tables_down = set(inspector_down.get_table_names(schema=sales_pg_env.schema_name))
                assert "sales_orders" not in tables_down
                assert "auth_users" in tables_down

                command.upgrade(cfg, "head")
                inspector_up = inspect(conn)
                tables_up = set(inspector_up.get_table_names(schema=sales_pg_env.schema_name))
                expected_sales = {
                    "sales_import_batches",
                    "sales_import_errors",
                    "sales_orders",
                    "sales_order_items",
                    "sales_import_jobs",
                    "sales_publish_state",
                }
                assert expected_sales.issubset(tables_up)
                job_indexes = {
                    idx["name"]
                    for idx in inspector_up.get_indexes("sales_import_jobs", schema=sales_pg_env.schema_name)
                }
                assert "uq_sales_import_jobs_active_batch" in job_indexes
        finally:
            engine.dispose()

        with sales_pg_env.admin_engine.connect() as conn:
            sentinel_val = conn.execute(
                text(f'SELECT label FROM "{sentinel_schema}".sentinel_keep')
            ).scalar_one()
            assert sentinel_val == "untouched_sentinel"
    finally:
        if sentinel_schema is not None:
            with sales_pg_env.admin_engine.connect() as cleanup_conn:
                drop_owned_test_schema(
                    cleanup_conn,
                    target=sales_pg_env.target,
                    registry=sales_pg_env.registry,
                    run_id=sales_pg_env.run_id,
                    schema_name=sentinel_schema,
                )


def test_sales_full_import_dedup_conflict_concurrency_and_reconciliation(
    sales_pg_env: SalesPgTestContext,
    forecast_repo: ForecastRepository,
) -> None:
    _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="sales_admin1",
        display_name="Quản trị bán hàng 1",
        password="Admin1Pass#2026!",
        is_admin=True,
    )
    _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="sales_admin2",
        display_name="Quản trị bán hàng 2",
        password="Admin2Pass#2026!",
        is_admin=True,
    )
    _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="sales_viewer",
        display_name="Chuyên viên xem",
        password="ViewerPass#2026!",
        is_admin=False,
    )

    isolated_forecast_repo = ForecastRepository(
        models_dir=forecast_repo.models_dir,
        settings=sales_pg_env.settings,
    )
    app.dependency_overrides[get_forecast_repository] = lambda: isolated_forecast_repo

    batch_a_csv = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "ORD-1001,2026-11-10,SKU-CF1,Cà phê sữa đá,Đồ uống,2,35000,POS,VND\n"
        "ORD-1001,2026-11-10,SKU-BM1,Bánh mì que,Bánh ngọt,1,20000,POS,VND\n"
        "ORD-1002,2026-11-11,SKU-TR1,Trà đào cam sả,Đồ uống,3,40000,Online,VND\n"
    )
    # Totals for Batch A:
    # ORD-1001: 2*35000 + 20000 = 90000 (qty 3, 2 items)
    # ORD-1002: 3*40000 = 120000 (qty 3, 1 item)
    # Grand Batch A: 2 orders, 6 qty, 210000 VND, 3 items

    invalid_csv = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "ORD-9001,2026-11-10,SKU-CF1,Cà phê sữa đá,Đồ uống,1,35000,POS,VND\n"
        "ORD-9002,2026-11-10,SKU-ERR,Sản phẩm lỗi,Đồ uống,1,15000.5,POS,VND\n"
    )

    worker = SalesImportWorker(lambda: sales_pg_env.settings, worker_id="test_worker_pg")

    with TestClient(app) as client:
        hdr_admin1 = _login_bearer(client, username="sales_admin1", password="Admin1Pass#2026!")
        hdr_admin2 = _login_bearer(client, username="sales_admin2", password="Admin2Pass#2026!")
        hdr_viewer = _login_bearer(client, username="sales_viewer", password="ViewerPass#2026!")

        # 1. Invalid preview rejects all-or-nothing, paginates errors, writes 0 DB orders
        res_bad_prev = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr_admin1,
            json={"filename": "invalid_mix.csv", "csv_text": invalid_csv},
        )
        assert res_bad_prev.status_code == 200
        bad_prev = res_bad_prev.json()
        assert bad_prev["import_status"] == "PREVIEW_INVALID"
        assert bad_prev["can_commit"] is False
        assert bad_prev["error_rows"] == 1
        assert bad_prev["new_orders_count"] == 1

        res_bad_commit = client.post(
            f"/api/v1/sales/imports/{bad_prev['import_id']}/commit",
            headers=hdr_admin1,
            json={},
        )
        assert res_bad_commit.status_code == 409

        res_err_page = client.get(
            f"/api/v1/sales/imports/{bad_prev['import_id']}/errors?page=1&page_size=10",
            headers=hdr_viewer,
        )
        assert res_err_page.status_code == 200
        err_items = res_err_page.json()["items"]
        assert len(err_items) == 1
        assert err_items[0]["row_number"] == 3
        assert err_items[0]["error_code"] == "UNSUPPORTED_CURRENCY_PRECISION"
        assert str(sales_pg_env.lake_root) not in res_err_page.text

        # Non-admin blocked from writing
        res_viewer_prev = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr_viewer,
            json={"filename": "batch_a.csv", "csv_text": batch_a_csv},
        )
        assert res_viewer_prev.status_code == 403
        assert res_viewer_prev.json()["error_code"] == "ADMIN_REQUIRED"

        # 2. Valid Batch A preview -> STILL 0 orders in PostgreSQL!
        res_prev_a = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr_admin1,
            json={"filename": r"C:\secret\batch_a.csv", "csv_text": batch_a_csv},
        )
        assert res_prev_a.status_code == 200
        prev_a = res_prev_a.json()
        assert prev_a["filename"] == "batch_a.csv"
        assert prev_a["data_classification"] == "DEMO_SYNTHETIC_DATA"
        assert prev_a["import_status"] == "PREVIEW_VALID"
        assert prev_a["can_commit"] is True
        assert prev_a["total_orders_in_file"] == 2
        assert prev_a["new_orders_count"] == 2

        orders_before_commit = client.get("/api/v1/sales/orders", headers=hdr_viewer)
        assert orders_before_commit.status_code == 200
        assert orders_before_commit.json()["total"] == 0

        # Actor mismatch: admin2 cannot commit admin1's preview
        res_wrong_actor = client.post(
            f"/api/v1/sales/imports/{prev_a['import_id']}/commit",
            headers=hdr_admin2,
            json={},
        )
        assert res_wrong_actor.status_code == 403
        assert res_wrong_actor.json()["error_code"] == "IMPORT_ACTOR_MISMATCH"

        # Concurrent double-click commit -> idempotent replay, single job
        def _do_commit() -> tuple[int, bool, str]:
            r = client.post(
                f"/api/v1/sales/imports/{prev_a['import_id']}/commit",
                headers=hdr_admin1,
                json={},
            )
            body = r.json()
            return r.status_code, body["idempotent_replay"], body["job_id"]

        with ThreadPoolExecutor(max_workers=3) as pool_exec:
            commit_results = list(pool_exec.map(lambda _: _do_commit(), range(3)))

        assert all(code == 202 for code, _, _ in commit_results)
        assert len({job_id for _, _, job_id in commit_results}) == 1
        assert [replay for _, replay, _ in commit_results].count(False) == 1

        # 3. Worker processes Batch A -> Gold v1 published
        assert worker.run_once(sales_pg_env.settings) is True
        assert worker.run_once(sales_pg_env.settings) is False

        det_a = client.get(f"/api/v1/sales/imports/{prev_a['import_id']}", headers=hdr_viewer).json()
        assert det_a["batch"]["import_status"] == "COMMITTED"
        assert det_a["batch"]["publish_status"] == "PUBLISHED"
        assert det_a["batch"]["inserted_orders_count"] == 2
        assert det_a["batch"]["gold_run_id"]
        assert det_a["latest_job"]["checkpoint"] == "GOLD_PUBLISHED"

        # 4. Reconcile Orders, Detail, Dashboard, Analytics, Lakehouse, Recommendations, Forecast
        orders_a = client.get("/api/v1/sales/orders?sort=order_date_asc", headers=hdr_viewer).json()
        assert orders_a["total"] == 2
        assert orders_a["summary"] == {
            "total_orders": 2,
            "total_quantity": 6,
            "total_revenue": "210000",
            "currency": "VND",
        }
        assert sorted(orders_a["available_channels"]) == ["Online", "POS"]

        ord_1001_id = orders_a["items"][0]["order_id"]
        ord_detail = client.get(f"/api/v1/sales/orders/{ord_1001_id}", headers=hdr_viewer).json()
        assert ord_detail["external_order_id"] == "ORD-1001"
        assert ord_detail["total_revenue"] == "90000"
        assert len(ord_detail["items"]) == 2
        assert client.get("/api/v1/sales/orders/ord_0000000000000000", headers=hdr_viewer).status_code == 404

        dash_a = client.get("/api/v1/dashboard/summary", headers=hdr_viewer).json()
        assert dash_a["source_layer"] == "gold_parquet"
        assert dash_a["total_revenue"] == 210_000
        assert dash_a["total_orders"] == 2
        assert dash_a["total_units_sold"] == 6

        analytics_a = client.get("/api/v1/analytics/overview", headers=hdr_viewer).json()
        assert analytics_a["total_revenue"] == 210_000
        assert analytics_a["total_orders"] == 2

        lake_a = client.get("/api/v1/lakehouse/status", headers=hdr_viewer).json()
        assert lake_a["operational_db_status"] == "READY"
        assert lake_a["gold_ready"] is True
        assert lake_a["published_manifest"]["gold_run_id"] == det_a["batch"]["gold_run_id"]

        rec_a = client.get("/api/v1/recommendations/overview", headers=hdr_viewer).json()
        assert rec_a["data_mode"] == "DEMO_SYNTHETIC_DATA"

        fc_status = client.get("/api/v1/forecast/status", headers=hdr_viewer).json()
        assert fc_status["status"] == "SOURCE_MISMATCH"
        assert client.get("/api/v1/forecast/latest", headers=hdr_viewer).status_code == 503

        # Search / filter / sort / pagination checks
        search_sku = client.get("/api/v1/sales/orders?q=Trà đào", headers=hdr_viewer).json()
        assert search_sku["total"] == 1
        assert search_sku["items"][0]["external_order_id"] == "ORD-1002"
        # SQL wildcard escaping: literal % matches 0 orders
        assert client.get("/api/v1/sales/orders?q=%25", headers=hdr_viewer).json()["total"] == 0
        # Channel filter
        pos_only = client.get("/api/v1/sales/orders?channel=POS", headers=hdr_viewer).json()
        assert pos_only["total"] == 1
        assert pos_only["summary"]["total_revenue"] == "90000"

        # 5. Exact duplicate re-upload skips all orders and leaves Dashboard unchanged
        res_dup_prev = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr_admin1,
            json={"filename": "batch_a_copy.csv", "csv_text": batch_a_csv},
        ).json()
        assert res_dup_prev["import_status"] == "PREVIEW_VALID"
        assert res_dup_prev["new_orders_count"] == 0
        assert res_dup_prev["duplicate_orders_count"] == 2
        assert client.post(
            f"/api/v1/sales/imports/{res_dup_prev['import_id']}/commit",
            headers=hdr_admin1,
            json={},
        ).status_code == 202
        assert worker.run_once(sales_pg_env.settings) is True
        dup_det = client.get(f"/api/v1/sales/imports/{res_dup_prev['import_id']}", headers=hdr_viewer).json()
        assert dup_det["batch"]["inserted_orders_count"] == 0
        assert dup_det["batch"]["skipped_duplicate_orders_count"] == 2
        assert client.get("/api/v1/dashboard/summary", headers=hdr_viewer).json()["total_revenue"] == 210_000

        # 6. Conflict CSVs: (a) modified price & (b) partial lines of ORD-1001
        conflict_price_csv = (
            "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
            "ORD-1002,2026-11-11,SKU-TR1,Trà đào cam sả,Đồ uống,3,45000,Online,VND\n"
        )
        c1 = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr_admin1,
            json={"filename": "conflict_price.csv", "csv_text": conflict_price_csv},
        ).json()
        assert c1["import_status"] == "PREVIEW_INVALID"
        assert c1["conflict_orders_count"] == 1
        c1_commit = client.post(
            f"/api/v1/sales/imports/{c1['import_id']}/commit",
            headers=hdr_admin1,
            json={},
        )
        assert c1_commit.status_code == 409
        assert c1_commit.json()["error_code"] == "ORDER_CONFLICT"

        conflict_partial_csv = (
            "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
            "ORD-1001,2026-11-10,SKU-CF1,Cà phê sữa đá,Đồ uống,2,35000,POS,VND\n"
        )
        c2 = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr_admin1,
            json={"filename": "conflict_partial.csv", "csv_text": conflict_partial_csv},
        ).json()
        assert c2["import_status"] == "PREVIEW_INVALID"
        assert c2["conflict_orders_count"] == 1

        # 7. Stale preview race check: preview C (ORD-1003 price 50k), then commit D (ORD-1003 price 60k), then commit C -> 409
        csv_c = (
            "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
            "ORD-1003,2026-11-12,SKU-M1,Matcha Latte,Đồ uống,1,50000,POS,VND\n"
        )
        csv_d = (
            "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
            "ORD-1003,2026-11-12,SKU-M1,Matcha Latte,Đồ uống,1,60000,POS,VND\n"
        )
        prev_c = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr_admin1,
            json={"filename": "race_c.csv", "csv_text": csv_c},
        ).json()
        assert prev_c["import_status"] == "PREVIEW_VALID"

        prev_d = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr_admin1,
            json={"filename": "race_d.csv", "csv_text": csv_d},
        ).json()
        assert client.post(
            f"/api/v1/sales/imports/{prev_d['import_id']}/commit",
            headers=hdr_admin1,
            json={},
        ).status_code == 202
        assert worker.run_once(sales_pg_env.settings) is True

        stale_commit = client.post(
            f"/api/v1/sales/imports/{prev_c['import_id']}/commit",
            headers=hdr_admin1,
            json={},
        )
        assert stale_commit.status_code == 409
        assert stale_commit.json()["error_code"] == "ORDER_CONFLICT"

        # 8. Batch B cumulative check (Batch A 210k + Batch D 60k + Batch B 140k = 410k, 4 orders, 9 units)
        batch_b_csv = (
            "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
            "ORD-1004,2026-11-13,SKU-CF1,Cà phê sữa đá,Đồ uống,2,70000,POS,VND\n"
        )
        prev_b = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr_admin1,
            json={"filename": "batch_b.csv", "csv_text": batch_b_csv},
        ).json()
        assert client.post(
            f"/api/v1/sales/imports/{prev_b['import_id']}/commit",
            headers=hdr_admin1,
            json={},
        ).status_code == 202
        assert worker.run_once(sales_pg_env.settings) is True

        dash_cum = client.get("/api/v1/dashboard/summary", headers=hdr_viewer).json()
        assert dash_cum["total_revenue"] == 410_000
        assert dash_cum["total_orders"] == 4
        assert dash_cum["total_units_sold"] == 9
        orders_cum = client.get("/api/v1/sales/orders", headers=hdr_viewer).json()
        assert orders_cum["total"] == 4
        assert orders_cum["summary"]["total_revenue"] == "410000"

    # Double-check PostgreSQL order count directly in schema
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            assert len(session.scalars(select(SalesOrder)).all()) == 4
            assert len(session.scalars(select(SalesImportBatch)).all()) >= 6
    finally:
        engine.dispose()
