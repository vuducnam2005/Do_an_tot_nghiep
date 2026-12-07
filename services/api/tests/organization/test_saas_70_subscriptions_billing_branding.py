"""Comprehensive PostgreSQL integration tests for SAAS-70: plans, entitlements, VND metering, signed webhooks, RBAC, backup/portability secret safety, branding/domains & telemetry SLA."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import secrets
from typing import Iterator
import zipfile

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings, get_settings
from app.db.session import normalize_postgres_dsn, session_scope
from app.main import app
from app.modules.audit.backup import _AUTH_EXCLUDED_FROM_PLAINTEXT
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.tenant.models import (
    Tenant,
    TenantPortabilityBundle,
    TenantResourceBinding,
    TenantWorkspace,
)
from app.modules.tenant.saas_models import (
    SaasBillingProviderConfig,
    SaasInvoice,
    TenantSubscription,
)
from tests.auth.pg_test_guard import build_schema_scoped_dsn, validate_test_database_url

pytestmark = pytest.mark.postgres_integration

_API_DIR = Path(__file__).resolve().parents[2]


@contextmanager
def _isolated_pg_schema(tmp_path: Path) -> Iterator[tuple[str, str, Settings]]:
    raw_base = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_base:
        pytest.fail("TEST_DATABASE_URL is required for SAAS-70 PostgreSQL tests.")
    norm_base = normalize_postgres_dsn(raw_base)
    validate_test_database_url(norm_base, raw_app_url=os.getenv("DATABASE_URL", ""))
    schema = f"auth_test_{secrets.token_hex(8)}"
    scoped_dsn = build_schema_scoped_dsn(norm_base, schema)
    eng = create_engine(norm_base, poolclass=pool.NullPool, future=True)
    with eng.connect() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
        conn.commit()

    lakehouse_dir = tmp_path / "lakehouse"
    lakehouse_dir.mkdir(parents=True, exist_ok=True)
    quality_dir = tmp_path / "quality"
    quality_dir.mkdir(parents=True, exist_ok=True)
    meta_dir = tmp_path / "metadata"
    meta_dir.mkdir(parents=True, exist_ok=True)
    csv_path = tmp_path / "dummy.csv"
    csv_path.write_text(
        "order_id,order_date,product_id,product_name,quantity,unit_price,currency\n"
        "ORD-1,2026-10-01,SKU-1,San pham 1,1,10000,VND\n",
        encoding="utf-8",
    )

    test_settings = Settings(
        api_env="test",
        data_source_path=csv_path,
        metadata_dir=meta_dir,
        lakehouse_dir=lakehouse_dir,
        quality_dir=quality_dir,
        database_url=scoped_dsn,
        sales_default_namespace="default_retail",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
        source_secret_key="saas70-unit-secret-key-at-least-32-chars!!",
    )
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        yield scoped_dsn, schema, test_settings
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        with eng.connect() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
            conn.commit()
        eng.dispose()


def _run_alembic(dsn: str, schema: str, op_name: str, target: str) -> None:
    cfg = Config(str(_API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
    cfg.attributes["database_url"] = dsn
    cfg.attributes["target_schema"] = schema
    cfg.attributes["skip_logging_config"] = True
    if op_name == "upgrade":
        command.upgrade(cfg, target)
    else:
        command.downgrade(cfg, target)


def _seed_user_and_login(
    client: TestClient,
    *,
    settings: Settings,
    username: str,
    role: str,
    display_name: str,
    location_access_mode: str = "ALL_LOCATIONS",
) -> tuple[int, dict[str, str]]:
    pw = "SaasSecret#2026"
    with session_scope(settings) as session:
        user = AuthUser(
            username=username,
            display_name=display_name,
            password_hash=hash_password(pw),
            is_active=True,
            is_admin=(role == "admin"),
            role=role,
            location_access_mode=location_access_mode,
            must_change_password=False,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        user_id = int(user.id)

    login_res = client.post("/api/v1/auth/login", json={"username": username, "password": pw})
    assert login_res.status_code == 200, login_res.text
    token = login_res.json()["access_token"]
    return user_id, {"Authorization": f"Bearer {token}"}


def _sign_webhook(secret: str, body: bytes, *, ts_offset_seconds: int = 0) -> tuple[str, str]:
    ts = str(int((datetime.now(timezone.utc) + timedelta(seconds=ts_offset_seconds)).timestamp()))
    sig = "sha256=" + hmac.new(
        secret.encode("utf-8"),
        f"{ts}.".encode("utf-8") + body,
        hashlib.sha256,
    ).hexdigest()
    return ts, sig


def test_alembic_0041_roundtrip_and_db_invoice_constraints(tmp_path: Path) -> None:
    with _isolated_pg_schema(tmp_path) as (scoped_dsn, schema, settings):
        _run_alembic(scoped_dsn, schema, "upgrade", "20261127_0040")
        eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            tables_0040 = set(inspect(eng).get_table_names(schema=schema))
            count_0040 = len([t for t in tables_0040 if t != "alembic_version"])

            _run_alembic(scoped_dsn, schema, "upgrade", "20261127_0041")
            tables_0041 = set(inspect(eng).get_table_names(schema=schema))
            expected_new = {
                "saas_plans",
                "tenant_subscriptions",
                "saas_billing_provider_configs",
                "saas_usage_records",
                "saas_invoices",
                "saas_billing_webhook_events",
                "tenant_brand_domains",
            }
            assert expected_new.issubset(tables_0041)
            assert len([t for t in tables_0041 if t != "alembic_version"]) == count_0040 + 7

            _run_alembic(scoped_dsn, schema, "downgrade", "20261127_0040")
            tables_back = set(inspect(eng).get_table_names(schema=schema))
            assert expected_new.isdisjoint(tables_back)
            assert len([t for t in tables_back if t != "alembic_version"]) == count_0040

            _run_alembic(scoped_dsn, schema, "upgrade", "head")
        finally:
            eng.dispose()

        with TestClient(app) as client:
            _, admin_hdr = _seed_user_and_login(
                client,
                settings=settings,
                username="admin_db",
                role="admin",
                display_name="Admin DB",
            )
            ws_res = client.get("/api/v1/saas/workspace", headers=admin_hdr)
            assert ws_res.status_code == 200, ws_res.text

        with session_scope(settings) as session:
            tenant = session.scalar(select(Tenant).limit(1))
            assert tenant is not None
            sub = session.scalar(select(TenantSubscription).where(TenantSubscription.tenant_id == tenant.id))
            assert sub is not None

            fake_zero = SaasInvoice(
                public_id="inv_fakezero01",
                invoice_number="INV-FAKE-0001",
                tenant_id=tenant.id,
                subscription_id=sub.id,
                plan_code="PRO",
                billing_cycle="MONTHLY",
                period_start=sub.current_period_start,
                period_end=sub.current_period_end,
                currency="VND",
                base_amount_vnd=1490000,
                usage_amount_vnd=0,
                total_amount_vnd=1490000,
                financial_status="PAID_ZERO_TIER",
                provider_code="UNCONFIGURED",
            )
            session.add(fake_zero)
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()

            fake_verified = SaasInvoice(
                public_id="inv_fakever02",
                invoice_number="INV-FAKE-0002",
                tenant_id=tenant.id,
                subscription_id=sub.id,
                plan_code="PRO",
                billing_cycle="MONTHLY",
                period_start=sub.current_period_start,
                period_end=sub.current_period_end,
                currency="VND",
                base_amount_vnd=1490000,
                usage_amount_vnd=0,
                total_amount_vnd=1490000,
                financial_status="PAID_PROVIDER_VERIFIED",
                provider_code="VNPAY_SIGNED",
                provider_invoice_ref=None,
                webhook_event_id=None,
            )
            session.add(fake_verified)
            with pytest.raises(IntegrityError):
                session.flush()
            session.rollback()


def test_plans_rbac_capabilities_entitlements_and_free_tier_gates(tmp_path: Path) -> None:
    with _isolated_pg_schema(tmp_path) as (scoped_dsn, schema, settings):
        _run_alembic(scoped_dsn, schema, "upgrade", "head")
        with TestClient(app) as client:
            _, admin_hdr = _seed_user_and_login(
                client,
                settings=settings,
                username="admin_s",
                role="admin",
                display_name="Admin S",
            )
            _, mgr_hdr = _seed_user_and_login(
                client,
                settings=settings,
                username="mgr_s",
                role="manager",
                display_name="Manager S",
            )
            _, analyst_hdr = _seed_user_and_login(
                client,
                settings=settings,
                username="analyst_s",
                role="analyst",
                display_name="Analyst S",
            )
            _, viewer_hdr = _seed_user_and_login(
                client,
                settings=settings,
                username="viewer_s",
                role="viewer",
                display_name="Viewer S",
            )

            plans_res = client.get("/api/v1/saas/plans", headers=viewer_hdr)
            assert plans_res.status_code == 200
            codes = [p["plan_code"] for p in plans_res.json()]
            assert codes == ["STANDARD_LOCAL", "FREE", "PRO", "ENTERPRISE"]

            for hdr, expected_role in [
                (admin_hdr, "admin"),
                (mgr_hdr, "manager"),
                (analyst_hdr, "analyst"),
                (viewer_hdr, "viewer"),
            ]:
                cap_res = client.get("/api/v1/saas/capabilities", headers=hdr)
                assert cap_res.status_code == 200, cap_res.text
                cap_data = cap_res.json()
                assert cap_data["user_role"] == expected_role
                cap_raw = json.dumps(cap_data).casefold()
                for forbidden in (
                    "webhook_secret",
                    "billing_provider",
                    "checkout_endpoint_url",
                    "invoices",
                    "webhook_events",
                    "provider_invoice_ref",
                ):
                    assert forbidden not in cap_raw

            assert client.get("/api/v1/saas/workspace", headers=mgr_hdr).status_code == 200
            assert client.get("/api/v1/saas/workspace", headers=analyst_hdr).status_code == 403
            assert client.get("/api/v1/saas/workspace", headers=viewer_hdr).status_code == 403

            for non_admin in (mgr_hdr, analyst_hdr, viewer_hdr):
                assert (
                    client.put(
                        "/api/v1/saas/subscription",
                        headers=non_admin,
                        json={"plan_code": "PRO", "billing_cycle": "MONTHLY"},
                    ).status_code
                    == 403
                )
                assert (
                    client.put(
                        "/api/v1/saas/billing-provider",
                        headers=non_admin,
                        json={"provider_code": "VNPAY_SIGNED", "is_enabled": True, "webhook_secret": "1234567890abcdef"},
                    ).status_code
                    == 403
                )

            ten_b = client.post(
                "/api/v1/tenant/admin/tenants",
                headers=admin_hdr,
                json={
                    "tenant_code": "free_retail_b",
                    "tenant_name": "Chi nhánh Cơ bản B",
                    "tier": "FREE",
                    "initial_workspace_name": "Không gian Cơ bản B",
                    "initial_source_namespace": "free_retail_b",
                },
            )
            assert ten_b.status_code == 201, ten_b.text
            ws_b = client.get("/api/v1/saas/workspace", headers=admin_hdr)
            assert ws_b.status_code == 200
            assert ws_b.json()["subscription"]["plan_code"] == "FREE"
            assert ws_b.json()["subscription"]["live_billing_verified"] is False

            brand_fail = client.put(
                "/api/v1/saas/branding",
                headers=admin_hdr,
                json={
                    "brand_display_name": "Thuong hieu Moi",
                    "brand_tagline_vi": "Khau hieu moi",
                    "primary_color_hex": "#2457D6",
                    "secondary_color_hex": "#0F766E",
                    "accent_color_hex": "#102A43",
                },
            )
            assert brand_fail.status_code == 403
            assert brand_fail.json()["error_code"] == "TENANT_ENTITLEMENT_REQUIRED"

            rep_fail = client.put(
                "/api/v1/reports/delivery-policy",
                headers=admin_hdr,
                json={
                    "is_enabled": True,
                    "authorized_recipients": ["ops@example.com"],
                    "require_non_empty_rows": True,
                },
            )
            assert rep_fail.status_code == 403
            assert rep_fail.json()["error_code"] == "TENANT_ENTITLEMENT_REQUIRED"


def test_usage_metering_pro_billing_webhook_idempotency_concurrency_and_isolation(tmp_path: Path) -> None:
    with _isolated_pg_schema(tmp_path) as (scoped_dsn, schema, settings):
        _run_alembic(scoped_dsn, schema, "upgrade", "head")
        with TestClient(app) as client:
            _, admin_hdr = _seed_user_and_login(
                client,
                settings=settings,
                username="admin_bill",
                role="admin",
                display_name="Admin Bill",
            )

            ten_b_res = client.post(
                "/api/v1/tenant/admin/tenants",
                headers=admin_hdr,
                json={
                    "tenant_code": "pro_retail_b",
                    "tenant_name": "Chuỗi Bán Lẻ B",
                    "tier": "PRO",
                    "initial_workspace_name": "Kho B1",
                    "initial_source_namespace": "pro_retail_b",
                },
            )
            assert ten_b_res.status_code == 201, ten_b_res.text
            tenant_b_id = ten_b_res.json()["active_tenant"]["tenant_id"]

            with session_scope(settings) as session:
                tenant_b = session.scalar(select(Tenant).where(Tenant.public_id == tenant_b_id))
                assert tenant_b is not None
                for idx in range(2, 12):
                    session.add(
                        TenantWorkspace(
                            public_id=f"wsp_extra_{idx:02d}",
                            tenant_id=tenant_b.id,
                            workspace_code=f"branch_{idx:02d}",
                            workspace_name=f"Chi nhánh {idx}",
                            workspace_type="PRODUCTION",
                            bound_source_namespace=f"pro_retail_b_ws_{idx}",
                            status="ACTIVE",
                            is_default=False,
                        )
                    )
                for req_idx in range(2):
                    session.add(
                        TenantResourceBinding(
                            public_id=f"trb_ai_{req_idx}",
                            tenant_id=tenant_b.id,
                            resource_type="AI_CACHE_NS",
                            resource_ref_id=f"req:ask_{req_idx}",
                            source_namespace="pro_retail_b",
                            is_active=True,
                        )
                    )
                session.commit()

            sub_res = client.put(
                "/api/v1/saas/subscription",
                headers=admin_hdr,
                json={"plan_code": "PRO", "billing_cycle": "MONTHLY", "cancel_at_period_end": False},
            )
            assert sub_res.status_code == 200, sub_res.text
            ws_json = sub_res.json()
            assert ws_json["subscription"]["live_billing_verified"] is False
            assert ws_json["estimated_base_vnd"] == 1_490_000
            assert ws_json["estimated_usage_vnd"] == 150_000
            assert ws_json["estimated_total_vnd"] == 1_640_000
            assert len(ws_json["invoices"]) == 1
            first_inv = ws_json["invoices"][0]
            assert first_inv["financial_status"] == "ISSUED_AWAITING_PROVIDER"
            assert first_inv["total_amount_vnd"] == 1_640_000

            m1 = client.post("/api/v1/saas/usage/meter-invoice", headers=admin_hdr, json={"notes_vi": "Chốt lần 1"})
            m2 = client.post("/api/v1/saas/usage/meter-invoice", headers=admin_hdr, json={"notes_vi": "Chốt lần 2"})
            assert m1.status_code == 200 and m2.status_code == 200
            assert m1.json()["invoice_id"] == first_inv["invoice_id"]
            assert m2.json()["invoice_id"] == first_inv["invoice_id"]

            unconf_body = json.dumps(
                {
                    "event_id": "evt_unconf_01",
                    "event_type": "invoice.paid",
                    "invoice_id": first_inv["invoice_id"],
                    "provider_invoice_ref": "VNP-001",
                    "amount_vnd": 1_640_000,
                }
            ).encode("utf-8")
            ts_u, sig_u = _sign_webhook("any-secret-at-least-16", unconf_body)
            fail_unconf = client.post(
                f"/api/v1/billing/webhooks/{tenant_b_id}/VNPAY_SIGNED",
                headers={
                    "Content-Type": "application/json",
                    "X-Webhook-Timestamp": ts_u,
                    "X-Webhook-Signature": sig_u,
                },
                content=unconf_body,
            )
            assert fail_unconf.status_code == 403
            assert fail_unconf.json()["error_code"] == "BILLING_WEBHOOK_NOT_CONFIGURED"

            wh_secret = "vnpay-live-hmac-secret-2026-xyz!!"
            cfg_res = client.put(
                "/api/v1/saas/billing-provider",
                headers=admin_hdr,
                json={
                    "provider_code": "VNPAY_SIGNED",
                    "is_enabled": True,
                    "checkout_endpoint_url": "https://pay.saoviet-example.vn/vnpay/checkout",
                    "webhook_secret": wh_secret,
                    "live_mode_declared": True,
                },
            )
            assert cfg_res.status_code == 200, cfg_res.text
            cfg_json = cfg_res.json()
            assert cfg_json["secret_configured"] is True
            assert wh_secret not in json.dumps(cfg_json)
            assert "saas_billing_provider_configs" in _AUTH_EXCLUDED_FROM_PLAINTEXT

            with session_scope(settings) as session:
                bpc_row = session.scalar(select(SaasBillingProviderConfig).join(Tenant).where(Tenant.public_id == tenant_b_id))
                assert bpc_row is not None
                assert bpc_row.webhook_secret_ciphertext
                assert bpc_row.webhook_secret_ciphertext != wh_secret

            bnd_res = client.post(
                f"/api/v1/tenant/admin/tenants/{tenant_b_id}/export-portability",
                headers=admin_hdr,
                json={"bundle_type": "TENANT_PORTABILITY_EXPORT", "include_workspaces": True},
            )
            assert bnd_res.status_code == 201, bnd_res.text
            with session_scope(settings) as session:
                bnd_row = session.scalar(
                    select(TenantPortabilityBundle).where(TenantPortabilityBundle.public_id == bnd_res.json()["bundle_id"])
                )
                assert bnd_row is not None
                zip_path = (settings.lakehouse_dir.parent / "tenant_bundles" / bnd_row.archive_relpath).resolve()
                with zipfile.ZipFile(zip_path, "r") as zf:
                    raw_port = zf.read("tenant_portability.json").decode("utf-8")
                    assert wh_secret not in raw_port
                    assert "webhook_secret" not in raw_port.casefold()

            bad_sig = client.post(
                f"/api/v1/billing/webhooks/{tenant_b_id}/VNPAY_SIGNED",
                headers={
                    "Content-Type": "application/json",
                    "X-Webhook-Timestamp": str(int(datetime.now(timezone.utc).timestamp())),
                    "X-Webhook-Signature": "sha256=" + ("0" * 64),
                },
                content=unconf_body,
            )
            assert bad_sig.status_code == 401

            ts_stale, sig_stale = _sign_webhook(wh_secret, unconf_body, ts_offset_seconds=-900)
            stale_res = client.post(
                f"/api/v1/billing/webhooks/{tenant_b_id}/VNPAY_SIGNED",
                headers={
                    "Content-Type": "application/json",
                    "X-Webhook-Timestamp": ts_stale,
                    "X-Webhook-Signature": sig_stale,
                },
                content=unconf_body,
            )
            assert stale_res.status_code == 401

            wrong_amt_body = json.dumps(
                {
                    "event_id": "evt_wrong_amt_01",
                    "event_type": "invoice.paid",
                    "invoice_id": first_inv["invoice_id"],
                    "provider_invoice_ref": "VNP-REF-BAD",
                    "amount_vnd": 9999,
                }
            ).encode("utf-8")
            ts_wa, sig_wa = _sign_webhook(wh_secret, wrong_amt_body)
            wrong_amt_res = client.post(
                f"/api/v1/billing/webhooks/{tenant_b_id}/VNPAY_SIGNED",
                headers={
                    "Content-Type": "application/json",
                    "X-Webhook-Timestamp": ts_wa,
                    "X-Webhook-Signature": sig_wa,
                },
                content=wrong_amt_body,
            )
            assert wrong_amt_res.status_code == 422

            paid_body = json.dumps(
                {
                    "event_id": "evt_paid_b_001",
                    "event_type": "invoice.paid",
                    "invoice_id": first_inv["invoice_id"],
                    "provider_invoice_ref": "VNPAY-2026-8881",
                    "amount_vnd": 1_640_000,
                }
            ).encode("utf-8")

            def _send_paid(_idx: int) -> tuple[int, str]:
                ts_p, sig_p = _sign_webhook(wh_secret, paid_body)
                resp = client.post(
                    f"/api/v1/billing/webhooks/{tenant_b_id}/VNPAY_SIGNED",
                    headers={
                        "Content-Type": "application/json",
                        "X-Webhook-Timestamp": ts_p,
                        "X-Webhook-Signature": sig_p,
                    },
                    content=paid_body,
                )
                return resp.status_code, resp.json().get("processing_status", resp.text)

            with ThreadPoolExecutor(max_workers=3) as pool_exec:
                outcomes = list(pool_exec.map(_send_paid, range(3)))
            assert all(code == 200 for code, _ in outcomes), outcomes
            statuses = [st for _, st in outcomes]
            assert statuses.count("PROCESSED") == 1
            assert statuses.count("DUPLICATE_IGNORED") == 2

            m3 = client.post("/api/v1/saas/usage/meter-invoice", headers=admin_hdr, json={})
            assert m3.status_code == 200
            assert m3.json()["invoice_id"] == first_inv["invoice_id"]
            assert m3.json()["financial_status"] == "PAID_PROVIDER_VERIFIED"

            tampered_body = json.dumps(
                {
                    "event_id": "evt_paid_b_001",
                    "event_type": "subscription.canceled",
                }
            ).encode("utf-8")
            ts_t, sig_t = _sign_webhook(wh_secret, tampered_body)
            tamper_res = client.post(
                f"/api/v1/billing/webhooks/{tenant_b_id}/VNPAY_SIGNED",
                headers={
                    "Content-Type": "application/json",
                    "X-Webhook-Timestamp": ts_t,
                    "X-Webhook-Signature": sig_t,
                },
                content=tampered_body,
            )
            assert tamper_res.status_code == 409

            tenants_list = client.get("/api/v1/tenant/context", headers=admin_hdr).json()["accessible_tenants"]
            ten_a = next(t for t in tenants_list if t["tenant_code"] == "default_retail")
            ten_a_id = ten_a["tenant_id"]
            sw_a = client.post(
                "/api/v1/tenant/context/switch",
                headers=admin_hdr,
                json={"tenant_id": ten_a_id},
            )
            assert sw_a.status_code == 200

            secret_a = "tenant-a-webhook-signing-key-2026!!"
            assert (
                client.put(
                    "/api/v1/saas/billing-provider",
                    headers=admin_hdr,
                    json={
                        "provider_code": "CUSTOM_HMAC",
                        "is_enabled": True,
                        "webhook_secret": secret_a,
                    },
                ).status_code
                == 200
            )
            cross_body = json.dumps(
                {
                    "event_id": "evt_cross_attack_01",
                    "event_type": "invoice.paid",
                    "invoice_id": first_inv["invoice_id"],
                    "provider_invoice_ref": "CROSS-999",
                    "amount_vnd": 1_640_000,
                }
            ).encode("utf-8")
            ts_c, sig_c = _sign_webhook(secret_a, cross_body)
            cross_wh = client.post(
                f"/api/v1/billing/webhooks/{ten_a_id}/CUSTOM_HMAC",
                headers={
                    "Content-Type": "application/json",
                    "X-Webhook-Timestamp": ts_c,
                    "X-Webhook-Signature": sig_c,
                },
                content=cross_body,
            )
            assert cross_wh.status_code == 403
            assert cross_wh.json()["error_code"] == "TENANT_CROSS_ACCESS_DENIED"

            cross_exp = client.get(f"/api/v1/saas/invoices/{first_inv['invoice_id']}/export", headers=admin_hdr)
            assert cross_exp.status_code == 403


def test_branding_domain_policy_reports_hook_and_real_sla_telemetry(tmp_path: Path) -> None:
    with _isolated_pg_schema(tmp_path) as (scoped_dsn, schema, settings):
        _run_alembic(scoped_dsn, schema, "upgrade", "head")
        with TestClient(app) as client:
            _, admin_hdr = _seed_user_and_login(
                client,
                settings=settings,
                username="admin_brd",
                role="admin",
                display_name="Admin Brand",
            )

            bad_logo = client.put(
                "/api/v1/saas/branding",
                headers=admin_hdr,
                json={
                    "brand_display_name": "Chuỗi Bán Lẻ Miền Nam",
                    "brand_tagline_vi": "Quản trị chuẩn xác",
                    "logo_url": "http://127.0.0.1:8080/secret-logo.png",
                },
            )
            assert bad_logo.status_code == 422

            for bad_dom in ("retail.local", "10.0.0.5", "http://bad.example.com/path"):
                bad_d_res = client.put(
                    "/api/v1/saas/branding",
                    headers=admin_hdr,
                    json={
                        "brand_display_name": "Chuỗi Bán Lẻ Miền Nam",
                        "brand_tagline_vi": "Quản trị chuẩn xác",
                        "custom_domain": bad_dom,
                    },
                )
                assert bad_d_res.status_code == 422, bad_dom

            ok_brand = client.put(
                "/api/v1/saas/branding",
                headers=admin_hdr,
                json={
                    "brand_display_name": "Chuỗi Bán Lẻ Sao Việt",
                    "brand_tagline_vi": "Hiệu suất từng cửa hàng mỗi ngày",
                    "primary_color_hex": "#0F766E",
                    "secondary_color_hex": "#2457D6",
                    "accent_color_hex": "#102A43",
                    "logo_url": "https://cdn.saoviet-retail.vn/brand/logo.png",
                    "report_header_footer_vi": "Báo cáo quản trị nội bộ - Công ty Sao Việt",
                    "custom_domain": "analytics.saoviet-retail.vn",
                    "tls_policy_mode": "MANAGED_TLS_REQUIRED",
                    "enforce_brand_on_reports": True,
                },
            )
            assert ok_brand.status_code == 200, ok_brand.text
            bd = ok_brand.json()
            assert bd["domain_status"] == "PENDING_DNS_TXT"
            assert bd["tls_verified"] is False
            token = bd["domain_verification_token"]
            assert token and token.startswith("rdai-verify-")

            ver_res = client.post(
                "/api/v1/saas/branding/verify-domain-policy",
                headers=admin_hdr,
                json={"declared_txt_record": token},
            )
            assert ver_res.status_code == 200, ver_res.text
            assert ver_res.json()["domain_status"] == "VERIFIED_DOMAIN_POLICY"
            assert ver_res.json()["tls_verified"] is False

            cap = client.get("/api/v1/saas/capabilities", headers=admin_hdr).json()
            assert cap["brand_display_name"] == "Chuỗi Bán Lẻ Sao Việt"
            assert cap["primary_color_hex"] == "#0F766E"
            assert cap["custom_branding_active"] is True

            rep_ws = client.get("/api/v1/reports/workspace", headers=admin_hdr)
            assert rep_ws.status_code == 200, rep_ws.text
            assert rep_ws.json()["brand_profile"]["brand_display_name"] == "Chuỗi Bán Lẻ Sao Việt"
            assert rep_ws.json()["brand_profile"]["report_header_footer_vi"] == "Báo cáo quản trị nội bộ - Công ty Sao Việt"

            flush_res = client.post("/api/v1/ops/telemetry/flush", headers=admin_hdr)
            assert flush_res.status_code == 201, flush_res.text
            flushed = flush_res.json()

            ws_sla = client.get("/api/v1/saas/workspace", headers=admin_hdr).json()["sla_monitoring"]
            assert ws_sla["sample_rollups_count"] >= 1
            assert ws_sla["total_requests_observed"] >= int(flushed["request_count"])
            assert ws_sla["total_requests_observed"] >= 1
            assert ws_sla["observed_uptime_pct"] is not None
            assert ws_sla["avg_latency_p95_ms"] is not None
            assert ws_sla["sla_status"] in {"MEETS_TARGET", "BELOW_TARGET"}
