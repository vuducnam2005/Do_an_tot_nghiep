"""Comprehensive PostgreSQL integration tests for TENANT-69: tenant/workspace boundaries, fail-closed anti-spoofing, cross-module isolation, quotas, retention, portability & cross-org aggregation."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import io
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

from app.ai.llmops_service import build_scoped_cache_key
from app.core.config import Settings, get_settings
from app.core.errors import TenantQuotaExceededError
from app.db.session import normalize_postgres_dsn, session_scope
from app.main import app
from app.modules.audit.models import CentralAuditEvent
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.sources.schemas import WebhookIntakeRequest
from app.modules.sources.service import create_integration_api_key, process_signed_webhook
from app.modules.tenant.context import enforce_tenant_quota, record_tenant_ai_request_usage, resolve_execution_tenant_context
from app.modules.tenant.models import (
    TenantLifecycleEvent,
    TenantPortabilityBundle,
    TenantWorkspace,
)
from tests.auth.pg_test_guard import build_schema_scoped_dsn, validate_test_database_url

pytestmark = pytest.mark.postgres_integration

_API_DIR = Path(__file__).resolve().parents[2]


@contextmanager
def _isolated_pg_schema(tmp_path: Path) -> Iterator[tuple[str, str, Settings]]:
    raw_base = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_base:
        pytest.fail("TEST_DATABASE_URL is required for TENANT-69 PostgreSQL tests.")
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
        source_secret_key="tenant69-unit-secret-key-at-least-32-chars!!",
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
    pw = "TenantSecret#2026"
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


def test_alembic_0040_upgrade_downgrade_roundtrip_and_table_counts(tmp_path: Path) -> None:
    with _isolated_pg_schema(tmp_path) as (scoped_dsn, schema, _settings):
        _run_alembic(scoped_dsn, schema, "upgrade", "20261127_0039")
        eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            tables_0039 = set(inspect(eng).get_table_names(schema=schema))
            assert "alembic_version" in tables_0039
            assert "tenants" not in tables_0039
            count_0039 = len([t for t in tables_0039 if t != "alembic_version"])

            _run_alembic(scoped_dsn, schema, "upgrade", "20261127_0040")
            tables_0040 = set(inspect(eng).get_table_names(schema=schema))
            expected_new = {
                "tenants",
                "tenant_workspaces",
                "tenant_memberships",
                "tenant_user_active_contexts",
                "tenant_quotas",
                "tenant_resource_bindings",
                "tenant_portability_bundles",
                "tenant_lifecycle_events",
            }
            assert expected_new.issubset(tables_0040)
            count_0040 = len([t for t in tables_0040 if t != "alembic_version"])
            assert count_0040 == count_0039 + 8

            _run_alembic(scoped_dsn, schema, "downgrade", "20261127_0039")
            tables_back = set(inspect(eng).get_table_names(schema=schema))
            assert expected_new.isdisjoint(tables_back)
            assert len([t for t in tables_back if t != "alembic_version"]) == count_0039

            _run_alembic(scoped_dsn, schema, "upgrade", "head")
        finally:
            eng.dispose()


def test_tenant_onboarding_switch_and_fail_closed_anti_spoofing(tmp_path: Path) -> None:
    with _isolated_pg_schema(tmp_path) as (scoped_dsn, schema, test_settings):
        _run_alembic(scoped_dsn, schema, "upgrade", "head")
        with TestClient(app) as client:
            admin_id, admin_hdr = _seed_user_and_login(
                client,
                settings=test_settings,
                username="admin_t69",
                role="admin",
                display_name="Quản trị hệ thống",
            )
            mgr_id, mgr_hdr = _seed_user_and_login(
                client,
                settings=test_settings,
                username="mgr_b_t69",
                role="manager",
                display_name="Quản lý chi nhánh",
            )
            viewer_id, viewer_hdr = _seed_user_and_login(
                client,
                settings=test_settings,
                username="viewer_t69",
                role="viewer",
                display_name="Người xem báo cáo",
            )
            assert admin_id > 0 and mgr_id > 0 and viewer_id > 0

            # Initial context lazily resolves to default_retail without mutating historical business data.
            ctx0 = client.get("/api/v1/tenant/context", headers=admin_hdr)
            assert ctx0.status_code == 200, ctx0.text
            body0 = ctx0.json()
            ten_a_id = body0["active_tenant"]["tenant_id"]
            ws_a_id = body0["active_workspace"]["workspace_id"]
            assert body0["active_tenant"]["tenant_code"] == "default_retail"
            assert body0["active_workspace"]["workspace_code"] == "main"
            assert body0["context_epoch"] == 1

            # Admin onboards Tenant B reusing bound_source_namespace="default_retail" to prove namespace != security boundary!
            create_b = client.post(
                "/api/v1/tenant/admin/tenants",
                headers=admin_hdr,
                json={
                    "tenant_code": "acme_north",
                    "tenant_name": "Công ty Bán lẻ Phía Bắc",
                    "tier": "PRO",
                    "retention_days": 180,
                    "initial_workspace_name": "Không gian Vận hành Bắc",
                    "initial_source_namespace": "default_retail",
                },
            )
            assert create_b.status_code == 201, create_b.text
            b_ctx = create_b.json()
            ten_b_id = b_ctx["active_tenant"]["tenant_id"]
            ws_b1_id = b_ctx["active_workspace"]["workspace_id"]
            assert ten_b_id != ten_a_id
            assert b_ctx["active_tenant"]["tenant_code"] == "acme_north"

            # Create a second workspace under Tenant B.
            ws_b2 = client.post(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}/workspaces",
                headers=admin_hdr,
                json={
                    "workspace_code": "sandbox_north",
                    "workspace_name": "Không gian Thử nghiệm",
                    "workspace_type": "SANDBOX",
                    "bound_source_namespace": "default_retail",
                },
            )
            assert ws_b2.status_code == 201, ws_b2.text
            ws_b2_id = ws_b2.json()["workspace_id"]

            # Switching back to Tenant A increments context_epoch.
            sw_a = client.post(
                "/api/v1/tenant/context/switch",
                headers=admin_hdr,
                json={"tenant_id": ten_a_id, "workspace_id": ws_a_id},
            )
            assert sw_a.status_code == 200
            assert sw_a.json()["active_tenant"]["tenant_id"] == ten_a_id
            assert sw_a.json()["context_epoch"] > b_ctx["context_epoch"]

            # Fail-closed anti-spoofing: mgr_b is NOT a member of Tenant B.
            spoof_hdr = {**mgr_hdr, "X-Tenant-ID": ten_b_id}
            res_spoof_hdr = client.get("/api/v1/tenant/context", headers=spoof_hdr)
            assert res_spoof_hdr.status_code == 403
            assert res_spoof_hdr.json()["error_code"] == "TENANT_CROSS_ACCESS_DENIED"

            # Query param ?tenant_id= spoofing ALSO rejected fail-closed!
            res_spoof_qp = client.get(
                f"/api/v1/sources?tenant_id={ten_b_id}",
                headers=mgr_hdr,
            )
            assert res_spoof_qp.status_code == 403
            assert res_spoof_qp.json()["error_code"] == "TENANT_CROSS_ACCESS_DENIED"

            # Cross-tenant workspace mismatch rejected fail-closed!
            res_ws_mismatch = client.get(
                "/api/v1/tenant/context",
                headers={**admin_hdr, "X-Tenant-ID": ten_a_id, "X-Workspace-ID": ws_b2_id},
            )
            assert res_ws_mismatch.status_code == 403
            assert res_ws_mismatch.json()["error_code"] == "TENANT_WORKSPACE_MISMATCH"

            # Non-existent tenant header returns 404.
            res_missing = client.get(
                "/api/v1/tenant/context",
                headers={**admin_hdr, "X-Tenant-ID": "ten_not_exists_999"},
            )
            assert res_missing.status_code == 404

            # Verify spoof attempts recorded in tenant lifecycle & central audit logs.
            with session_scope(test_settings) as s:
                spoof_events = list(
                    s.scalars(
                        select(TenantLifecycleEvent).where(
                            TenantLifecycleEvent.action_type == "CROSS_TENANT_SPOOF_BLOCKED"
                        )
                    )
                )
                assert len(spoof_events) >= 3
                audit_spoofs = list(
                    s.scalars(
                        select(CentralAuditEvent).where(
                            CentralAuditEvent.event_action == "CROSS_TENANT_SPOOF_BLOCKED"
                        )
                    )
                )
                assert len(audit_spoofs) >= 3

            # Protecting last active TENANT_OWNER from demotion/removal.
            demote_res = client.post(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}/memberships",
                headers=admin_hdr,
                json={
                    "user_id": admin_id,
                    "tenant_role": "MEMBER",
                    "can_export_portability": False,
                    "can_cross_org_aggregate": False,
                    "is_active": False,
                },
            )
            assert demote_res.status_code == 409
            assert demote_res.json()["error_code"] == "LAST_TENANT_OWNER_PROTECTED"

            # Viewer cannot open tenant admin workspace.
            viewer_adm = client.get("/api/v1/tenant/admin/workspace", headers=viewer_hdr)
            assert viewer_adm.status_code == 403

            # Suspending Tenant B blocks operational access under Tenant B until reactivated.
            susp_res = client.patch(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}",
                headers=admin_hdr,
                json={"status": "SUSPENDED"},
            )
            assert susp_res.status_code == 200
            assert susp_res.json()["status"] == "SUSPENDED"

            blocked_susp = client.get(
                "/api/v1/sources",
                headers={**admin_hdr, "X-Tenant-ID": ten_b_id},
            )
            assert blocked_susp.status_code == 403
            assert blocked_susp.json()["error_code"] == "TENANT_SUSPENDED"

            react_res = client.patch(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}",
                headers=admin_hdr,
                json={"status": "ACTIVE"},
            )
            assert react_res.status_code == 200
            assert react_res.json()["status"] == "ACTIVE"

            # Switch to Tenant B / Workspace B1 succeeds again.
            sw_b = client.post(
                "/api/v1/tenant/context/switch",
                headers=admin_hdr,
                json={"tenant_id": ten_b_id, "workspace_id": ws_b1_id},
            )
            assert sw_b.status_code == 200


def test_cross_tenant_isolation_sources_webhook_jobs_knowledge_ai_and_quotas(tmp_path: Path) -> None:
    with _isolated_pg_schema(tmp_path) as (scoped_dsn, schema, test_settings):
        _run_alembic(scoped_dsn, schema, "upgrade", "head")
        with TestClient(app) as client:
            admin_id, admin_hdr = _seed_user_and_login(
                client,
                settings=test_settings,
                username="owner_iso",
                role="admin",
                display_name="Chủ sở hữu đa tổ chức",
            )
            ctx_a = client.get("/api/v1/tenant/context", headers=admin_hdr).json()
            ten_a_id = ctx_a["active_tenant"]["tenant_id"]

            # Create webhook source + integration key under Tenant A (default_retail).
            src_a_res = client.post(
                "/api/v1/sources",
                headers=admin_hdr,
                json={
                    "name": "Webhook Alpha Store",
                    "connector_type": "WEBHOOK_INTAKE",
                    "secret_value": "alpha-hmac-secret-987654321",
                },
            )
            assert src_a_res.status_code == 201, src_a_res.text
            src_a_id = src_a_res.json()["source_id"]

            admin_pub = AuthUserPublic(
                id=admin_id,
                username="owner_iso",
                display_name="Chủ sở hữu đa tổ chức",
                is_admin=True,
                role="admin",
                permissions=ROLE_PERMISSIONS["admin"],
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            with session_scope(test_settings) as s:
                key_a = create_integration_api_key(
                    s,
                    settings=test_settings,
                    current_user=admin_pub,
                    payload=_make_api_key_payload("Alpha Key"),
                )

            # Enqueue job under Tenant A.
            job_a_res = client.post(
                "/api/v1/jobs",
                headers=admin_hdr,
                json={
                    "job_type": "REPORT_SNAPSHOT",
                    "report_type": "daily_revenue",
                    "idempotency_key": "shared-idemp-key-tenant-a",
                },
            )
            assert job_a_res.status_code == 201, job_a_res.text
            job_a_id = job_a_res.json()["job_id"]

            # Upload private knowledge doc under Tenant A.
            doc_a_res = client.post(
                "/api/v1/knowledge/documents",
                headers=admin_hdr,
                json={
                    "doc_code": "DOC-ALPHA-ONLY",
                    "title_vi": "Quy trình mật của Alpha",
                    "summary_vi": "Chính sách nội bộ Alpha",
                    "doc_type": "BRANCH_SOP",
                    "origin_channel": "LIBRARY_UPLOAD",
                    "trust_tier": "INTERNAL_OPERATIONAL_DOC",
                    "acl_mode": "ALL_USERS",
                    "content_text": "Tu khoa bi mat chi thuoc Alpha: ZEBRA_ALPHA_9912.",
                },
            )
            assert doc_a_res.status_code == 201, doc_a_res.text
            doc_a_id = doc_a_res.json()["document"]["document_id"]

            # Onboard Tenant B (also using default_retail namespace!) and verify ZERO leakage across ALL modules!
            create_b = client.post(
                "/api/v1/tenant/admin/tenants",
                headers=admin_hdr,
                json={
                    "tenant_code": "beta_group",
                    "tenant_name": "Tập đoàn Beta",
                    "tier": "FREE",
                    "initial_source_namespace": "default_retail",
                },
            )
            assert create_b.status_code == 201, create_b.text
            ten_b_id = create_b.json()["active_tenant"]["tenant_id"]

            # 1) Sources isolation under Tenant B
            list_b_src = client.get("/api/v1/sources", headers=admin_hdr)
            assert list_b_src.status_code == 200
            assert all(item["source_id"] != src_a_id for item in list_b_src.json()["items"])

            upd_cross = client.patch(
                f"/api/v1/sources/{src_a_id}",
                headers=admin_hdr,
                json={"name": "Hijack Alpha"},
            )
            assert upd_cross.status_code == 403
            assert upd_cross.json()["error_code"] == "TENANT_CROSS_ACCESS_DENIED"

            # Create Tenant B webhook source; push signed webhook using Tenant A API key -> must block HTTP 403!
            src_b_res = client.post(
                "/api/v1/sources",
                headers=admin_hdr,
                json={
                    "name": "Webhook Beta Store",
                    "connector_type": "WEBHOOK_INTAKE",
                    "secret_value": "beta-hmac-secret-123456789",
                },
            )
            assert src_b_res.status_code == 201
            src_b_id = src_b_res.json()["source_id"]

            wh_body = json.dumps(
                {
                    "event_type": "sales.order.created",
                    "rows": [
                        {
                            "order_id": "WH-CROSS-1",
                            "order_date": "2026-10-05",
                            "product_id": "SKU-1",
                            "product_name": "Sp",
                            "quantity": 1,
                            "unit_price": 10000,
                        }
                    ],
                }
            ).encode("utf-8")
            ts_str = str(int(datetime.now(timezone.utc).timestamp()))
            sig = hmac.new(
                b"beta-hmac-secret-123456789",
                f"{ts_str}.".encode("utf-8") + wh_body,
                hashlib.sha256,
            ).hexdigest()
            with session_scope(test_settings) as s:
                from app.core.errors import TenantAccessDeniedError

                with pytest.raises(TenantAccessDeniedError):
                    process_signed_webhook(
                        s,
                        settings=test_settings,
                        source_public_id=src_b_id,
                        delivery_id="deliv-cross-1",
                        timestamp_header=ts_str,
                        signature_header=f"sha256={sig}",
                        integration_key_header=key_a.plaintext_key,
                        raw_body=wh_body,
                        payload=WebhookIntakeRequest.model_validate_json(wh_body),
                    )

            # 2) Jobs isolation under Tenant B
            jobs_b = client.get("/api/v1/jobs", headers=admin_hdr)
            assert jobs_b.status_code == 200
            assert all(t["task_id"] != job_a_id for t in jobs_b.json()["tasks"])

            cancel_cross = client.post(f"/api/v1/jobs/{job_a_id}/cancel", headers=admin_hdr)
            assert cancel_cross.status_code == 403
            assert cancel_cross.json()["error_code"] == "TENANT_CROSS_ACCESS_DENIED"

            # Reusing Tenant A idempotency_key from Tenant B fails closed (never leaks Tenant A's job!).
            idemp_cross = client.post(
                "/api/v1/jobs",
                headers=admin_hdr,
                json={
                    "job_type": "REPORT_SNAPSHOT",
                    "report_type": "daily_revenue",
                    "idempotency_key": "shared-idemp-key-tenant-a",
                },
            )
            assert idemp_cross.status_code == 403

            # 3) Knowledge / RAG isolation under Tenant B
            k_ws_b = client.get("/api/v1/knowledge/workspace", headers=admin_hdr)
            assert k_ws_b.status_code == 200
            assert all(d["document_id"] != doc_a_id for d in k_ws_b.json()["documents"])

            k_search_b = client.post(
                "/api/v1/knowledge/search",
                headers=admin_hdr,
                json={"query": "ZEBRA_ALPHA_9912", "strategy": "HYBRID", "top_k": 5},
            )
            assert k_search_b.status_code == 200
            assert all(r["document_id"] != doc_a_id for r in k_search_b.json()["results"])

            k_detail_cross = client.get(f"/api/v1/knowledge/documents/{doc_a_id}", headers=admin_hdr)
            assert k_detail_cross.status_code == 403
            assert k_detail_cross.json()["error_code"] == "TENANT_CROSS_ACCESS_DENIED"

            k_del_cross = client.delete(f"/api/v1/knowledge/documents/{doc_a_id}", headers=admin_hdr)
            assert k_del_cross.status_code == 403

            # 4) AI response cache key cryptographic tenant isolation
            key_t1 = build_scoped_cache_key(
                source_namespace="default_retail",
                surface="CONVERSATIONAL_BI",
                owner_user_id=admin_id,
                permissions_hash="perm",
                location_scope_hash="loc",
                prompt_version_id=1,
                model_name="gemini-2.5-flash",
                snapshot_id="snap_1",
                source_fingerprint="fp_1",
                active_suite_id="suite_1",
                normalized_question="doanh thu hom qua",
                canonical_scope_json="{}",
                tenant_context_key=f"{ten_a_id}:wsp_1",
            )
            key_t2 = build_scoped_cache_key(
                source_namespace="default_retail",
                surface="CONVERSATIONAL_BI",
                owner_user_id=admin_id,
                permissions_hash="perm",
                location_scope_hash="loc",
                prompt_version_id=1,
                model_name="gemini-2.5-flash",
                snapshot_id="snap_1",
                source_fingerprint="fp_1",
                active_suite_id="suite_1",
                normalized_question="doanh thu hom qua",
                canonical_scope_json="{}",
                tenant_context_key=f"{ten_b_id}:wsp_1",
            )
            assert key_t1 != key_t2

            # 5) Enforced Quotas -> HTTP 429 TENANT_QUOTA_EXCEEDED
            q_upd = client.put(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}/quotas",
                headers=admin_hdr,
                json={
                    "max_workspaces": 1,
                    "max_users": 5,
                    "max_locations": 5,
                    "max_data_sources": 1,
                    "max_knowledge_docs": 1,
                    "max_ai_requests_per_day": 1,
                    "max_jobs_per_day": 1,
                    "enforce_quotas": True,
                },
            )
            assert q_upd.status_code == 200

            # Workspace quota exceeded (already 1 default workspace)
            ws_over = client.post(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}/workspaces",
                headers=admin_hdr,
                json={"workspace_code": "wsp_over", "workspace_name": "Vuot han muc"},
            )
            assert ws_over.status_code == 429
            assert ws_over.json()["error_code"] == "TENANT_QUOTA_EXCEEDED"

            # Source quota exceeded (already 1 source in Tenant B)
            src_over = client.post(
                "/api/v1/sources",
                headers=admin_hdr,
                json={"name": "Beta Source Over", "connector_type": "MANUAL_FILE"},
            )
            assert src_over.status_code == 429
            assert src_over.json()["error_code"] == "TENANT_QUOTA_EXCEEDED"

            # Knowledge doc quota exceeded after 1 uploaded doc in Tenant B
            doc_b1 = client.post(
                "/api/v1/knowledge/documents",
                headers=admin_hdr,
                json={
                    "doc_code": "DOC-BETA-1",
                    "title_vi": "Tài liệu Beta 1",
                    "doc_type": "BRANCH_SOP",
                    "origin_channel": "LIBRARY_UPLOAD",
                    "trust_tier": "INTERNAL_OPERATIONAL_DOC",
                    "acl_mode": "ALL_USERS",
                    "content_text": "Noi dung thu nhat cua Beta.",
                },
            )
            assert doc_b1.status_code == 201
            doc_over = client.post(
                "/api/v1/knowledge/documents",
                headers=admin_hdr,
                json={
                    "doc_code": "DOC-BETA-2",
                    "title_vi": "Tài liệu Beta 2 vượt hạn mức",
                    "doc_type": "BRANCH_SOP",
                    "origin_channel": "LIBRARY_UPLOAD",
                    "trust_tier": "INTERNAL_OPERATIONAL_DOC",
                    "acl_mode": "ALL_USERS",
                    "content_text": "Noi dung thu hai cua Beta.",
                },
            )
            assert doc_over.status_code == 429

            # Job quota exceeded after 1 job in Tenant B
            job_b1 = client.post(
                "/api/v1/jobs",
                headers=admin_hdr,
                json={"job_type": "REPORT_SNAPSHOT", "report_type": "daily_revenue"},
            )
            assert job_b1.status_code == 201
            job_over = client.post(
                "/api/v1/jobs",
                headers=admin_hdr,
                json={"job_type": "REPORT_SNAPSHOT", "report_type": "daily_revenue"},
            )
            assert job_over.status_code == 429

            # AI request quota exceeded after 1 recorded turn in Tenant B
            with session_scope(test_settings) as s:
                t_ctx = resolve_execution_tenant_context(s, settings=test_settings, current_user=admin_pub)
                record_tenant_ai_request_usage(s, tenant_ctx=t_ctx, trace_id="aireq_b1", source_namespace="default_retail")
                s.commit()
                with pytest.raises(TenantQuotaExceededError):
                    enforce_tenant_quota(s, tenant_ctx=t_ctx, resource_kind="ai_request")


def test_portability_secret_free_retention_and_cross_org_summary(tmp_path: Path) -> None:
    with _isolated_pg_schema(tmp_path) as (scoped_dsn, schema, test_settings):
        _run_alembic(scoped_dsn, schema, "upgrade", "head")
        with TestClient(app) as client:
            admin_id, admin_hdr = _seed_user_and_login(
                client,
                settings=test_settings,
                username="admin_port",
                role="admin",
                display_name="Quản trị xuất dữ liệu",
            )
            mgr_id, mgr_hdr = _seed_user_and_login(
                client,
                settings=test_settings,
                username="mgr_cross",
                role="manager",
                display_name="Quản lý kiểm tra liên tổ chức",
            )
            ctx_a = client.get("/api/v1/tenant/context", headers=admin_hdr).json()
            ten_a_id = ctx_a["active_tenant"]["tenant_id"]

            # Onboard Tenant B with retention=30 days and active source containing a secret.
            create_b = client.post(
                "/api/v1/tenant/admin/tenants",
                headers=admin_hdr,
                json={
                    "tenant_code": "gamma_south",
                    "tenant_name": "Công ty Bán lẻ Miền Nam",
                    "tier": "ENTERPRISE",
                    "retention_days": 30,
                },
            )
            assert create_b.status_code == 201
            ten_b_id = create_b.json()["active_tenant"]["tenant_id"]

            src_res = client.post(
                "/api/v1/sources",
                headers=admin_hdr,
                json={
                    "name": "Gamma Secret Webhook",
                    "connector_type": "WEBHOOK_INTAKE",
                    "secret_value": "ULTRA-TOP-SECRET-VALUE-XYZ999",
                },
            )
            assert src_res.status_code == 201

            # Generate portability bundle for Tenant B and verify ZIP SHA-256 + zero secrets.
            exp_res = client.post(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}/export-portability",
                headers=admin_hdr,
                json={"bundle_type": "TENANT_PORTABILITY_EXPORT"},
            )
            assert exp_res.status_code == 201, exp_res.text
            bundle_item = exp_res.json()
            bundle_id = bundle_item["bundle_id"]
            assert bundle_item["redacted_secrets_excluded"] is True

            dl_res = client.get(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}/portability/{bundle_id}/download",
                headers=admin_hdr,
            )
            assert dl_res.status_code == 200
            assert hashlib.sha256(dl_res.content).hexdigest() == bundle_item["manifest_sha256"]
            assert dl_res.headers.get("x-content-sha256") == bundle_item["manifest_sha256"]

            with zipfile.ZipFile(io.BytesIO(dl_res.content), mode="r") as zf:
                names = set(zf.namelist())
                assert {"manifest.json", "tenant_portability.json"}.issubset(names)
                port_text = zf.read("tenant_portability.json").decode("utf-8")
                assert "ULTRA-TOP-SECRET-VALUE-XYZ999" not in port_text
                assert "password_hash" not in port_text.lower()
                assert "totp_secret" not in port_text.lower()
                port_json = json.loads(port_text)
                assert port_json["tenant"]["tenant_id"] == ten_b_id
                assert port_json["redacted_secrets_excluded"] is True

            # Cross-tenant portability bundle download must be blocked with 403!
            cross_dl = client.get(
                f"/api/v1/tenant/admin/tenants/{ten_a_id}/portability/{bundle_id}/download",
                headers=admin_hdr,
            )
            assert cross_dl.status_code == 403
            assert cross_dl.json()["error_code"] == "TENANT_CROSS_ACCESS_DENIED"

            # Retention dry-run & apply: backdate one bundle past retention_days=30; ensure immutable audit preserved!
            with session_scope(test_settings) as s:
                b_row = s.scalar(
                    select(TenantPortabilityBundle).where(
                        TenantPortabilityBundle.public_id == bundle_id
                    )
                )
                assert b_row is not None
                b_row.created_at = datetime.now(timezone.utc) - timedelta(days=45)
                s.commit()

            ret_dry = client.post(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}/retention-run",
                headers=admin_hdr,
                json={"dry_run": True},
            )
            assert ret_dry.status_code == 200
            assert ret_dry.json()["expired_portability_bundles_count"] == 1
            assert ret_dry.json()["immutable_audit_events_preserved"] >= 1

            ret_apply = client.post(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}/retention-run",
                headers=admin_hdr,
                json={"dry_run": False},
            )
            assert ret_apply.status_code == 200
            assert ret_apply.json()["expired_portability_bundles_count"] == 1
            assert ret_apply.json()["immutable_audit_events_preserved"] >= 1

            # Cross-org summary permission gating: mgr_cross initially forbidden (403).
            cross_denied = client.get("/api/v1/tenant/cross-org/summary", headers=mgr_hdr)
            assert cross_denied.status_code == 403
            assert cross_denied.json()["error_code"] == "TENANT_CROSS_ORG_FORBIDDEN"

            # Grant mgr_cross explicit cross_org permission on Tenant B ONLY (not Tenant A!).
            grant_mgr = client.post(
                f"/api/v1/tenant/admin/tenants/{ten_b_id}/memberships",
                headers=admin_hdr,
                json={
                    "user_id": mgr_id,
                    "tenant_role": "CROSS_ORG_AUDITOR",
                    "can_export_portability": False,
                    "can_cross_org_aggregate": True,
                    "is_active": True,
                },
            )
            assert grant_mgr.status_code == 200

            mgr_cross_ok = client.get("/api/v1/tenant/cross-org/summary", headers=mgr_hdr)
            assert mgr_cross_ok.status_code == 200
            agg = mgr_cross_ok.json()
            assert agg["permitted_tenants_count"] == 1
            assert [it["tenant_id"] for it in agg["items"]] == [ten_b_id]

            # Admin (permitted on both A and B) sees both active tenants cleanly.
            adm_cross_ok = client.get("/api/v1/tenant/cross-org/summary", headers=admin_hdr)
            assert adm_cross_ok.status_code == 200
            assert adm_cross_ok.json()["permitted_tenants_count"] == 2
            assert admin_id > 0


def _make_api_key_payload(name: str):
    from app.modules.sources.schemas import CreateIntegrationApiKeyRequest

    return CreateIntegrationApiKeyRequest(name=name, scopes=["sources:webhook_ingest"])
