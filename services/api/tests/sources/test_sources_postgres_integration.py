from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import json

from alembic import command
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.orm import Session

from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.sales.models import SalesOrder
from app.modules.sales.worker import SalesImportWorker
from app.modules.sources.models import DataSource, SourceSyncRun
from app.modules.sources.schemas import TriggerSourceSyncRequest
from app.modules.sources import service as source_service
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
    location_access_mode: str = "ALL_LOCATIONS",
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
                location_access_mode=location_access_mode,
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


def test_migration_0010_downgrade_and_upgrade_roundtrip(sales_pg_env: SalesPgTestContext) -> None:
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
            inspector = inspect(conn)
            assert {
                "data_sources",
                "source_sync_runs",
                "integration_api_keys",
                "source_webhook_events",
            } <= set(inspector.get_table_names(schema=sales_pg_env.schema_name))

            command.downgrade(cfg, "20261124_0009")
            inspector_down = inspect(conn)
            assert "data_sources" not in inspector_down.get_table_names(schema=sales_pg_env.schema_name)

            command.upgrade(cfg, "head")
            inspector_up = inspect(conn)
            assert "data_sources" in inspector_up.get_table_names(schema=sales_pg_env.schema_name)
    finally:
        engine.dispose()


def test_rest_connector_cursor_commit_rollback_idempotency_and_secret_masking(
    sales_pg_env: SalesPgTestContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.modules.sources.security.default_dns_resolver", _public_dns)
    _create_role_user(
        sales_pg_env.scoped_dsn,
        username="src_admin",
        role="admin",
        password="AdminPassword#2026",
    )
    _create_role_user(
        sales_pg_env.scoped_dsn,
        username="src_viewer",
        role="viewer",
        password="ViewerPassword#2026",
    )
    _create_role_user(
        sales_pg_env.scoped_dsn,
        username="src_analyst",
        role="analyst",
        password="AnalystPassword#2026",
    )

    with TestClient(app) as client:
        admin_hdrs = _login_hdrs(client, "src_admin", "AdminPassword#2026")
        viewer_hdrs = _login_hdrs(client, "src_viewer", "ViewerPassword#2026")
        analyst_hdrs = _login_hdrs(client, "src_analyst", "AnalystPassword#2026")

        # 1. RBAC checks
        assert client.get("/api/v1/sources", headers=viewer_hdrs).status_code == 403
        assert client.get("/api/v1/sources", headers=analyst_hdrs).status_code == 200
        assert client.get("/api/v1/sources/connector-catalog", headers=analyst_hdrs).status_code == 200

        # Blocked private SSRF URL even by admin!
        bad_src = client.post(
            "/api/v1/sources",
            headers=admin_hdrs,
            json={
                "name": "SSRF Internal Attempt",
                "connector_type": "REST_API_READ",
                "rest_config": {
                    "base_url": "https://169.254.169.254",
                    "endpoint_path": "/latest/meta-data",
                },
            },
        )
        assert bad_src.status_code == 422
        assert bad_src.json()["error_code"] == "SOURCE_SECURITY_POLICY_BLOCKED"

        # 2. Create legitimate HTTPS REST source (secret stored encrypted, masked in response)
        secret_plaintext = "partner_live_bearer_secret_9876"
        created = client.post(
            "/api/v1/sources",
            headers=admin_hdrs,
            json={
                "name": "API Đối tác Bán lẻ",
                "description": "Kéo đơn hàng POS qua REST read",
                "connector_type": "REST_API_READ",
                "rest_config": {
                    "base_url": "https://partner-api.example.com",
                    "endpoint_path": "/v2/sales",
                    "items_json_path": "data.orders",
                    "next_cursor_json_path": "meta.next_cursor",
                    "auth_scheme": "Bearer",
                    "field_mapping": {
                        "ext_id": "order_id",
                        "sold_at": "order_date",
                        "item_code": "product_id",
                        "item_name": "product_name",
                        "qty": "quantity",
                        "price_vnd": "unit_price",
                    },
                },
                "secret_value": secret_plaintext,
            },
        )
        assert created.status_code == 201, created.text
        src_body = created.json()
        src_id = src_body["source_id"]
        assert src_body["secret_configured"] is True
        assert src_body["secret_mask"] == "••••••••9876"
        assert secret_plaintext not in json.dumps(src_body)

        # GET never leaks plaintext secret
        list_body = client.get("/api/v1/sources", headers=analyst_hdrs).json()
        assert secret_plaintext not in json.dumps(list_body)
        assert list_body["items"][0]["secret_mask"] == "••••••••9876"

        # Analyst cannot mutate
        assert (
            client.patch(
                f"/api/v1/sources/{src_id}",
                headers=analyst_hdrs,
                json={"name": "Nope"},
            ).status_code
            == 403
        )

    # 3. Execute test-connection + paginated REST sync with mock upstream HTTP client
    page_calls: list[tuple[str | None, str | None]] = []

    def _paginated_transport(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("Authorization") == f"Bearer {secret_plaintext}"
        cursor = request.url.params.get("cursor")
        page_calls.append((cursor, request.url.params.get("from")))
        if cursor is None:
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "data": {
                        "orders": [
                            {
                                "ext_id": "REST-ORD-01",
                                "sold_at": "2026-11-23",
                                "item_code": "SKU-R1",
                                "item_name": "Cà phê Hòa tan",
                                "qty": 2,
                                "price_vnd": 85000,
                            }
                        ]
                    },
                    "meta": {"next_cursor": "cur_page_2"},
                },
            )
        if cursor == "cur_page_2":
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "data": {
                        "orders": [
                            {
                                "ext_id": "REST-ORD-02",
                                "sold_at": "2026-11-24",
                                "item_code": "SKU-R2",
                                "item_name": "Trà Nhài",
                                "qty": 1,
                                "price_vnd": 120000,
                            }
                        ]
                    },
                    "meta": {"next_cursor": "cur_final_2"},
                },
            )
        return httpx.Response(
            200,
            headers={"content-type": "application/json"},
            json={
                "data": {"orders": []},
                "meta": {"next_cursor": "cur_final_2"},
            },
        )

    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS

        admin_user = AuthUserPublic(
            id=1,
            username="src_admin",
            display_name="Admin",
            is_admin=True,
            role="admin",
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
            permissions=list(ROLE_PERMISSIONS["admin"]),
        )
        with Session(engine) as s:
            probe = source_service.test_source_connection(
                s,
                settings=sales_pg_env.settings,
                current_user=admin_user,
                source_public_id=src_id,
                dns_resolver=_public_dns,
                http_client_factory=lambda **kw: httpx.Client(
                    transport=httpx.MockTransport(_paginated_transport),
                    **kw,
                ),
            )
            assert probe.ok is True
            assert probe.records_detected == 1
            assert "ext_id" in probe.detected_fields

        run1 = source_service.trigger_rest_source_sync(
            settings=sales_pg_env.settings,
            current_user=admin_user,
            source_public_id=src_id,
            payload=TriggerSourceSyncRequest(
                window_start="2026-11-23",
                window_end="2026-11-24",
                idempotency_key="sync_req_001",
            ),
            dns_resolver=_public_dns,
            http_client_factory=lambda **kw: httpx.Client(
                transport=httpx.MockTransport(_paginated_transport),
                **kw,
            ),
        )
        assert run1.status == "SUCCEEDED"
        assert run1.records_committed == 2
        assert run1.cursor_after == "cur_final_2"

        # Replay with same idempotency_key returns existing run without refetching upstream
        calls_before_replay = len(page_calls)
        run1_replay = source_service.trigger_rest_source_sync(
            settings=sales_pg_env.settings,
            current_user=admin_user,
            source_public_id=src_id,
            payload=TriggerSourceSyncRequest(
                window_start="2026-11-23",
                window_end="2026-11-24",
                idempotency_key="sync_req_001",
            ),
            dns_resolver=_public_dns,
        )
        assert run1_replay.run_id == run1.run_id
        assert len(page_calls) == calls_before_replay

        # Publish Gold via SalesImportWorker
        worker = SalesImportWorker(lambda: sales_pg_env.settings)
        assert worker.run_once(sales_pg_env.settings) is True

        # 4. Failed validation sync (invalid negative quantity + attempted cursor "cur_BAD") MUST NOT advance cursor!
        def _bad_payload_transport(_request: httpx.Request) -> httpx.Response:
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={
                    "data": {
                        "orders": [
                            {
                                "ext_id": "REST-ORD-BAD",
                                "sold_at": "2026-11-24",
                                "item_code": "SKU-X",
                                "item_name": "Lỗi",
                                "qty": -3,
                                "price_vnd": 50000,
                            }
                        ]
                    },
                    "meta": {"next_cursor": "cur_SHOULD_NOT_SAVE"},
                },
            )

        with pytest.raises(Exception):
            source_service.trigger_rest_source_sync(
                settings=sales_pg_env.settings,
                current_user=admin_user,
                source_public_id=src_id,
                payload=TriggerSourceSyncRequest(idempotency_key="sync_req_bad"),
                dns_resolver=_public_dns,
                http_client_factory=lambda **kw: httpx.Client(
                    transport=httpx.MockTransport(_bad_payload_transport),
                    **kw,
                ),
            )

        with Session(engine) as s:
            src_row = s.scalar(select(DataSource).where(DataSource.public_id == src_id))
            assert src_row is not None
            assert src_row.cursor_value == "cur_final_2"
            assert src_row.last_sync_status == "FAILED"
            assert s.query(SalesOrder).count() == 2
            failed_run = s.scalar(
                select(SourceSyncRun)
                .where(SourceSyncRun.source_id == src_row.id, SourceSyncRun.status == "FAILED")
                .order_by(SourceSyncRun.id.desc())
                .limit(1)
            )
            assert failed_run is not None
            assert failed_run.cursor_after == "cur_final_2"
    finally:
        engine.dispose()


