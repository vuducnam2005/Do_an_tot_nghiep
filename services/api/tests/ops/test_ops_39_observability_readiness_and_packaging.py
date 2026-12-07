"""End-to-end tests for OPS-39: tracing, readiness, RBAC/scope, security scan, load baseline, release repro, and migration 0038."""

from __future__ import annotations

from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import sys
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, text
from sqlalchemy.engine import make_url

from app.core.config import REPO_ROOT, Settings, get_settings
from app.db.session import normalize_postgres_dsn, session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import bootstrap_admin_user, hash_password
from app.modules.ops.telemetry import emit_structured_http_log, evaluate_dependency_readiness

SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))


@contextmanager
def isolated_postgres_schema() -> Iterator[tuple[str, str, str]]:
    raw_base = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_base:
        pytest.skip("TEST_DATABASE_URL not configured")
    norm_base = normalize_postgres_dsn(raw_base)
    schema = f"auth_test_ops_{secrets.token_hex(6)}"
    eng = create_engine(norm_base, poolclass=pool.NullPool, future=True)
    with eng.connect() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))
        conn.commit()
    url_obj = make_url(norm_base)
    q = dict(url_obj.query)
    q["options"] = f"-csearch_path={schema},public"
    scoped_dsn = url_obj.set(query=q).render_as_string(hide_password=False)
    try:
        yield scoped_dsn, schema, norm_base
    finally:
        with eng.connect() as conn:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
            conn.commit()
        eng.dispose()


def _run_alembic_cmd(dsn: str, schema: str, args: list[str]) -> None:
    api_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "migrations"))
    cfg.attributes["database_url"] = dsn
    cfg.attributes["target_schema"] = schema
    cfg.attributes["skip_logging_config"] = True
    if args[0] == "upgrade":
        command.upgrade(cfg, args[1])
    elif args[0] == "downgrade":
        command.downgrade(cfg, args[1])


