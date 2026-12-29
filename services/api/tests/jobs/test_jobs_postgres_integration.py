from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path

from alembic import command
from fastapi.testclient import TestClient
import httpx
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.jobs.models import JobSchedule, PlatformJob
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation, UserLocationMembership
from app.modules.sales.models import SalesImportBatch, SalesImportJob, SalesOrder
from app.modules.sales.worker import SalesImportWorker
from app.modules.sources.models import DataSource, SourceSyncRun
from app.modules.sources.service import _commit_canonical_csv_in_tx
from app.modules.sales.profiles import resolve_sales_source_profile
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration


def _create_user(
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


def _seed_continuous_daily_sales(
    sales_pg_env: SalesPgTestContext,
    *,
    actor_user_id: int,
    num_days: int = 95,
    start: date = date(2026, 8, 22),
) -> None:
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    for i in range(num_days):
        d = start + timedelta(days=i)
        lines.append(
            f"HIST-ORD-{i:04d},{d.isoformat()},SKU-H{(i % 4) + 1},Cà phê Rang {(i % 4) + 1},Đồ uống,{(i % 3) + 1},{70000 + (i % 5) * 10000},Online"
        )
    csv_text = "\n".join(lines) + "\n"
    profile = resolve_sales_source_profile(sales_pg_env.settings, None)
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as s:
            _commit_canonical_csv_in_tx(
                s,
                settings=sales_pg_env.settings,
                profile=profile,
                actor_user_id=actor_user_id,
                csv_text=csv_text,
                source_filename="seed_history.csv",
            )
            s.commit()
    finally:
        engine.dispose()

    assert SalesImportWorker(lambda: sales_pg_env.settings).run_once(sales_pg_env.settings) is True


def test_migration_0011_downgrade_and_upgrade_roundtrip(sales_pg_env: SalesPgTestContext) -> None:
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
                "job_schedules",
                "platform_jobs",
                "namespace_ingestion_policies",
                "ingestion_reopen_events",
            } <= set(inspector.get_table_names(schema=sales_pg_env.schema_name))

            command.downgrade(cfg, "20261124_0010")
            inspector_down = inspect(conn)
            assert "job_schedules" not in inspector_down.get_table_names(schema=sales_pg_env.schema_name)

            command.upgrade(cfg, "head")
            inspector_up = inspect(conn)
            assert "platform_jobs" in inspector_up.get_table_names(schema=sales_pg_env.schema_name)
    finally:
        engine.dispose()