def test_integration_api_key_lifecycle_and_signed_webhook_replay_protection(
    sales_pg_env: SalesPgTestContext,
) -> None:
    _create_role_user(
        sales_pg_env.scoped_dsn,
        username="whk_admin",
        role="admin",
        password="AdminPassword#2026",
    )

    with TestClient(app) as client:
        hdrs = _login_hdrs(client, "whk_admin", "AdminPassword#2026")

        # Create scoped integration API key
        k_res = client.post(
            "/api/v1/sources/api-keys",
            headers=hdrs,
            json={"name": "POS Webhook Key", "scopes": ["sources:webhook_ingest"]},
        )
        assert k_res.status_code == 201, k_res.text
        k_data = k_res.json()
        key_id = k_data["key_id"]
        plaintext_key = k_data["plaintext_key"]
        assert plaintext_key.startswith("rdai_live_")

        # List API keys NEVER exposes plaintext token
        k_list = client.get("/api/v1/sources/api-keys", headers=hdrs).json()
        assert plaintext_key not in json.dumps(k_list)

        # Create webhook source
        wh_secret = "whsec_signed_intake_secret_2026"
        s_res = client.post(
            "/api/v1/sources",
            headers=hdrs,
            json={
                "name": "Webhook Bán hàng",
                "connector_type": "WEBHOOK_INTAKE",
                "secret_value": wh_secret,
            },
        )
        assert s_res.status_code == 201, s_res.text
        src_id = s_res.json()["source_id"]

        payload_obj = {
            "event_type": "sales.order.created",
            "rows": [
                {
                    "order_id": "WHK-ORD-01",
                    "order_date": "2026-11-24",
                    "product_id": "SKU-W1",
                    "product_name": "Nước ép Táo",
                    "category": "Đồ uống",
                    "quantity": 3,
                    "unit_price": 45000,
                    "channel": "Online",
                }
            ],
        }
        raw_body = json.dumps(payload_obj).encode("utf-8")
        ts_now = str(int(datetime.now(timezone.utc).timestamp()))
        sig = "sha256=" + hmac.new(
            wh_secret.encode("utf-8"),
            f"{ts_now}.".encode("utf-8") + raw_body,
            hashlib.sha256,
        ).hexdigest()

        # Bad signature -> 401
        bad_wh = client.post(
            f"/api/v1/sources/{src_id}/webhook",
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Delivery": "deliv_bad_01",
                "X-Webhook-Timestamp": ts_now,
                "X-Webhook-Signature": "sha256=" + "f" * 64,
            },
            content=raw_body,
        )
        assert bad_wh.status_code == 401

        # Valid signed webhook + API key -> 200 COMMITTED
        ok_wh = client.post(
            f"/api/v1/sources/{src_id}/webhook",
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Delivery": "deliv_001",
                "X-Webhook-Timestamp": ts_now,
                "X-Webhook-Signature": sig,
                "X-Integration-Key": plaintext_key,
            },
            content=raw_body,
        )
        assert ok_wh.status_code == 200, ok_wh.text
        assert ok_wh.json()["status"] == "COMMITTED"
        assert ok_wh.json()["records_committed"] == 1

        # Duplicate delivery_id replay -> DUPLICATE_IGNORED
        dup_wh = client.post(
            f"/api/v1/sources/{src_id}/webhook",
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Delivery": "deliv_001",
                "X-Webhook-Timestamp": ts_now,
                "X-Webhook-Signature": sig,
                "X-Integration-Key": plaintext_key,
            },
            content=raw_body,
        )
        assert dup_wh.status_code == 200
        assert dup_wh.json()["status"] == "DUPLICATE_IGNORED"

        # Revoke API key -> rejected on next signed delivery
        assert client.delete(f"/api/v1/sources/api-keys/{key_id}", headers=hdrs).status_code == 204
        rev_wh = client.post(
            f"/api/v1/sources/{src_id}/webhook",
            headers={
                "Content-Type": "application/json",
                "X-Webhook-Delivery": "deliv_002",
                "X-Webhook-Timestamp": ts_now,
                "X-Webhook-Signature": sig,
                "X-Integration-Key": plaintext_key,
            },
            content=raw_body,
        )
        assert rev_wh.status_code == 401

        worker = SalesImportWorker(lambda: sales_pg_env.settings)
        assert worker.run_once(sales_pg_env.settings) is True
