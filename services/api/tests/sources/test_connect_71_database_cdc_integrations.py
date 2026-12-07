from __future__ import annotations

from dataclasses import replace as dataclass_replace
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
from typing import Any

from alembic import command
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.errors import SourceUpstreamError
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.sales.models import SalesOrder
from app.modules.sources import governance_service, service as source_service
from app.modules.sources.models import (
    SourceCdcEvent,
    SourceDeadLetterEvent,
    SourceReconciliationRun,
    SourceSchemaSnapshot,
    SourceWatermark,
)
from app.modules.sources.schemas import (
    TriggerBackfillRequest,
    TriggerReconciliationRequest,
    TriggerSourceSyncRequest,
)
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration


def _create_role_user(
    scoped_dsn: str,
    *,
    username: str,
    role: str,
    password: str,
) -> int:
    engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as s:
            u = AuthUser(
                username=username,
                display_name=username.title(),
                password_hash=hash_password(password),
                is_active=True,
                is_admin=(role == "admin"),
                role=role,
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            s.add(u)
            s.commit()
            return int(u.id)
    finally:
        engine.dispose()


def _login_hdrs(client: TestClient, username: str, password: str) -> dict[str, str]:
    r = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _public_dns(_host: str, _port: int) -> list[str]:
    return ["93.184.216.34"]


def _admin_principal(user_id: int, username: str = "c71_admin") -> AuthUserPublic:
    return AuthUserPublic(
        id=user_id,
        username=username,
        display_name="Admin",
        is_admin=True,
        role="admin",
        location_access_mode="ALL_LOCATIONS",
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS["admin"]),
    )


def _sign_body(secret: str, raw_body: bytes, now: datetime | None = None) -> tuple[str, str]:
    ts = str(int((now or datetime.now(timezone.utc)).timestamp()))
    sig = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        f"{ts}.".encode("utf-8") + raw_body,
        hashlib.sha256,
    ).hexdigest()
    return ts, sig


def test_migration_0042_roundtrip_connect_71_tables(sales_pg_env: SalesPgTestContext) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    new_tables = {
        "source_watermarks",
        "source_schema_snapshots",
        "source_cdc_events",
        "source_dead_letter_events",
        "source_reconciliation_runs",
    }
    try:
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            before_tables = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert new_tables <= before_tables

            command.downgrade(cfg, "20261127_0041")
            down_tables = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert new_tables.isdisjoint(down_tables)

            command.upgrade(cfg, "20261127_0042")
            up_tables = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert new_tables <= up_tables
            assert len(up_tables) == len(down_tables) + len(new_tables)

            command.upgrade(cfg, "head")
    finally:
        engine.dispose()