def test_schedule_dispatch_concurrent_workers_crash_lease_reclaim_and_cancel(
    sales_pg_env: SalesPgTestContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("app.modules.sources.security.default_dns_resolver", _public_dns)
    monkeypatch.setenv("PLATFORM_JOB_WORKER_ENABLED", "false")
    monkeypatch.setenv("SALES_WORKER_ENABLED", "false")

    admin_id = _create_user(
        sales_pg_env.scoped_dsn,
        username="jobs_admin",
        role="admin",
        password="AdminPassword#2026",
    )
    _create_user(
        sales_pg_env.scoped_dsn,
        username="jobs_viewer",
        role="viewer",
        password="ViewerPassword#2026",
    )
    scoped_analyst_id = _create_user(
        sales_pg_env.scoped_dsn,
        username="jobs_scoped",
        role="analyst",
        password="AnalystPassword#2026",
        location_access_mode="SCOPED",
    )
    _seed_continuous_daily_sales(sales_pg_env, actor_user_id=admin_id, num_days=10)

    # Create two locations and grant scoped analyst ONLY loc_a
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as s:
            loc_a = OrgLocation(
                public_id="loc_aaaa000011112222",
                source_namespace=sales_pg_env.settings.sales_default_namespace,
                location_code="HN01",
                location_name="Hà Nội 01",
                location_type="STORE",
                status="ACTIVE",
            )
            loc_b = OrgLocation(
                public_id="loc_bbbb000011112222",
                source_namespace=sales_pg_env.settings.sales_default_namespace,
                location_code="HCM01",
                location_name="TP.HCM 01",
                location_type="STORE",
                status="ACTIVE",
            )
            s.add_all([loc_a, loc_b])
            s.flush()
            s.add(
                UserLocationMembership(
                    user_id=scoped_analyst_id,
                    location_id=loc_a.id,
                    source_namespace=sales_pg_env.settings.sales_default_namespace,
                    is_active=True,
                )
            )
            s.add(
                OrgChannelLocationMapping(
                    public_id="cmap_bbbb000011112222",
                    source_namespace=sales_pg_env.settings.sales_default_namespace,
                    legacy_channel="Online",
                    location_id=loc_b.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_ADMIN_VERIFIED",
                )
            )
            s.commit()
    finally:
        engine.dispose()

    with TestClient(app) as client:
        admin_hdrs = _login_hdrs(client, "jobs_admin", "AdminPassword#2026")
        viewer_hdrs = _login_hdrs(client, "jobs_viewer", "ViewerPassword#2026")
        scoped_hdrs = _login_hdrs(client, "jobs_scoped", "AnalystPassword#2026")

        # 1. RBAC & initial capability check (no active 15m sync schedule yet!)
        assert client.get("/api/v1/jobs", headers=viewer_hdrs).status_code == 403
        init_ov = client.get("/api/v1/jobs", headers=admin_hdrs)
        assert init_ov.status_code == 200
        init_data = init_ov.json()
        assert init_data["freshness"]["active_15m_sync_schedule"] is False
        cap_types = {c["job_type"] for c in init_data["capabilities"]}
        assert cap_types == {
            "SOURCE_SYNC",
            "REPORT_SNAPSHOT",
            "ML_FORECAST_RETRAIN",
            "ALERT_EVALUATION",
            "STOCK_RECONCILIATION",
            "SALES_IMPORT_PUBLISH",
        }

        # 2. Create REST source & 15-minute SOURCE_SYNC schedule
        src_res = client.post(
            "/api/v1/sources",
            headers=admin_hdrs,
            json={
                "name": "API Đối tác Lịch 15p",
                "connector_type": "REST_API_READ",
                "rest_config": {
                    "base_url": "https://partner-jobs.example.com",
                    "endpoint_path": "/orders",
                    "items_json_path": "items",
                    "next_cursor_json_path": "next_cursor",
                },
                "secret_value": "sched_secret_2026_abcd",
            },
        )
        assert src_res.status_code == 201, src_res.text
        src_id = src_res.json()["source_id"]

        sched_res = client.post(
            "/api/v1/jobs/schedules",
            headers=admin_hdrs,
            json={
                "name": "Đồng bộ đối tác mỗi 15 phút",
                "job_type": "SOURCE_SYNC",
                "target_ref": src_id,
                "interval_minutes": 15,
                "max_retries": 1,
                "retry_backoff_seconds": 0,
            },
        )
        assert sched_res.status_code == 201, sched_res.text
        sched_id = sched_res.json()["schedule_id"]

        # Real 15-minute sync schedule now reflects truthfully in freshness
        ov_after_sched = client.get("/api/v1/jobs", headers=admin_hdrs).json()
        assert ov_after_sched["freshness"]["active_15m_sync_schedule"] is True
        assert ov_after_sched["freshness"]["sync_schedule_interval_minutes"] == 15

        # Make schedule due immediately, then run 2 workers -> ONLY ONE sync run commits!
        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as s:
                srow = s.scalar(select(JobSchedule).where(JobSchedule.public_id == sched_id))
                assert srow is not None
                srow.next_run_at = datetime.now(timezone.utc) - timedelta(seconds=10)
                s.commit()
        finally:
            engine.dispose()

        def _sync_transport(request: httpx.Request) -> httpx.Response:
            cursor = request.url.params.get("cursor")
            if cursor is None:
                return httpx.Response(
                    200,
                    headers={"content-type": "application/json"},
                    json={
                        "items": [
                            {
                                "order_id": "SCH-ORD-01",
                                "order_date": "2026-11-24",
                                "product_id": "SKU-SCH1",
                                "product_name": "Trà Đào",
                                "category": "Đồ uống",
                                "quantity": 2,
                                "unit_price": 65000,
                                "channel": "Online",
                            }
                        ],
                        "next_cursor": "cur_sched_1",
                    },
                )
            return httpx.Response(
                200,
                headers={"content-type": "application/json"},
                json={"items": [], "next_cursor": "cur_sched_1"},
            )

        w1 = PlatformJobWorker(lambda: sales_pg_env.settings, worker_id="w1")
        w2 = PlatformJobWorker(lambda: sales_pg_env.settings, worker_id="w2")

        assert (
            w1.run_once(
                sales_pg_env.settings,
                dns_resolver=_public_dns,
                http_client_factory=lambda **kw: httpx.Client(
                    transport=httpx.MockTransport(_sync_transport), **kw
                ),
            )
            is True
        )
        # Second worker sees empty queue (no duplicate dispatch!)
        assert w2.run_once(sales_pg_env.settings, dns_resolver=_public_dns) is False

        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as s:
                runs = s.scalars(select(SourceSyncRun)).all()
                assert len(runs) == 1
                assert runs[0].trigger_type == "SCHEDULED"
                assert runs[0].records_committed == 1
                srow = s.scalar(select(JobSchedule).where(JobSchedule.public_id == sched_id))
                assert srow is not None
                assert srow.last_status == "SUCCEEDED"
                assert srow.last_success_at is not None
        finally:
            engine.dispose()

        # 3. Worker crash -> expired lease reclaim -> artifact CSV + ORG-45 location scoping
        rep_job_res = client.post(
            "/api/v1/jobs",
            headers=admin_hdrs,
            json={
                "job_type": "REPORT_SNAPSHOT",
                "report_type": "daily_revenue",
                "location_public_id": "loc_bbbb000011112222",
                "idempotency_key": "rep_idemp_01",
            },
        )
        assert rep_job_res.status_code == 201, rep_job_res.text
        rep_job_id = rep_job_res.json()["job_id"]

        # Replay with same idempotency_key returns existing job
        replay_res = client.post(
            "/api/v1/jobs",
            headers=admin_hdrs,
            json={
                "job_type": "REPORT_SNAPSHOT",
                "report_type": "daily_revenue",
                "location_public_id": "loc_bbbb000011112222",
                "idempotency_key": "rep_idemp_01",
            },
        )
        assert replay_res.status_code == 201
        assert replay_res.json()["job_id"] == rep_job_id

        # Simulate w1 crash mid-execution leaving stale lease
        assert w1.run_once(sales_pg_env.settings, simulate_crash_during_execution=True) is True
        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as s:
                prow = s.scalar(select(PlatformJob).where(PlatformJob.public_id == rep_job_id))
                assert prow is not None and prow.status == "RUNNING"
                prow.lease_expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
                s.commit()
        finally:
            engine.dispose()

        # Worker w2 reclaims stale lease and finishes cleanly
        assert w2.run_once(sales_pg_env.settings) is True
        dl_ok = client.get(f"/api/v1/jobs/{rep_job_id}/artifact.csv", headers=admin_hdrs)
        assert dl_ok.status_code == 200
        assert dl_ok.content.startswith(b"\xef\xbb\xbf")
        # Scoped analyst restricted to loc_a CANNOT download loc_b artifact!
        assert client.get(f"/api/v1/jobs/{rep_job_id}/artifact.csv", headers=scoped_hdrs).status_code == 403

        # 4. Failed job backoff retry + manual retry + cancel
        def _fail_transport(_req: httpx.Request) -> httpx.Response:
            return httpx.Response(500, headers={"content-type": "application/json"}, json={"err": "down"})

        fail_res = client.post(
            "/api/v1/jobs",
            headers=admin_hdrs,
            json={"job_type": "SOURCE_SYNC", "target_ref": src_id, "max_attempts": 1},
        )
        fail_job_id = fail_res.json()["job_id"]
        assert (
            w2.run_once(
                sales_pg_env.settings,
                dns_resolver=_public_dns,
                http_client_factory=lambda **kw: httpx.Client(
                    transport=httpx.MockTransport(_fail_transport), **kw
                ),
            )
            is True
        )
        assert (
            client.post(f"/api/v1/jobs/{fail_job_id}/retry", headers=admin_hdrs)
            .json()["status"]
            == "QUEUED"
        )
        # Cancel QUEUED job cleanly
        cancelled = client.post(f"/api/v1/jobs/{fail_job_id}/cancel", headers=admin_hdrs)
        assert cancelled.status_code == 200
        assert cancelled.json()["status"] == "CANCELLED"
        assert w2.run_once(sales_pg_env.settings) is False


def test_multi_file_queue_cancel_retry_ml_retrain_and_late_arrival_watermark(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    isolated_models_dir = tmp_path / "isolated_models"
    isolated_settings = replace(
        sales_pg_env.settings,
        forecast_models_dir=isolated_models_dir,
        platform_job_worker_enabled=False,
        sales_worker_enabled=False,
    )
    app.dependency_overrides[get_settings] = lambda: isolated_settings
    monkeypatch.setenv("PLATFORM_JOB_WORKER_ENABLED", "false")
    monkeypatch.setenv("SALES_WORKER_ENABLED", "false")

    admin_id = _create_user(
        sales_pg_env.scoped_dsn,
        username="wm_admin",
        role="admin",
        password="AdminPassword#2026",
    )
    # Seed 95 continuous days so ML_FORECAST_RETRAIN has READY data
    _seed_continuous_daily_sales(sales_pg_env, actor_user_id=admin_id, num_days=95)

    with TestClient(app) as client:
        hdrs = _login_hdrs(client, "wm_admin", "AdminPassword#2026")

        # 1. Queue ML_FORECAST_RETRAIN via HTTP (fast queued 201) -> run via PlatformJobWorker
        ml_enqueue = client.post(
            "/api/v1/jobs",
            headers=hdrs,
            json={"job_type": "ML_FORECAST_RETRAIN"},
        )
        assert ml_enqueue.status_code == 201, ml_enqueue.text
        ml_job_id = ml_enqueue.json()["job_id"]
        assert ml_enqueue.json()["status"] == "QUEUED"

        pw = PlatformJobWorker(lambda: isolated_settings)
        assert pw.run_once(isolated_settings) is True

        ov_ml = client.get("/api/v1/jobs", headers=hdrs).json()
        ml_task = next(t for t in ov_ml["tasks"] if t["task_id"] == ml_job_id)
        assert ml_task["status"] == "SUCCEEDED"
        assert ml_task["summary"]["model_id"]
        assert ov_ml["freshness"]["forecast_model_id"] == ml_task["summary"]["model_id"]

        # 2. Multi-file queue batch_commit -> cancel batch 2 before worker runs
        p1 = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdrs,
            json={
                "filename": "part1.csv",
                "csv_text": (
                    "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel\n"
                    "QUEUE-ORD-01,2026-11-24,SKU-Q1,Trà Sữa 1,Đồ uống,1,50000,Online\n"
                ),
                "source_confirmed": True,
            },
        )
        p2 = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdrs,
            json={
                "filename": "part2.csv",
                "csv_text": (
                    "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel\n"
                    "QUEUE-ORD-02,2026-11-24,SKU-Q2,Trà Sữa 2,Đồ uống,1,60000,Online\n"
                ),
                "source_confirmed": True,
            },
        )
        assert p1.status_code == 200 and p2.status_code == 200
        bc = client.post(
            "/api/v1/sales/imports/batch-commit",
            headers=hdrs,
            json={"import_ids": [p1.json()["import_id"], p2.json()["import_id"]]},
        )
        assert bc.status_code == 202, bc.text
        job_id_2 = bc.json()["items"][1]["job_id"]
        group_id = bc.json()["batch_group_id"]

        # Cancel batch 2 queued job from Task Center
        c_res = client.post(f"/api/v1/jobs/{job_id_2}/cancel", headers=hdrs)
        assert c_res.status_code == 200
        assert c_res.json()["status"] == "CANCELLED"

        # Worker drains only batch 1; QUEUE-ORD-02 MUST NOT exist!
        sw = SalesImportWorker(lambda: sales_pg_env.settings)
        assert sw.run_once(sales_pg_env.settings) is True
        assert sw.run_once(sales_pg_env.settings) is False

        ov_q = client.get("/api/v1/jobs", headers=hdrs).json()
        grp_item = next(g for g in ov_q["multi_file_queues"] if g["batch_group_id"] == group_id)
        assert grp_item["succeeded_count"] == 1
        assert grp_item["cancelled_count"] == 1

        # 3. Late-Arrival Watermark & Reopen Policy
        pol_res = client.put(
            "/api/v1/jobs/policy",
            headers=hdrs,
            json={
                "late_arrival_lookback_days": 5,
                "late_arrival_action": "REQUIRE_REOPEN",
                "reason": "Khóa kỳ cũ sau 5 ngày",
            },
        )
        assert pol_res.status_code == 200, pol_res.text
        assert pol_res.json()["watermark_date"] == "2026-11-24"

        late_prev = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdrs,
            json={
                "filename": "late_sept.csv",
                "csv_text": (
                    "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel\n"
                    "LATE-ORD-99,2026-09-01,SKU-L1,Hàng kỳ cũ,Đồ uống,2,40000,Online\n"
                ),
                "source_confirmed": True,
            },
        )
        assert late_prev.status_code == 200
        late_id = late_prev.json()["import_id"]

        blocked_commit = client.post(f"/api/v1/sales/imports/{late_id}/commit", headers=hdrs, json={})
        assert blocked_commit.status_code == 409
        assert blocked_commit.json()["error_code"] == "LATE_ARRIVAL_WATERMARK_LOCKED"

        # Open controlled reopen window -> commit succeeds cleanly!
        reopen_res = client.post(
            "/api/v1/jobs/policy/reopen",
            headers=hdrs,
            json={
                "reopen_start_date": "2026-09-01",
                "reopen_end_date": "2026-09-30",
                "duration_hours": 12,
                "reason": "Bổ sung hóa đơn sót tháng 9 đã đối soát",
            },
        )
        assert reopen_res.status_code == 200
        assert reopen_res.json()["reopen_window_active"] is True

        ok_commit = client.post(f"/api/v1/sales/imports/{late_id}/commit", headers=hdrs, json={})
        assert ok_commit.status_code == 202, ok_commit.text
        assert sw.run_once(sales_pg_env.settings) is True

        ov_events = client.get("/api/v1/jobs", headers=hdrs).json()["reopen_events"]
        event_types = [e["event_type"] for e in ov_events]
        assert "WINDOW_REOPENED" in event_types
        assert "LATE_ARRIVAL_ACCEPTED" in event_types