def _login_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_ops_39_unit_tracing_structured_logs_readiness_and_scripts(tmp_path: Path) -> None:
    """Verify request tracing headers, structured log redaction, /health/ready fail-closed, security scan, load & release repro."""
    from ops_load_baseline import run_load_baseline_probe  # type: ignore[import-not-found]
    from ops_security_scan import run_security_and_dependency_scan  # type: ignore[import-not-found]
    from ops_verify_release import run_release_repro_verification  # type: ignore[import-not-found]

    # 1. Structured HTTP log strips sensitive query strings and formats JSON cleanly
    log_rec = emit_structured_http_log(
        request_id="req_test_0001",
        method="GET",
        path="/api/v1/auth/login?token=supersecret123",
        status_code=200,
        duration_ms=4.2,
    )
    assert log_rec["request_id"] == "req_test_0001"
    assert "supersecret123" not in str(log_rec)

    # 2. /health/ready fails closed (503) when database_url is missing or unreachable
    no_db_settings = Settings(
        api_env="development",
        database_url="",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "qual",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    readiness = evaluate_dependency_readiness(no_db_settings)
    assert readiness.readiness_status == "DEGRADED"
    assert any(c.component == "operational_db" and c.status == "NOT_CONFIGURED" for c in readiness.checks)

    prev = app.dependency_overrides.get(get_settings)
    app.dependency_overrides[get_settings] = lambda: no_db_settings
    try:
        with TestClient(app) as client:
            h_res = client.get("/health", headers={"X-Request-ID": "req_unit_check_123"})
            assert h_res.status_code == 200
            assert h_res.headers.get("X-Request-ID") == "req_unit_check_123"
            assert float(h_res.headers.get("X-Response-Time-Ms", "-1")) >= 0.0
            assert h_res.json()["status"] == "ok"
            assert h_res.json()["readiness_status"] == "DEGRADED"

            r_res = client.get("/health/ready")
            assert r_res.status_code == 503
            assert r_res.json()["readiness_status"] == "DEGRADED"

            # Unauthenticated call to /api/v1/ops/overview returns 401 + X-Contract-Version
            ops_unauth = client.get("/api/v1/ops/overview")
            assert ops_unauth.status_code == 401
            assert ops_unauth.headers.get("X-Contract-Version") == "v1"

            load_res = run_load_baseline_probe(
                app,
                rounds=25,
                routes=("/health", "/openapi.json"),
                trigger_lifespan=False,
            )
            assert load_res["status"] == "PASSED"
            assert load_res["server_5xx_count"] == 0
            assert load_res["latency_p95_ms"] >= 0.0
    finally:
        if prev is None:
            app.dependency_overrides.pop(get_settings, None)
        else:
            app.dependency_overrides[get_settings] = prev

    # 3. Repository security, dependency pin & staging isolation scan passes
    sec_res = run_security_and_dependency_scan(REPO_ROOT)
    assert sec_res["status"] == "PASSED", sec_res
    assert sec_res["secret_findings_count"] == 0
    assert sec_res["ast_findings_count"] == 0
    assert sec_res["dependency_pins_ok"] is True
    assert sec_res["staging_isolation_ok"] is True

    # 4. Clean release reproduction test extracts ZIP without secrets or env leaks
    rel_res = run_release_repro_verification(REPO_ROOT)
    assert rel_res["status"] == "PASSED", rel_res
    assert rel_res["secret_findings_count"] == 0
    assert rel_res["env_leak_files"] == []
    assert rel_res["missing_core_paths"] == []


@pytest.mark.postgres_integration
def test_ops_39_alembic_0038_downgrade_upgrade_and_rbac_end_to_end(tmp_path: Path) -> None:
    """Verify migration 0038 roundtrip, real /health/ready=200 READY, RBAC 403 guards, flush/scan/load/deploy persistence."""
    with isolated_postgres_schema() as (dsn, schema, _norm_base):
        _run_alembic_cmd(dsn, schema, ["upgrade", "head"])

        eng = create_engine(dsn, poolclass=pool.NullPool, future=True)
        try:
            tables = set(inspect(eng).get_table_names(schema=schema))
            for t in ("ops_telemetry_rollups", "ops_deployment_events", "ops_verification_runs"):
                assert t in tables

            _run_alembic_cmd(dsn, schema, ["downgrade", "20261127_0037"])
            tables_after = set(inspect(eng).get_table_names(schema=schema))
            assert "ops_telemetry_rollups" not in tables_after
            assert "central_audit_events" in tables_after

            _run_alembic_cmd(dsn, schema, ["upgrade", "head"])
        finally:
            eng.dispose()

        lake_dir = tmp_path / "lake"
        meta_dir = tmp_path / "meta"
        qual_dir = tmp_path / "qual"
        mod_dir = tmp_path / "models"
        for d in (lake_dir, meta_dir, qual_dir, mod_dir):
            d.mkdir(parents=True, exist_ok=True)
        (tmp_path / "demo_sales.csv").write_text(
            "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel\n"
            "O1,2026-10-01,P1,Sp1,Cat1,1,10000,Store\n",
            encoding="utf-8",
        )

        settings = Settings(
            database_url=dsn,
            data_source_path=tmp_path / "demo_sales.csv",
            lakehouse_dir=lake_dir,
            metadata_dir=meta_dir,
            quality_dir=qual_dir,
            forecast_models_dir=mod_dir,
            analytics_source_mode="auto",
            sales_default_namespace="ops_e2e_ns",
            source_secret_key="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
        )

        with session_scope(settings) as session:
            admin, _ = bootstrap_admin_user(session, username="ops_admin", password="OpsAdminPass#2026!")
            admin.must_change_password = False

            mgr = AuthUser(
                username="ops_mgr",
                display_name="Quản lý Ops",
                password_hash=hash_password("OpsManagerPass#2026!"),
                is_active=True,
                is_admin=False,
                role="manager",
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            analyst = AuthUser(
                username="ops_analyst",
                display_name="Phân tích Ops",
                password_hash=hash_password("OpsAnalystPass#2026!"),
                is_active=True,
                is_admin=False,
                role="analyst",
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            viewer = AuthUser(
                username="ops_viewer",
                display_name="Người xem Ops",
                password_hash=hash_password("OpsViewerPass#2026!"),
                is_active=True,
                is_admin=False,
                role="viewer",
                location_access_mode="SCOPED",
                must_change_password=False,
            )
            session.add_all([mgr, analyst, viewer])
            session.commit()

        prev = app.dependency_overrides.get(get_settings)
        app.dependency_overrides[get_settings] = lambda: settings
        try:
            with TestClient(app) as client:
                # 1. Dependency-aware /health/ready returns 200 with real DB & schema probe healthy
                ready_res = client.get("/health/ready")
                assert ready_res.status_code == 200, ready_res.text
                ready_body = ready_res.json()
                assert ready_body["status"] == "ok"
                assert any(
                    c["component"] == "operational_db" and c["status"] == "HEALTHY"
                    for c in ready_body["checks"]
                )
                assert any(
                    c["component"] == "schema_alignment" and c["status"] == "HEALTHY"
                    for c in ready_body["checks"]
                )

                admin_h = _login_headers(client, "ops_admin", "OpsAdminPass#2026!")
                mgr_h = _login_headers(client, "ops_mgr", "OpsManagerPass#2026!")
                analyst_h = _login_headers(client, "ops_analyst", "OpsAnalystPass#2026!")
                viewer_h = _login_headers(client, "ops_viewer", "OpsViewerPass#2026!")

                # 2. Viewer and Analyst are strictly forbidden from ALL /api/v1/ops/* routes
                for hdrs in (viewer_h, analyst_h):
                    assert client.get("/api/v1/ops/overview-summary", headers=hdrs).status_code == 403
                    assert client.get("/api/v1/ops/overview", headers=hdrs).status_code == 403
                    assert client.get("/api/v1/ops/readiness", headers=hdrs).status_code == 403
                    assert client.post("/api/v1/ops/verify/security-scan", headers=hdrs).status_code == 403
                    assert client.post("/api/v1/ops/deployments", json={}, headers=hdrs).status_code == 403

                # 3. Manager has read-only ops:view without ops:manage -> 403 on write/verify/deploy triggers
                mgr_ov = client.get("/api/v1/ops/overview", headers=mgr_h)
                assert mgr_ov.status_code == 200
                assert mgr_ov.json()["can_manage_ops"] is False
                assert client.post("/api/v1/ops/verify/security-scan", headers=mgr_h).status_code == 403
                assert client.post("/api/v1/ops/verify/load-baseline", json={"rounds": 15}, headers=mgr_h).status_code == 403
                assert client.post("/api/v1/ops/verify/release-repro", headers=mgr_h).status_code == 403

                # 4. Admin runs real security scan, load baseline, release repro, telemetry flush & deploy event
                sec_res = client.post("/api/v1/ops/verify/security-scan", headers=admin_h)
                assert sec_res.status_code == 201, sec_res.text
                assert sec_res.json()["status"] == "PASSED"
                assert sec_res.json()["summary"]["secret_findings_count"] == 0

                load_res = client.post("/api/v1/ops/verify/load-baseline", json={"rounds": 18}, headers=admin_h)
                assert load_res.status_code == 201, load_res.text
                assert load_res.json()["status"] == "PASSED"
                assert load_res.json()["summary"]["server_5xx_count"] == 0

                rel_res = client.post("/api/v1/ops/verify/release-repro", headers=admin_h)
                assert rel_res.status_code == 201, rel_res.text
                assert rel_res.json()["status"] == "PASSED"
                zip_sha = rel_res.json()["artifact_sha256"]
                assert isinstance(zip_sha, str) and len(zip_sha) == 64

                fl_res = client.post("/api/v1/ops/telemetry/flush", headers=admin_h)
                assert fl_res.status_code == 201, fl_res.text
                assert fl_res.json()["request_count"] > 0

                dep_res = client.post(
                    "/api/v1/ops/deployments",
                    json={
                        "environment_name": "staging",
                        "release_version": "0.2.0-ops39",
                        "git_revision": "local-worktree",
                        "event_type": "STAGING_PREFLIGHT",
                        "status": "VERIFIED",
                        "target_ref": "infra/compose.staging.yml",
                        "artifact_sha256": zip_sha,
                        "notes_vi": "Đã xác nhận cấu hình staging tách cổng và không lộ bí mật.",
                    },
                    headers=admin_h,
                )
                assert dep_res.status_code == 201, dep_res.text
                assert dep_res.json()["is_live_cloud_deploy"] is False

                ov_final = client.get("/api/v1/ops/overview", headers=admin_h)
                assert ov_final.status_code == 200
                body = ov_final.json()
                assert body["can_manage_ops"] is True
                assert body["compat_contract"]["staging_isolation_verified"] is True
                assert len(body["recent_deployments"]) >= 1
                assert len(body["recent_verifications"]) >= 3
                assert len(body["recent_rollups"]) >= 1

                sum_res = client.get("/api/v1/ops/overview-summary", headers=admin_h)
                assert sum_res.status_code == 200
                assert sum_res.json()["latest_security_scan_status"] == "PASSED"
                assert sum_res.json()["latest_load_status"] == "PASSED"
                assert sum_res.json()["latest_deploy_event_type"] == "STAGING_PREFLIGHT"
        finally:
            if prev is None:
                app.dependency_overrides.pop(get_settings, None)
            else:
                app.dependency_overrides[get_settings] = prev
