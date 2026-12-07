"""PostgreSQL integration & contract tests for MOBILE-54 (shared /api/v1/mobile/*, device revocation, encrypted push fail-closed, read-first sync)."""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.schemas import LineageRecord
from app.main import app as shared_app
from app.modules.audit.backup import _AUTH_EXCLUDED_FROM_PLAINTEXT
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.mobile.models import MobilePushSubscription
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sources.service import _commit_canonical_csv_in_tx
from app.modules.sales.worker import SalesImportWorker
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration

API_DIR = Path(__file__).resolve().parents[2]


def _alembic_cfg(conn, *, target_schema: str, database_url: str) -> Config:
    cfg = Config(str(API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(API_DIR / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url.replace("%", "%%"))
    cfg.attributes["connection"] = conn
    cfg.attributes["target_schema"] = target_schema
    cfg.attributes["database_url"] = database_url
    cfg.attributes["skip_logging_config"] = True
    return cfg


@contextmanager
def _make_client(settings: Settings) -> Iterator[TestClient]:
    prev = shared_app.dependency_overrides.get(get_settings)
    shared_app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(shared_app) as client:
            yield client
    finally:
        if prev is None:
            shared_app.dependency_overrides.pop(get_settings, None)
        else:
            shared_app.dependency_overrides[get_settings] = prev


def _create_user(
    settings: Settings,
    *,
    username: str,
    password: str,
    role: str,
    location_access_mode: str = "ALL_LOCATIONS",
) -> int:
    engine = create_engine(settings.database_url, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            user = AuthUser(
                username=username,
                password_hash=hash_password(password),
                display_name=f"User {username}",
                role=role,
                is_admin=(role == "admin"),
                is_active=True,
                must_change_password=False,
                location_access_mode=location_access_mode,
            )
            session.add(user)
            session.commit()
            return int(user.id)
    finally:
        engine.dispose()


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _seed_gold(settings: Settings, *, actor_user_id: int) -> LineageRecord:
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    start = date(2026, 9, 1)
    for i in range(14):
        d = (start + timedelta(days=i)).isoformat()
        ch = "Online" if i % 2 == 0 else "Tại quầy"
        lines.append(f"MOB-{i:03d},{d},SP-{(i % 3) + 1},Cà Phê {(i % 3) + 1},Đồ uống,3,60000,{ch}")
    csv_text = "\n".join(lines) + "\n"
    profile = resolve_sales_source_profile(settings)
    engine = create_engine(settings.database_url, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            _commit_canonical_csv_in_tx(
                session,
                settings=settings,
                profile=profile,
                actor_user_id=actor_user_id,
                csv_text=csv_text,
                source_filename="mobile_seed.csv",
            )
            session.commit()
    finally:
        engine.dispose()
    SalesImportWorker(lambda: settings).run_once(settings)
    paths = PipelinePaths.from_settings(settings)
    return LineageRecord.model_validate_json(
        paths.published_gold_manifest_path.read_text(encoding="utf-8")
    )


def test_migration_0044_roundtrip_and_no_fake_push_sent_db_guard(
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    new_tables = {
        "mobile_devices",
        "mobile_push_subscriptions",
        "mobile_push_dispatch_logs",
    }
    try:
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            tables_head = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert new_tables <= tables_head

            # DB CheckConstraint strictly blocks fake SENT_LIVE when external_provider_configured = false
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        """
                        INSERT INTO mobile_push_dispatch_logs
                            (public_id, provider, external_provider_configured,
                             delivery_status, deep_link_url, title_vi, reason_code, reason_vi)
                        VALUES
                            ('mplog_fake_001', 'EXPO_PUSH', false,
                             'SENT_LIVE', 'retaildecision://alerts', 'Fake', 'FAKE', 'Fake sent')
                        """
                    )
                )
            conn.rollback()

            cfg = _alembic_cfg(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            command.downgrade(cfg, "20261128_0043")
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert new_tables.isdisjoint(tables_down)

            command.upgrade(cfg, "20261128_0044")
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert new_tables <= tables_up
            assert len(tables_up) == len(tables_down) + len(new_tables)
            command.upgrade(cfg, "head")
    finally:
        engine.dispose()


def test_mobile_compatibility_bootstrap_and_biometric_cannot_bypass_revocation(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    settings = replace(
        sales_pg_env.settings,
        forecast_models_dir=tmp_path / "models_mob1",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    admin_id = _create_user(settings, username="mob_admin", password="StrongPass#2026!", role="admin")
    _create_user(settings, username="mob_viewer", password="StrongPass#2026!", role="viewer")
    _seed_gold(settings, actor_user_id=admin_id)

    with _make_client(settings) as client:
        # 1. Public compatibility handshake & X-Contract-Version header
        compat_res = client.get("/api/v1/mobile/compatibility")
        assert compat_res.status_code == 200, compat_res.text
        assert compat_res.headers.get("X-Contract-Version") == "v1"
        compat = compat_res.json()
        assert compat["api_contract_version"] == "v1"
        assert compat["shared_backend_single_origin"] is True
        assert compat["push_provider"]["provider_status"] == "UNCONFIGURED"
        assert compat["push_provider"]["live_push_delivery_enabled"] is False
        assert compat["biometric_policy"]["bypasses_revocation"] is False
        assert compat["offline_cache_policy"]["cache_secrets_allowed"] is False

        # 2. Admin login + register mobile device with biometric unlock enabled
        admin_headers = _login(client, "mob_admin", "StrongPass#2026!")
        viewer_headers = _login(client, "mob_viewer", "StrongPass#2026!")

        reg_res = client.post(
            "/api/v1/mobile/devices/register",
            headers=admin_headers,
            json={
                "device_install_id": "ios-device-install-001",
                "platform": "IOS",
                "device_name": "iPhone 16 Pro Cửa Hàng 1",
                "os_version": "iOS 18.2",
                "app_version": "1.0.0",
                "contract_version": "v1",
                "biometric_unlock_enabled": True,
                "biometric_type": "FACE_ID",
            },
        )
        assert reg_res.status_code == 200, reg_res.text
        device = reg_res.json()
        device_id = device["public_id"]
        assert device["biometric_unlock_enabled"] is True
        assert device["linked_session_active"] is True

        # Cross-user revoke forbidden
        bad_revoke = client.post(
            f"/api/v1/mobile/devices/{device_id}/revoke",
            headers=viewer_headers,
            json={"reason": "Attempt cross-user revoke"},
        )
        assert bad_revoke.status_code == 403

        # 3. Bootstrap succeeds while active
        boot_ok = client.get(
            "/api/v1/mobile/bootstrap",
            headers={**admin_headers, "X-Mobile-Device-ID": "ios-device-install-001"},
        )
        assert boot_ok.status_code == 200, boot_ok.text
        assert boot_ok.json()["session_verified_live"] is True
        assert boot_ok.json()["current_device"]["public_id"] == device_id

        # 4. Revoke mobile device -> linked server session is IMMEDIATELY invalidated
        # so even if local Face ID unlocked Keychain, server rejects the token with 401!
        rev_res = client.post(
            f"/api/v1/mobile/devices/{device_id}/revoke",
            headers=admin_headers,
            json={"reason": "Mất thiết bị khi đi kiểm kho"},
        )
        assert rev_res.status_code == 200, rev_res.text
        assert rev_res.json()["status"] == "REVOKED"
        assert rev_res.json()["linked_session_active"] is False

        # Subsequent calls with the old Keychain token MUST fail closed with 401
        for path in ("/api/v1/mobile/bootstrap", "/api/v1/auth/me", "/api/v1/mobile/sync/read-bundle"):
            blocked = client.get(
                path,
                headers={**admin_headers, "X-Mobile-Device-ID": "ios-device-install-001"},
            )
            assert blocked.status_code == 401, f"Expected 401 on {path}, got {blocked.status_code}"

        # 5. Also verify Web/Auth session revocation invalidates a fresh mobile biometric session
        fresh_headers = _login(client, "mob_admin", "StrongPass#2026!")
        client.post(
            "/api/v1/mobile/devices/register",
            headers=fresh_headers,
            json={
                "device_install_id": "android-device-002",
                "platform": "ANDROID",
                "device_name": "Pixel 9 Quản Lý",
                "os_version": "Android 15",
                "app_version": "1.0.0",
                "biometric_unlock_enabled": True,
                "biometric_type": "BIOMETRICS",
            },
        )
        sessions_res = client.get("/api/v1/auth/sessions", headers=fresh_headers)
        assert sessions_res.status_code == 200
        current_ses_id = next(s["session_id"] for s in sessions_res.json()["items"] if s["is_current"])
        revoke_ses = client.post(f"/api/v1/auth/sessions/{current_ses_id}/revoke", headers=fresh_headers)
        assert revoke_ses.status_code == 200
        boot_after_ses_revoke = client.get(
            "/api/v1/mobile/bootstrap",
            headers={**fresh_headers, "X-Mobile-Device-ID": "android-device-002"},
        )
        assert boot_after_ses_revoke.status_code == 401


def test_mobile_encrypted_push_subscription_honest_unconfigured_and_backup_exclusion(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    assert "mobile_push_subscriptions" in _AUTH_EXCLUDED_FROM_PLAINTEXT

    settings = replace(
        sales_pg_env.settings,
        forecast_models_dir=tmp_path / "models_mob2",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    admin_id = _create_user(settings, username="push_admin", password="StrongPass#2026!", role="admin")
    _seed_gold(settings, actor_user_id=admin_id)
    with _make_client(settings) as client:
        headers = _login(client, "push_admin", "StrongPass#2026!")

        reg = client.post(
            "/api/v1/mobile/devices/register",
            headers=headers,
            json={
                "device_install_id": "expo-push-device-001",
                "platform": "ANDROID",
                "device_name": "Galaxy S24 Cửa Hàng",
                "os_version": "Android 15",
                "app_version": "1.0.0",
            },
        )
        assert reg.status_code == 200
        device_id = reg.json()["public_id"]

        raw_push_token = "ExponentPushToken[SecretLiveDeviceToken9876543210]"
        sub_res = client.put(
            f"/api/v1/mobile/devices/{device_id}/push-subscription",
            headers=headers,
            json={
                "provider": "EXPO_PUSH",
                "permission_status": "GRANTED",
                "push_token": raw_push_token,
                "min_severity": "WARNING",
                "is_enabled": True,
            },
        )
        assert sub_res.status_code == 200, sub_res.text
        assert raw_push_token not in sub_res.text
        sub_item = sub_res.json()["push_subscription"]
        assert sub_item["has_registered_token"] is True
        assert sub_item["token_fingerprint_masked"].startswith("tok_")

        # Verify encrypted at rest in PostgreSQL
        engine = create_engine(settings.database_url, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as db:
                db_sub = db.scalar(select(MobilePushSubscription))
                assert db_sub is not None
                assert db_sub.token_ciphertext is not None
                assert raw_push_token not in db_sub.token_ciphertext
                assert len(db_sub.token_fingerprint or "") == 64
        finally:
            engine.dispose()

        # Honest fail-closed push test dispatch (unconfigured provider -> never pretends sent!)
        dispatch = client.post(
            "/api/v1/mobile/push/test-dispatch",
            headers=headers,
            json={
                "device_id": device_id,
                "title_vi": "Cảnh báo doanh thu giảm mạnh",
                "deep_link_url": "retaildecision://alerts/alrt_demo123",
            },
        )
        assert dispatch.status_code == 200, dispatch.text
        assert raw_push_token not in dispatch.text
        djson = dispatch.json()
        assert djson["sent_live"] is False
        assert djson["external_provider_configured"] is False
        assert djson["delivery_status"] == "BLOCKED_PROVIDER_UNCONFIGURED"
        assert djson["reason_code"] == "MOBILE_PUSH_PROVIDER_NOT_CONFIGURED"

        # Malicious deep link rejected 422
        bad_link = client.post(
            "/api/v1/mobile/push/test-dispatch",
            headers=headers,
            json={
                "device_id": device_id,
                "title_vi": "Bad link",
                "deep_link_url": "https://evil.example/phish",
            },
        )
        assert bad_link.status_code == 422

        # Devices listing also never leaks raw token
        list_res = client.get("/api/v1/mobile/devices", headers=headers)
        assert list_res.status_code == 200
        assert raw_push_token not in list_res.text
        assert len(list_res.json()["recent_dispatch_logs"]) >= 1


def test_mobile_read_sync_bundle_matches_web_metric_semantics_and_rbac(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    settings = replace(
        sales_pg_env.settings,
        forecast_models_dir=tmp_path / "models_mob3",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    admin_id = _create_user(settings, username="sync_admin", password="StrongPass#2026!", role="admin")
    _create_user(settings, username="sync_viewer", password="StrongPass#2026!", role="viewer")
    _seed_gold(settings, actor_user_id=admin_id)
    with _make_client(settings) as client:
        admin_headers = _login(client, "sync_admin", "StrongPass#2026!")
        viewer_headers = _login(client, "sync_viewer", "StrongPass#2026!")

        # Web semantic metric query vs Mobile read-first sync bundle MUST produce identical metrics & snapshot!
        web_metric = client.post(
            "/api/v1/metrics/query",
            headers=admin_headers,
            json={"grain": "day", "compare_mode": "previous_period"},
        )
        assert web_metric.status_code == 200, web_metric.text

        mob_bundle = client.get("/api/v1/mobile/sync/read-bundle", headers=admin_headers)
        assert mob_bundle.status_code == 200, mob_bundle.text
        bjson = mob_bundle.json()
        assert bjson["not_modified"] is False
        assert bjson["read_only_offline_scope"] is True
        assert bjson["metric_registry_version"] == web_metric.json()["registry_version"]
        assert bjson["active_snapshot_id"] == web_metric.json()["snapshot_id"]
        assert bjson["metrics_overview"]["metrics"] == web_metric.json()["metrics"]

        # Delta sync with matching client_snapshot_token returns not_modified=True
        delta = client.get(
            f"/api/v1/mobile/sync/read-bundle?client_snapshot_token={bjson['snapshot_token']}",
            headers=admin_headers,
        )
        assert delta.status_code == 200, delta.text
        assert delta.json()["not_modified"] is True
        assert delta.json()["metrics_overview"] is None

        # Viewer can read permitted sync bundle, but shared /api/v1 strictly blocks write/assistant endpoints
        viewer_sync = client.get("/api/v1/mobile/sync/read-bundle", headers=viewer_headers)
        assert viewer_sync.status_code == 200
        assert client.post("/api/v1/ai/conversations", headers=viewer_headers, json={}).status_code == 403
        assert (
            client.post(
                "/api/v1/decisions/proposals/dprop_0000000000000001/approve",
                headers=viewer_headers,
                json={"expected_version": 1, "idempotency_key": "viewer-try-1"},
            ).status_code
            == 403
        )
