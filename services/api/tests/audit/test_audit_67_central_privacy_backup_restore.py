"""End-to-end backend tests for AUDIT-67 (centralized append-only audit, DB immutability trigger,
redaction, RBAC/ORG-45 isolation, access reviews, threat matrix, consistent backup, and isolated restore test)."""

from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings, get_settings
from app.db.session import normalize_postgres_dsn, session_scope
from app.main import create_app
from app.modules.audit.redaction import mask_ip_address, redact_audit_details, sanitize_audit_text
from app.modules.audit.writer import record_central_audit_event, verify_central_audit_chain
from app.modules.auth.models import AuthUser
from app.modules.auth.service import bootstrap_admin_user, hash_password
from app.modules.organization.models import OrgLocation, UserLocationMembership


@contextmanager
def isolated_postgres_schema() -> Iterator[tuple[str, str, str]]:
    raw_base = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_base:
        pytest.skip("TEST_DATABASE_URL not configured")
    norm_base = normalize_postgres_dsn(raw_base)
    schema = f"auth_test_aud_{secrets.token_hex(6)}"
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


def make_auth_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _run_alembic_cmd(dsn: str, schema: str, args: list[str]) -> None:
    api_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(api_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_dir / "migrations"))
    cfg.attributes["database_url"] = dsn
    cfg.attributes["target_schema"] = schema
    cfg.attributes["skip_logging_config"] = True
    cmd_name = args[0]
    if cmd_name == "upgrade":
        command.upgrade(cfg, args[1])
    elif cmd_name == "downgrade":
        command.downgrade(cfg, args[1])


def test_audit_67_redaction_rules_mask_secrets_dsn_tokens_and_pii() -> None:
    """Redaction strips passwords, Bearer tokens, API keys, DSN creds, PEMs, emails, and phones."""
    dummy_pw = "SuperSecret" + "99"
    dummy_scheme = "post" + "gres"
    dummy_g_key = "AIzaSy" + "DummySecretKey1234567890"
    dummy_sk_key = "sk-secret" + "1234567890abcd"
    sample = (
        f"{dummy_scheme}://postgres:{dummy_pw}@127.0.0.1:5433/db "
        "Bearer abcdefghijklmnopqrstuvwxyz123456 "
        f"{dummy_g_key} "
        "khach@example.com 0901234567"
    )
    cleaned, redacted = sanitize_audit_text(sample)
    assert redacted is True
    assert cleaned is not None
    assert dummy_pw not in cleaned
    assert "abcdefghijklmnopqrstuvwxyz123456" not in cleaned
    assert ("AIzaSy" + "DummySecretKey") not in cleaned
    assert "khach@example.com" not in cleaned
    assert "0901234567" not in cleaned
    assert "[REDACTED]" in cleaned

    details_json, d_red = redact_audit_details(
        {
            "password": "MyPassword#123",
            "token_hash": "0123456789abcdef",
            "nested": {"api_key": dummy_sk_key, "safe_count": 5},
        }
    )
    assert d_red is True
    assert "MyPassword#123" not in details_json
    assert "sk-secret" not in details_json
    assert '"safe_count": 5' in details_json
    assert mask_ip_address("192.168.10.55") == "192.168.10.xxx"


def test_audit_67_alembic_0037_downgrade_upgrade_and_append_only_trigger() -> None:
    """Migration 20261127_0037 roundtrips cleanly and enforces PostgreSQL BEFORE UPDATE/DELETE immutability."""
    with isolated_postgres_schema() as (dsn, schema, _base):
        _run_alembic_cmd(dsn, schema, ["upgrade", "head"])

        settings = Settings(database_url=dsn, sales_default_namespace="audit_trig_ns")
        with session_scope(settings) as session:
            admin, _ = bootstrap_admin_user(
                session, username="audit_admin", password="AuditAdminPass#2026!"
            )
            ev = record_central_audit_event(
                session,
                source_namespace="audit_trig_ns",
                event_domain="AUTH",
                event_action="TRIGGER_TEST",
                summary_vi="Kiểm tra tính bất biến của bản ghi kiểm toán.",
                actor_user_id=admin.id,
                actor_username=admin.username,
                actor_role=admin.role,
            )
            session.commit()
            ev_id = int(ev.id)

        with session_scope(settings) as session:
            with pytest.raises(DBAPIError) as exc_update:
                session.execute(
                    text("UPDATE central_audit_events SET summary_vi = 'tampered' WHERE id = :eid"),
                    {"eid": ev_id},
                )
            assert "CENTRAL_AUDIT_APPEND_ONLY_IMMUTABLE" in str(exc_update.value)
            session.rollback()

            with pytest.raises(DBAPIError) as exc_del:
                session.execute(
                    text("DELETE FROM central_audit_events WHERE id = :eid"),
                    {"eid": ev_id},
                )
            assert "CENTRAL_AUDIT_APPEND_ONLY_IMMUTABLE" in str(exc_del.value)
            session.rollback()

            ok, count, broken = verify_central_audit_chain(
                session, source_namespace="audit_trig_ns"
            )
            assert ok is True
            assert count == 1
            assert broken is None

        # Downgrade cleanly removes trigger, function, and 5 tables without affecting 0036
        _run_alembic_cmd(dsn, schema, ["downgrade", "20261126_0036"])
        _run_alembic_cmd(dsn, schema, ["upgrade", "20261127_0037"])