def test_postgres_live_incremental_discovery_drift_backfill_and_reconciliation(
    sales_pg_env: SalesPgTestContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise real psycopg read-only connection against a real PostgreSQL source table."""
    monkeypatch.setattr("app.modules.sources.security.default_dns_resolver", _public_dns)
    # Allow loopback in isolated dev/test environment so POSTGRES_READ connects directly to test PostgreSQL
    loopback_settings = dataclass_replace(
        sales_pg_env.settings,
        source_allow_loopback_http=True,
        api_env="development",
    )
    from app.core.config import get_settings

    app.dependency_overrides[get_settings] = lambda: loopback_settings

    admin_id = _create_role_user(
        sales_pg_env.scoped_dsn,
        username="pg_src_admin",
        role="admin",
        password="AdminPassword#2026",
    )

    # Create a real read-only source table in the isolated test schema
    parsed_url = make_url(sales_pg_env.scoped_dsn)
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with engine.begin() as conn:
            conn.execute(
                text(
                    f'CREATE TABLE "{sales_pg_env.schema_name}".ext_pos_orders ('
                    "order_id VARCHAR(64) NOT NULL, "
                    "order_date DATE NOT NULL, "
                    "product_id VARCHAR(64) NOT NULL, "
                    "product_name VARCHAR(120) NOT NULL, "
                    "category VARCHAR(80) NOT NULL, "
                    "quantity INTEGER NOT NULL, "
                    "unit_price INTEGER NOT NULL, "
                    "channel VARCHAR(64) NOT NULL, "
                    "currency VARCHAR(8) NOT NULL, "
                    "updated_at TIMESTAMPTZ NOT NULL)"
                )
            )
            conn.execute(
                text(
                    f'INSERT INTO "{sales_pg_env.schema_name}".ext_pos_orders VALUES '
                    "('PG-ORD-001', '2026-11-20', 'P-PG-1', 'Gạo ST25 5kg', 'Thực phẩm', 2, 185000, 'Tại quầy', 'VND', '2026-11-20T09:00:00+00:00'), "
                    "('PG-ORD-002', '2026-11-21', 'P-PG-2', 'Sữa tươi 1L', 'Đồ uống', 3, 38000, 'Tại quầy', 'VND', '2026-11-21T10:00:00+00:00')"
                )
            )

        with TestClient(app) as client:
            hdrs = _login_hdrs(client, "pg_src_admin", "AdminPassword#2026")
            created = client.post(
                "/api/v1/sources",
                headers=hdrs,
                json={
                    "name": "CSDL POS Chi nhánh Trung tâm",
                    "connector_type": "POSTGRES_READ",
                    "schema_drift_policy": "BLOCK_ON_BREAKING",
                    "sla_target_seconds": 3600,
                    "database_config": {
                        "host": parsed_url.host or "127.0.0.1",
                        "port": int(parsed_url.port or 5432),
                        "database_name": parsed_url.database or "postgres",
                        "username": parsed_url.username or "postgres",
                        "allowed_schema": sales_pg_env.schema_name,
                        "source_table": "ext_pos_orders",
                        "watermark_column": "updated_at",
                        "tiebreaker_column": "order_id",
                        "order_date_column": "order_date",
                        "tls_mode": "PREFER_DEV_LOOPBACK",
                        "batch_size": 100,
                    },
                    "secret_value": parsed_url.password or "",
                },
            )
            assert created.status_code == 201, created.text
            src_id = created.json()["source_id"]
            assert created.json()["sync_mode"] == "BATCH_INCREMENTAL"
            assert (parsed_url.password or "UNUSED_SENTINEL") not in json.dumps(created.json())

            # 1. Scoped Discovery (reads only ext_pos_orders columns, never scans other tables)
            disc = client.post(f"/api/v1/sources/{src_id}/discover", headers=hdrs)
            assert disc.status_code == 200, disc.text
            disc_body = disc.json()
            assert disc_body["records_sampled"] == 2
            assert disc_body["snapshot"]["drift_status"] == "INITIAL"
            assert disc_body["drift_blocked"] is False

            # 2. Incremental Sync Batch 1 with idempotency_key
            sync1 = client.post(
                f"/api/v1/sources/{src_id}/sync",
                headers=hdrs,
                json={"idempotency_key": "pg_sync_batch_1"},
            )
            assert sync1.status_code == 200, sync1.text
            s1 = sync1.json()
            assert s1["records_fetched"] == 2
            assert s1["records_committed"] == 2
            assert s1["duration_ms"] >= 1
            wm_after_1 = s1["cursor_after"]
            assert wm_after_1 is not None

            # Re-sending same idempotency_key returns original run without duplicating
            sync1_dup = client.post(
                f"/api/v1/sources/{src_id}/sync",
                headers=hdrs,
                json={"idempotency_key": "pg_sync_batch_1"},
            )
            assert sync1_dup.status_code == 200
            assert sync1_dup.json()["run_id"] == s1["run_id"]

            # 3. Insert newer record + an older historical record to test incremental + backfill
            with engine.begin() as conn:
                conn.execute(
                    text(
                        f'INSERT INTO "{sales_pg_env.schema_name}".ext_pos_orders VALUES '
                        "('PG-ORD-003', '2026-11-22', 'P-PG-3', 'Dầu ăn 2L', 'Thực phẩm', 1, 96000, 'Tại quầy', 'VND', '2026-11-22T11:30:00+00:00'), "
                        "('PG-ORD-000', '2026-11-18', 'P-PG-0', 'Muối tinh 500g', 'Thực phẩm', 2, 12000, 'Tại quầy', 'VND', '2026-11-18T08:00:00+00:00')"
                    )
                )

            # Incremental sync only fetches PG-ORD-003 (watermark strictly > 2026-11-21)
            sync2 = client.post(f"/api/v1/sources/{src_id}/sync", headers=hdrs, json={})
            assert sync2.status_code == 200, sync2.text
            s2 = sync2.json()
            assert s2["records_fetched"] == 1
            assert s2["records_committed"] == 1
            wm_after_2 = s2["cursor_after"]
            assert wm_after_2 != wm_after_1

            # 4. Backfill for older window [2026-11-18..2026-11-19] pulls PG-ORD-000 WITHOUT regressing watermark!
            bf = client.post(
                f"/api/v1/sources/{src_id}/backfill",
                headers=hdrs,
                json={
                    "window_start": "2026-11-18",
                    "window_end": "2026-11-19",
                    "preserve_watermark": True,
                },
            )
            assert bf.status_code == 200, bf.text
            assert bf.json()["is_backfill"] is True
            assert bf.json()["records_committed"] == 1
            assert bf.json()["cursor_after"] == wm_after_2

            # 5. Live Reconciliation checks exact counts & revenue against ext_pos_orders
            recon = client.post(
                f"/api/v1/sources/{src_id}/reconcile",
                headers=hdrs,
                json={"window_start": "2026-11-18", "window_end": "2026-11-23"},
            )
            assert recon.status_code == 200, recon.text
            rb = recon.json()
            assert rb["reconciliation_status"] == "MATCHED"
            assert rb["source_record_count"] == 4
            assert rb["platform_record_count"] == 4
            assert rb["missing_in_platform_count"] == 0
            assert rb["revenue_delta"] == 0.0

            # 6. Schema Drift: ALTER TABLE drops a required column -> BLOCK_ON_BREAKING locks sync until acknowledged
            with engine.begin() as conn:
                conn.execute(
                    text(f'ALTER TABLE "{sales_pg_env.schema_name}".ext_pos_orders DROP COLUMN category')
                )

            disc_drift = client.post(f"/api/v1/sources/{src_id}/discover", headers=hdrs)
            assert disc_drift.status_code == 200, disc_drift.text
            assert disc_drift.json()["snapshot"]["drift_status"] == "BREAKING"
            assert "category" in disc_drift.json()["snapshot"]["drift_summary"]["removed_columns"]
            assert disc_drift.json()["drift_blocked"] is True
            snap_id = disc_drift.json()["snapshot"]["snapshot_id"]

            blocked_sync = client.post(f"/api/v1/sources/{src_id}/sync", headers=hdrs, json={})
            assert blocked_sync.status_code == 409
            assert blocked_sync.json()["error_code"] == "SOURCE_SCHEMA_DRIFT_BLOCKED"

            # Acknowledge drift -> unlocks source
            ack = client.post(
                f"/api/v1/sources/{src_id}/schema-snapshots/{snap_id}/acknowledge",
                headers=hdrs,
                json={"note": "Đã kiểm tra bổ sung ánh xạ danh mục mặc định."},
            )
            assert ack.status_code == 200, ack.text
            assert ack.json()["acknowledged_by_username"] == "pg_src_admin"

            gov = client.get(f"/api/v1/sources/{src_id}/governance", headers=hdrs)
            assert gov.status_code == 200, gov.text
            assert gov.json()["source"]["schema_drift_blocked"] is False
            assert len(gov.json()["schema_snapshots"]) >= 2
            assert len(gov.json()["reconciliations"]) >= 1
    finally:
        engine.dispose()


def test_mysql_sqlserver_honest_missing_driver_and_injected_dbapi_execution(
    sales_pg_env: SalesPgTestContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify MySQL & SQL Server return honest 503 when optional drivers are missing and execute read-only SQL cleanly via DB-API factory."""
    monkeypatch.setattr("app.modules.sources.security.default_dns_resolver", _public_dns)
    admin_id = _create_role_user(
        sales_pg_env.scoped_dsn,
        username="db_multi_admin",
        role="admin",
        password="AdminPassword#2026",
    )

    with TestClient(app) as client:
        hdrs = _login_hdrs(client, "db_multi_admin", "AdminPassword#2026")
        mysql_res = client.post(
            "/api/v1/sources",
            headers=hdrs,
            json={
                "name": "MySQL Kho bán hàng",
                "connector_type": "MYSQL_READ",
                "database_config": {
                    "host": "mysql.partner.example",
                    "port": 3306,
                    "database_name": "retail_pos",
                    "username": "ro_reader",
                    "allowed_schema": "retail_pos",
                    "source_table": "sales_lines",
                    "watermark_column": "updated_at",
                    "tiebreaker_column": "order_id",
                    "tls_mode": "REQUIRE",
                },
                "secret_value": "mysql_ro_secret_1234",
            },
        )
        assert mysql_res.status_code == 201, mysql_res.text
        mysql_id = mysql_res.json()["source_id"]

        mssql_res = client.post(
            "/api/v1/sources",
            headers=hdrs,
            json={
                "name": "SQL Server ERP Kế toán",
                "connector_type": "SQLSERVER_READ",
                "database_config": {
                    "host": "mssql.partner.example",
                    "port": 1433,
                    "database_name": "erp_sales",
                    "username": "ro_erp",
                    "allowed_schema": "dbo",
                    "source_table": "v_sales_export",
                    "watermark_column": "modified_at",
                    "tiebreaker_column": "order_id",
                    "tls_mode": "REQUIRE",
                },
                "secret_value": "mssql_ro_secret_5678",
            },
        )
        assert mssql_res.status_code == 201, mssql_res.text
        mssql_id = mssql_res.json()["source_id"]

        # Without optional pymysql/pyodbc installed, live test-connection MUST honestly report CONNECTOR_DRIVER_NOT_INSTALLED
        probe_mysql = client.post(f"/api/v1/sources/{mysql_id}/test-connection", headers=hdrs)
        assert probe_mysql.status_code == 503
        assert probe_mysql.json()["error_code"] == "CONNECTOR_DRIVER_NOT_INSTALLED"

        probe_mssql = client.post(f"/api/v1/sources/{mssql_id}/test-connection", headers=hdrs)
        assert probe_mssql.status_code == 503
        assert probe_mssql.json()["error_code"] == "CONNECTOR_DRIVER_NOT_INSTALLED"

    # Inject deterministic DB-API cursor to verify exact read-only SQL, parameter binding & commit flow
    executed_sqls: list[tuple[str, str]] = []

    class _FakeCursor:
        def __init__(self, dialect: str) -> None:
            self._dialect = dialect
            self._last_sql = ""

        def __enter__(self) -> "_FakeCursor":
            return self

        def __exit__(self, *_args: object) -> None:
            return None

        def execute(self, sql_text: str, params: Any = None) -> None:
            executed_sqls.append((self._dialect, sql_text))
            self._last_sql = sql_text

        def fetchall(self) -> list[tuple[Any, ...]]:
            if "INFORMATION_SCHEMA.COLUMNS" in self._last_sql.upper():
                wm_col = "updated_at" if self._dialect == "MYSQL_READ" else "modified_at"
                return [
                    ("order_id", "varchar", "NO"),
                    ("order_date", "date", "NO"),
                    ("product_id", "varchar", "NO"),
                    ("product_name", "varchar", "NO"),
                    ("quantity", "int", "NO"),
                    ("unit_price", "int", "NO"),
                    (wm_col, "datetime", "NO"),
                ]
            if self._dialect == "MYSQL_READ":
                return [
                    ("MY-ORD-1", "2026-11-23", "SKU-M1", "Nước mắm 500ml", 2, 42000, "2026-11-23T12:00:00+00:00")
                ]
            return [
                ("MS-ORD-1", "2026-11-23", "SKU-S1", "Nước tương 300ml", 3, 25000, "2026-11-23T13:00:00+00:00")
            ]

        def fetchone(self) -> tuple[Any, ...]:
            return (1,)

    class _FakeConn:
        def __init__(self, dialect: str) -> None:
            self._dialect = dialect

        def cursor(self) -> _FakeCursor:
            return _FakeCursor(self._dialect)

        def rollback(self) -> None:
            return None

        def close(self) -> None:
            return None

    admin_principal = _admin_principal(admin_id, "db_multi_admin")
    run_my = source_service.trigger_rest_source_sync(
        settings=sales_pg_env.settings,
        current_user=admin_principal,
        source_public_id=mysql_id,
        payload=TriggerSourceSyncRequest(),
        dns_resolver=_public_dns,
        db_connection_factory=lambda dialect, _cfg, _kw: _FakeConn(dialect),
    )
    assert run_my.status == "SUCCEEDED"
    assert run_my.records_committed == 1

    run_ms = source_service.trigger_rest_source_sync(
        settings=sales_pg_env.settings,
        current_user=admin_principal,
        source_public_id=mssql_id,
        payload=TriggerSourceSyncRequest(),
        dns_resolver=_public_dns,
        db_connection_factory=lambda dialect, _cfg, _kw: _FakeConn(dialect),
    )
    assert run_ms.status == "SUCCEEDED"
    assert run_ms.records_committed == 1

    mysql_sqls = [q for d, q in executed_sqls if d == "MYSQL_READ"]
    mssql_sqls = [q for d, q in executed_sqls if d == "SQLSERVER_READ"]
    assert any("SET SESSION TRANSACTION READ ONLY" in q for q in mysql_sqls)
    assert any("MAX_EXECUTION_TIME" in q and "`retail_pos`.`sales_lines`" in q for q in mysql_sqls)
    assert any("SELECT TOP (?)" in q and "[dbo].[v_sales_export]" in q for q in mssql_sqls)


def test_pos_erp_nested_flattening_scheduled_batch_vs_cdc_event_intake_dlq_and_overview(
    sales_pg_env: SalesPgTestContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify POS/ERP nested lines + cancelled exclusion + scheduled batch mode vs CDC signed intake, out-of-order/late/DLQ replay, DELETE quarantine & overview latency."""
    monkeypatch.setattr("app.modules.sources.security.default_dns_resolver", _public_dns)
    admin_id = _create_role_user(
        sales_pg_env.scoped_dsn,
        username="pos_cdc_admin",
        role="admin",
        password="AdminPassword#2026",
    )
    _create_role_user(
        sales_pg_env.scoped_dsn,
        username="pos_cdc_viewer",
        role="viewer",
        password="ViewerPassword#2026",
    )

    with TestClient(app) as client:
        admin_hdrs = _login_hdrs(client, "pos_cdc_admin", "AdminPassword#2026")
        viewer_hdrs = _login_hdrs(client, "pos_cdc_viewer", "ViewerPassword#2026")

        assert client.get("/api/v1/sources/overview-summary", headers=viewer_hdrs).status_code == 403

        # 1. Create POS_HTTP_READ (KIOTVIET_V1) & ERP_HTTP_READ (MISA_AMIS_V1)
        pos_res = client.post(
            "/api/v1/sources",
            headers=admin_hdrs,
            json={
                "name": "POS KiotViet Quầy 1",
                "connector_type": "POS_HTTP_READ",
                "pos_erp_config": {
                    "provider_profile": "KIOTVIET_V1",
                    "base_url": "https://pos-partner.example.com",
                    "endpoint_path": "/invoices",
                    "items_json_path": "data",
                    "lines_json_path": "invoiceDetails",
                    "next_cursor_json_path": "next_cursor",
                    "default_channel": "POS KiotViet",
                    "field_mapping": {
                        "code": "order_id",
                        "purchaseDate": "order_date",
                        "productCode": "product_id",
                        "productName": "product_name",
                        "qty": "quantity",
                        "price": "unit_price",
                    },
                },
                "secret_value": "pos_kv_live_token_1111",
            },
        )
        assert pos_res.status_code == 201, pos_res.text
        pos_id = pos_res.json()["source_id"]

        # Schedule SOURCE_SYNC for POS_HTTP_READ (proves JOBS-58 accepts new pull providers!)
        sched = client.post(
            "/api/v1/jobs/schedules",
            headers=admin_hdrs,
            json={
                "name": "Đồng bộ POS mỗi 15 phút",
                "job_type": "SOURCE_SYNC",
                "target_ref": pos_id,
                "interval_minutes": 15,
            },
        )
        assert sched.status_code == 201, sched.text

        # Overview MUST say SCHEDULED_BATCH and NOT streaming/real-time!
        ov_batch = client.get("/api/v1/sources/overview-summary", headers=admin_hdrs)
        assert ov_batch.status_code == 200, ov_batch.text
        assert ov_batch.json()["ingestion_mode"] == "SCHEDULED_BATCH"
        assert ov_batch.json()["has_live_event_source"] is False

        # Execute POS sync via PlatformJobWorker with mock POS payload containing 1 completed + 1 cancelled invoice
        def _pos_transport(request: httpx.Request) -> httpx.Response:
            if request.url.params.get("cursor") == "kv_cur_2":
                return httpx.Response(
                    200,
                    headers={"content-type": "application/json"},
                    json={"data": [], "next_cursor": "kv_cur_2"},
                )
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "data": [
                        {
                            "code": "KV-INV-100",
                            "purchaseDate": "2026-11-24",
                            "status": "COMPLETED",
                            "modifiedDate": "2026-11-24T10:00:00+00:00",
                            "invoiceDetails": [
                                {"productCode": "KV-P1", "productName": "Trà xanh 500ml", "qty": 2, "price": 15000},
                                {"productCode": "KV-P2", "productName": "Bánh quy 200g", "qty": 1, "price": 45000},
                            ],
                        },
                        {
                            "code": "KV-INV-CANCEL",
                            "purchaseDate": "2026-11-24",
                            "status": "CANCELLED",
                            "invoiceDetails": [
                                {"productCode": "KV-P1", "productName": "Trà xanh 500ml", "qty": 5, "price": 15000}
                            ],
                        },
                    ],
                    "next_cursor": "kv_cur_2",
                },
            )

        enq = client.post(
            "/api/v1/jobs",
            headers=admin_hdrs,
            json={"job_type": "SOURCE_SYNC", "target_ref": pos_id},
        )
        assert enq.status_code == 201, enq.text

        worker = PlatformJobWorker(lambda: sales_pg_env.settings)
        ran = worker.run_once(
            sales_pg_env.settings,
            dns_resolver=_public_dns,
            http_client_factory=lambda **kw: httpx.Client(
                transport=httpx.MockTransport(_pos_transport),
                **kw,
            ),
        )
        assert ran is True

        # Only KV-INV-100 was committed (2 line items), KV-INV-CANCEL excluded
        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as s:
                order_ids = list(s.scalars(select(SalesOrder.external_order_id)))
                assert "KV-INV-100" in order_ids
                assert "KV-INV-CANCEL" not in order_ids
        finally:
            engine.dispose()

        # 2. Create CDC_EVENT_INTAKE source + scoped API key (sources:cdc_ingest)
        cdc_secret = "cdc_hmac_secret_production_grade_9999"
        cdc_res = client.post(
            "/api/v1/sources",
            headers=admin_hdrs,
            json={
                "name": "Luồng biến động đơn hàng CDC",
                "connector_type": "CDC_EVENT_INTAKE",
                "schema_drift_policy": "BLOCK_ON_BREAKING",
                "sla_target_seconds": 3600,
                "cdc_config": {
                    "stream_name": "sales_orders",
                    "expected_schema_version": "v1",
                    "max_lateness_seconds": 3600,
                },
                "secret_value": cdc_secret,
            },
        )
        assert cdc_res.status_code == 201, cdc_res.text
        cdc_id = cdc_res.json()["source_id"]

        key_res = client.post(
            "/api/v1/sources/api-keys",
            headers=admin_hdrs,
            json={"name": "CDC Push Key", "scopes": ["sources:cdc_ingest"]},
        )
        assert key_res.status_code == 201, key_res.text
        cdc_api_key = key_res.json()["plaintext_key"]

        # Set namespace policy to REQUIRE_REOPEN so late historical event goes cleanly to DLQ for replay testing
        pol_res = client.put(
            "/api/v1/jobs/policy",
            headers=admin_hdrs,
            json={
                "late_arrival_lookback_days": 3,
                "late_arrival_action": "REQUIRE_REOPEN",
                "reason": "Khóa kỳ cũ để kiểm soát sự kiện CDC trễ.",
            },
        )
        assert pol_res.status_code == 200, pol_res.text

        now = datetime.now(timezone.utc)
        cdc_payload_1 = {
            "events": [
                {
                    "event_id": "evt_001",
                    "sequence_no": 100,
                    "operation": "INSERT",
                    "event_ts": (now - timedelta(seconds=12)).isoformat(),
                    "schema_version": "v1",
                    "after": {
                        "order_id": "CDC-ORD-100",
                        "order_date": "2026-11-24",
                        "product_id": "P-CDC-1",
                        "product_name": "Cà phê Phin 250g",
                        "category": "Đồ uống",
                        "quantity": 2,
                        "unit_price": 75000,
                        "channel": "CDC POS",
                        "currency": "VND",
                    },
                },
                {
                    "event_id": "evt_002_late",
                    "sequence_no": 95,
                    "operation": "INSERT",
                    "event_ts": (now - timedelta(hours=48)).isoformat(),
                    "schema_version": "v1",
                    "after": {
                        "order_id": "CDC-ORD-095",
                        "order_date": "2026-11-10",
                        "product_id": "P-CDC-2",
                        "product_name": "Đường trắng 1kg",
                        "category": "Thực phẩm",
                        "quantity": 1,
                        "unit_price": 28000,
                        "channel": "CDC POS",
                        "currency": "VND",
                        "api_token": "should_be_redacted_in_dlq",
                    },
                },
                {
                    "event_id": "evt_003_delete",
                    "sequence_no": 101,
                    "operation": "DELETE",
                    "event_ts": (now - timedelta(seconds=5)).isoformat(),
                    "schema_version": "v1",
                    "before": {"order_id": "CDC-ORD-100"},
                },
            ]
        }
        raw_cdc_1 = json.dumps(cdc_payload_1).encode("utf-8")
        ts1, sig1 = _sign_body(cdc_secret, raw_cdc_1, now=now)

        # Invalid signature rejected 401
        bad_sig_res = client.post(
            f"/api/v1/sources/{cdc_id}/cdc-events",
            content=raw_cdc_1,
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Timestamp": ts1,
                "X-Webhook-Signature": "sha256=" + "0" * 64,
                "X-Integration-Key": cdc_api_key,
            },
        )
        assert bad_sig_res.status_code == 401

        # Valid signed batch
        ok_cdc_1 = client.post(
            f"/api/v1/sources/{cdc_id}/cdc-events",
            content=raw_cdc_1,
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Timestamp": ts1,
                "X-Webhook-Signature": sig1,
                "X-Integration-Key": cdc_api_key,
            },
        )
        assert ok_cdc_1.status_code == 200, ok_cdc_1.text
        c1 = ok_cdc_1.json()
        assert c1["committed_count"] == 1
        assert c1["dead_lettered_count"] == 1
        assert c1["quarantined_count"] == 1
        assert c1["late_events_count"] >= 1
        assert c1["out_of_order_count"] >= 1
        assert c1["observed_latency_ms"] >= 1

        # Re-sending exact same batch -> all 3 events DUPLICATE_IGNORED (exactly-once!)
        ok_cdc_dup = client.post(
            f"/api/v1/sources/{cdc_id}/cdc-events",
            content=raw_cdc_1,
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Timestamp": ts1,
                "X-Webhook-Signature": sig1,
                "X-Integration-Key": cdc_api_key,
            },
        )
        assert ok_cdc_dup.status_code == 200, ok_cdc_dup.text
        assert ok_cdc_dup.json()["duplicate_ignored_count"] == 3
        assert ok_cdc_dup.json()["committed_count"] == 0

        # Check governance: DLQ payload scrubbed api_token; CDC-ORD-100 NOT deleted by DELETE tombstone!
        gov_cdc = client.get(f"/api/v1/sources/{cdc_id}/governance", headers=admin_hdrs)
        assert gov_cdc.status_code == 200, gov_cdc.text
        dlqs = gov_cdc.json()["dead_letters"]
        assert len(dlqs) == 2
        late_dlq = next(d for d in dlqs if d["failure_stage"] == "LATE_ARRIVAL")
        tomb_dlq = next(d for d in dlqs if d["failure_stage"] == "TOMBSTONE")
        assert late_dlq["sanitized_payload"].get("api_token") == "[REDACTED]"

        # Reopen historical window -> replay LATE_ARRIVAL DLQ succeeds!
        reopen = client.post(
            "/api/v1/jobs/policy/reopen",
            headers=admin_hdrs,
            json={
                "reopen_start_date": "2026-11-01",
                "reopen_end_date": "2026-11-24",
                "duration_hours": 24,
                "reason": "Mở khóa đối soát bổ sung đơn CDC đến trễ.",
            },
        )
        assert reopen.status_code == 200, reopen.text

        replay_res = client.post(
            f"/api/v1/sources/{cdc_id}/dead-letters/{late_dlq['dlq_id']}/replay",
            headers=admin_hdrs,
            json={"action": "REPLAY", "note": "Phát lại sau khi mở khóa kỳ cũ."},
        )
        assert replay_res.status_code == 200, replay_res.text
        assert replay_res.json()["status"] == "REPLAYED"
        assert replay_res.json()["records_committed"] == 1

        # Tombstone DLQ cannot be replayed directly -> 422; must be DISMISSED explicitly
        bad_tomb = client.post(
            f"/api/v1/sources/{cdc_id}/dead-letters/{tomb_dlq['dlq_id']}/replay",
            headers=admin_hdrs,
            json={"action": "REPLAY"},
        )
        assert bad_tomb.status_code == 422

        dismiss_tomb = client.post(
            f"/api/v1/sources/{cdc_id}/dead-letters/{tomb_dlq['dlq_id']}/replay",
            headers=admin_hdrs,
            json={"action": "DISMISS", "note": "Giữ nguyên đơn lịch sử CDC-ORD-100 theo chính sách kế toán."},
        )
        assert dismiss_tomb.status_code == 200, dismiss_tomb.text
        assert dismiss_tomb.json()["status"] == "DISMISSED"

        # Overview now honestly reflects EVENT_DRIVEN_ACTIVE with observed latency & 0 pending DLQ
        ov_live = client.get("/api/v1/sources/overview-summary", headers=admin_hdrs)
        assert ov_live.status_code == 200, ov_live.text
        ovb = ov_live.json()
        assert ovb["ingestion_mode"] == "EVENT_DRIVEN_ACTIVE"
        assert ovb["has_live_event_source"] is True
        assert ovb["observed_avg_sync_ms"] is not None
        assert ovb["cdc_events_committed_total"] >= 2
        assert ovb["pending_dead_letters_total"] == 0

        # Confirm CDC-ORD-100 and replayed CDC-ORD-095 are both intact in sales_orders
        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as s:
                oids = set(s.scalars(select(SalesOrder.external_order_id)))
                assert "CDC-ORD-100" in oids
                assert "CDC-ORD-095" in oids
        finally:
            engine.dispose()