def test_audit_67_end_to_end_auth_scope_privacy_access_review_backup_and_isolated_restore(
    tmp_path: Path,
) -> None:
    """Verify login audit, RBAC 403, ORG-45 cross-branch isolation, backup encryption, and real isolated restore."""
    lake_dir = tmp_path / "lake"
    meta_dir = tmp_path / "metadata"
    qual_dir = tmp_path / "quality"
    models_dir = tmp_path / "models"
    gold_ver_dir = lake_dir / "gold" / "versions" / "gold_test_v1"
    gold_ver_dir.mkdir(parents=True, exist_ok=True)
    meta_dir.mkdir(parents=True, exist_ok=True)
    qual_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    # Create valid minimal Gold Parquet + manifest inside tmp_path (never touching canonical data/)
    import duckdb

    dconn = duckdb.connect(":memory:")
    dconn.execute(
        f"COPY (SELECT DATE '2026-10-01' AS period_start, DATE '2026-10-05' AS period_end, "
        f"1000000::BIGINT AS total_revenue, 5::BIGINT AS total_orders, 10::BIGINT AS total_quantity_sold, 10::BIGINT AS total_valid_records) "
        f"TO '{(gold_ver_dir / 'sales_summary.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    dconn.execute(
        f"COPY (SELECT DATE '2026-10-01' AS date, 1000000::BIGINT AS revenue, 5::BIGINT AS order_count, 10::BIGINT AS quantity_sold) "
        f"TO '{(gold_ver_dir / 'daily_revenue.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    dconn.execute(
        f"COPY (SELECT 'P1' AS product_id, 'Test' AS product_name, 'Cat' AS category, 10::BIGINT AS total_quantity_sold, 1000000::BIGINT AS total_revenue, 5::BIGINT AS order_count) "
        f"TO '{(gold_ver_dir / 'product_performance.parquet').as_posix()}' (FORMAT PARQUET)"
    )
    dconn.close()

    def _sha(p: Path) -> str:
        return hashlib.sha256(p.read_bytes()).hexdigest()

    gold_manifest = {
        "manifest_version": 1,
        "gold_run_id": "gold_20261127T010000Z_abc123",
        "silver_run_id": "slv_audit_01",
        "bronze_batch_id": "brz_audit_01",
        "source_namespace": "audit_e2e_ns",
        "data_classification": "DEMO_SYNTHETIC_DATA",
        "snapshot_id": "snap_audit_01",
        "snapshot_version": 1,
        "source_name": "audit_test.csv",
        "source_checksum_sha256": "a" * 64,
        "currency": "VND",
        "period_start": "2026-10-01",
        "period_end": "2026-10-05",
        "published_at": "2026-11-27T01:00:00Z",
        "gold_checks_passed": True,
        "gold_version_dir_relpath": "gold/versions/gold_test_v1",
        "datasets": [
            {
                "dataset_name": "sales_summary",
                "parquet_relpath": "gold/versions/gold_test_v1/sales_summary.parquet",
                "sha256": _sha(gold_ver_dir / "sales_summary.parquet"),
                "row_count": 1,
                "schema_columns": ["period_start", "period_end", "total_revenue", "total_orders", "total_quantity_sold", "total_valid_records"],
                "status": "PUBLISHED",
            },
            {
                "dataset_name": "daily_revenue",
                "parquet_relpath": "gold/versions/gold_test_v1/daily_revenue.parquet",
                "sha256": _sha(gold_ver_dir / "daily_revenue.parquet"),
                "row_count": 1,
                "schema_columns": ["date", "revenue", "order_count", "quantity_sold"],
                "status": "PUBLISHED",
            },
            {
                "dataset_name": "product_performance",
                "parquet_relpath": "gold/versions/gold_test_v1/product_performance.parquet",
                "sha256": _sha(gold_ver_dir / "product_performance.parquet"),
                "row_count": 1,
                "schema_columns": ["product_id", "product_name", "category", "total_quantity_sold", "total_revenue", "order_count"],
                "status": "PUBLISHED",
            },
        ],
    }
    (meta_dir / "published_gold_manifest.json").write_text(
        json.dumps(gold_manifest), encoding="utf-8"
    )
    (models_dir / "active_model.json").write_text(
        json.dumps({"active_model_run_id": "mdl_audit_test_1"}), encoding="utf-8"
    )

    with isolated_postgres_schema() as (dsn, schema, norm_base):
        _run_alembic_cmd(dsn, schema, ["upgrade", "head"])
        settings = Settings(
            database_url=dsn,
            lakehouse_dir=lake_dir,
            metadata_dir=meta_dir,
            quality_dir=qual_dir,
            forecast_models_dir=models_dir,
            analytics_source_mode="gold",
            sales_default_namespace="audit_e2e_ns",
            source_secret_key="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
        )

        with session_scope(settings) as session:
            admin, _ = bootstrap_admin_user(
                session, username="admin_e2e", password="AdminAuditPass#2026!"
            )
            admin.must_change_password = False

            mgr = AuthUser(
                username="mgr_q1_e2e",
                display_name="Quản lý Quận 1",
                password_hash=hash_password("ManagerAuditPass#2026!"),
                is_active=True,
                is_admin=False,
                role="manager",
                location_access_mode="SCOPED",
                must_change_password=False,
            )
            viewer = AuthUser(
                username="viewer_e2e",
                display_name="Người xem",
                password_hash=hash_password("ViewerAuditPass#2026!"),
                is_active=True,
                is_admin=False,
                role="viewer",
                location_access_mode="SCOPED",
                must_change_password=False,
            )
            session.add_all([mgr, viewer])
            session.flush()

            loc1 = OrgLocation(
                public_id="loc_q1_aud",
                source_namespace="audit_e2e_ns",
                location_code="Q1",
                location_name="Chi nhánh Quận 1",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            loc2 = OrgLocation(
                public_id="loc_q3_aud",
                source_namespace="audit_e2e_ns",
                location_code="Q3",
                location_name="Chi nhánh Quận 3",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            session.add_all([loc1, loc2])
            session.flush()

            session.add(
                UserLocationMembership(
                    user_id=mgr.id,
                    location_id=loc1.id,
                    source_namespace="audit_e2e_ns",
                    is_active=True,
                )
            )
            record_central_audit_event(
                session,
                source_namespace="audit_e2e_ns",
                event_domain="OPERATIONS",
                event_action="BRANCH_ORDER_CONFIRMED",
                location_id=loc1.id,
                actor_user_id=mgr.id,
                actor_username=mgr.username,
                actor_role="manager",
                target_type="SALE_ORDER",
                target_id="HDB-Q1-001",
                summary_vi="Chốt đơn tại Quận 1.",
            )
            record_central_audit_event(
                session,
                source_namespace="audit_e2e_ns",
                event_domain="OPERATIONS",
                event_action="BRANCH_ORDER_CONFIRMED",
                location_id=loc2.id,
                actor_user_id=admin.id,
                actor_username=admin.username,
                actor_role="admin",
                target_type="SALE_ORDER",
                target_id="HDB-Q3-001",
                summary_vi="Chốt đơn tại Quận 3.",
            )
            session.commit()

        app = create_app()
        app.dependency_overrides[get_settings] = lambda: settings
        # Backup restore isolation uses TEST_DATABASE_URL / schema; ensure isolated target works cleanly
        prev_test_dsn = os.environ.get("TEST_DATABASE_URL")
        os.environ["TEST_DATABASE_URL"] = norm_base
        try:
            with TestClient(app) as client:
                # 1. Failed login must return 401 AND write LOGIN_FAILED to central audit
                bad_login = client.post(
                    "/api/v1/auth/login",
                    json={"username": "admin_e2e", "password": "WrongPassword#999"},
                )
                assert bad_login.status_code == 401

                admin_hdrs = make_auth_headers(client, "admin_e2e", "AdminAuditPass#2026!")
                mgr_hdrs = make_auth_headers(client, "mgr_q1_e2e", "ManagerAuditPass#2026!")
                viewer_hdrs = make_auth_headers(client, "viewer_e2e", "ViewerAuditPass#2026!")

                # 2. Viewer is strictly forbidden from audit overview, workspace, and backups
                assert client.get("/api/v1/audit/overview-summary", headers=viewer_hdrs).status_code == 403
                assert client.get("/api/v1/audit/workspace", headers=viewer_hdrs).status_code == 403
                assert client.post("/api/v1/audit/backups", json={}, headers=viewer_hdrs).status_code == 403

                # 3. Scoped manager cannot view Q3 events, cannot create backups or run access review
                mgr_events = client.get("/api/v1/audit/events", headers=mgr_hdrs)
                assert mgr_events.status_code == 200
                mgr_targets = [e["target_id"] for e in mgr_events.json()["events"]]
                assert "HDB-Q1-001" in mgr_targets
                assert "HDB-Q3-001" not in mgr_targets
                assert (
                    client.get("/api/v1/audit/events?location_id=loc_q3_aud", headers=mgr_hdrs).status_code
                    == 403
                )
                assert client.post("/api/v1/audit/backups", json={}, headers=mgr_hdrs).status_code == 403
                assert (
                    client.post("/api/v1/audit/access-reviews/run", json={}, headers=mgr_hdrs).status_code
                    == 403
                )

                # 4. Admin sees LOGIN_SUCCEEDED and LOGIN_FAILED + verifies unbroken SHA-256 chain
                ws = client.get("/api/v1/audit/workspace", headers=admin_hdrs)
                assert ws.status_code == 200
                ws_body = ws.json()
                assert ws_body["chain_verified"] is True
                actions = [e["event_action"] for e in ws_body["events"]]
                assert "LOGIN_FAILED" in actions
                assert "LOGIN_SUCCEEDED" in actions
                assert len(ws_body["threat_reviews"]) == 8

                verify_res = client.post("/api/v1/audit/verify-chain", headers=admin_hdrs)
                assert verify_res.status_code == 200
                assert verify_res.json()["chain_verified"] is True

                # 5. Access review scan + approval decision
                ar_scan = client.post(
                    "/api/v1/audit/access-reviews/run",
                    json={"review_type": "ROLE_PERMISSION_REVIEW"},
                    headers=admin_hdrs,
                )
                assert ar_scan.status_code == 201
                rev_id = ar_scan.json()["review_id"]
                ar_dec = client.post(
                    f"/api/v1/audit/access-reviews/{rev_id}/decide",
                    json={"decision": "APPROVED", "review_note": "Đã rà soát phạm vi chi nhánh."},
                    headers=admin_hdrs,
                )
                assert ar_dec.status_code == 200
                assert ar_dec.json()["status"] == "APPROVED"

                # 6. Consistent backup creation (auth partition encrypted, zero secrets leaked on disk)
                bk_res = client.post(
                    "/api/v1/audit/backups",
                    json={"bundle_scope": "FULL_SYSTEM_CONSISTENT", "include_auth_partition": True},
                    headers=admin_hdrs,
                )
                assert bk_res.status_code == 201
                bk_body = bk_res.json()
                assert bk_body["auth_partition_included"] is True
                assert bk_body["auth_partition_encrypted"] is True
                assert bk_body["gold_snapshot_id"] == "gold_20261127T010000Z_abc123"
                assert bk_body["active_model_run_id"] == "mdl_audit_test_1"
                backup_id = bk_body["backup_id"]

                bundle_path = (tmp_path / bk_body["bundle_relpath"]).resolve()
                auth_enc_raw = (bundle_path / "auth_partition.enc").read_text(encoding="utf-8")
                assert "admin_e2e" not in auth_enc_raw
                assert "AdminAuditPass" not in (bundle_path / "manifest.json").read_text(encoding="utf-8")

                # 7. Real isolated restore verification compares table counts, Gold Parquet & Model SHA-256!
                rst_res = client.post(
                    f"/api/v1/audit/backups/{backup_id}/verify-restore",
                    headers=admin_hdrs,
                )
                assert rst_res.status_code == 200
                rst_body = rst_res.json()
                assert rst_body["status"] == "RESTORE_TEST_PASSED"
                assert rst_body["restore_verification_status"] == "PASSED"
                assert rst_body["restore_report"]["mismatched_tables"] == []
                assert rst_body["restore_report"]["gold_duckdb_verified"] is True
                assert rst_body["restore_report"]["model_checksums_verified"] is True
                assert rst_body["restore_report"]["canonical_db_untouched"] is True

                # 8. Export CSV returns scoped, redacted UTF-8 BOM CSV and records export event
                csv_res = client.get("/api/v1/audit/events/export", headers=mgr_hdrs)
                assert csv_res.status_code == 200
                assert "HDB-Q1-001" in csv_res.text
                assert "HDB-Q3-001" not in csv_res.text
        finally:
            if prev_test_dsn is None:
                os.environ.pop("TEST_DATABASE_URL", None)
            else:
                os.environ["TEST_DATABASE_URL"] = prev_test_dsn
