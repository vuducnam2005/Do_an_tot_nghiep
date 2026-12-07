from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, select
from sqlalchemy.orm import Session

from app.data_pipeline.config import PipelinePaths
from app.main import app
from app.modules.sales.models import SalesImportBatch, SalesImportJob, SalesOrder, SalesPublishState
from app.modules.sales.worker import SalesImportWorker
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _create_user_in_schema,
    _login_bearer,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration


def test_worker_crash_after_db_commit_recovers_expired_lease_without_duplicates(
    sales_pg_env: SalesPgTestContext,
) -> None:
    _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="res_admin",
        display_name="Admin Resilience",
        password="ResAdminPass#2026!",
        is_admin=True,
    )
    csv_a = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "ORD-R1,2026-11-15,SKU-1,Cà phê rang,Đồ uống,2,45000,POS,VND\n"
    )

    with TestClient(app) as client:
        hdr = _login_bearer(client, username="res_admin", password="ResAdminPass#2026!")
        prev = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr,
            json={"filename": "res_a.csv", "csv_text": csv_a},
        ).json()
        assert client.post(
            f"/api/v1/sales/imports/{prev['import_id']}/commit",
            headers=hdr,
            json={},
        ).status_code == 202

        # Run ONLY Checkpoint 1 directly, then simulate crashed worker leaving lease expired in RUNNING state
        worker1 = SalesImportWorker(lambda: sales_pg_env.settings, worker_id="crashed_worker")
        claimed = worker1._claim_next_job(sales_pg_env.settings)
        assert claimed is not None
        job_db_id, batch_db_id, lease_tok = claimed
        assert worker1._run_checkpoint_commit(
            settings=sales_pg_env.settings,
            job_id=job_db_id,
            batch_id=batch_db_id,
            lease_token=lease_tok,
        ) is True

        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as session:
                job = session.scalar(select(SalesImportJob).where(SalesImportJob.id == job_db_id))
                assert job is not None
                job.status = "RUNNING"
                job.checkpoint = "DB_COMMITTED"
                job.lease_expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
                session.commit()
        finally:
            engine.dispose()

        # Restarted worker reclaims expired lease and completes Gold publication cleanly
        worker2 = SalesImportWorker(lambda: sales_pg_env.settings, worker_id="recovered_worker")
        assert worker2.run_once(sales_pg_env.settings) is True

        det = client.get(f"/api/v1/sales/imports/{prev['import_id']}", headers=hdr).json()
        assert det["batch"]["import_status"] == "COMMITTED"
        assert det["batch"]["publish_status"] == "PUBLISHED"
        assert det["latest_job"]["attempt_count"] == 2

        orders = client.get("/api/v1/sales/orders", headers=hdr).json()
        assert orders["total"] == 1
        assert orders["summary"]["total_revenue"] == "90000"
        assert client.get("/api/v1/dashboard/summary", headers=hdr).json()["total_revenue"] == 90_000


def test_gold_failure_and_pointer_crash_preserve_prior_snapshot_and_retry_safely(
    sales_pg_env: SalesPgTestContext,
) -> None:
    _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="retry_admin",
        display_name="Admin Retry",
        password="RetryAdminPass#2026!",
        is_admin=True,
    )
    paths = PipelinePaths.from_settings(sales_pg_env.settings)
    worker = SalesImportWorker(lambda: sales_pg_env.settings, worker_id="retry_worker")

    csv_batch1 = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "ORD-P1,2026-11-16,SKU-1,Cà phê sữa,Đồ uống,1,50000,POS,VND\n"
    )
    csv_batch2 = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "ORD-P2,2026-11-17,SKU-2,Trà xanh,Đồ uống,2,40000,Online,VND\n"
    )
    csv_batch3 = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "ORD-P3,2026-11-18,SKU-3,Bánh ngọt,Bánh ngọt,1,30000,POS,VND\n"
    )

    with TestClient(app) as client:
        hdr = _login_bearer(client, username="retry_admin", password="RetryAdminPass#2026!")

        # Publish Batch 1 cleanly (50,000 VND)
        p1 = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr,
            json={"filename": "b1.csv", "csv_text": csv_batch1},
        ).json()
        assert client.post(f"/api/v1/sales/imports/{p1['import_id']}/commit", headers=hdr, json={}).status_code == 202
        assert worker.run_once(sales_pg_env.settings) is True
        manifest_v1_bytes = paths.published_gold_manifest_path.read_bytes()
        assert client.get("/api/v1/dashboard/summary", headers=hdr).json()["total_revenue"] == 50_000

        # Commit Batch 2 (80,000 VND) with simulated Gold pipeline failure before swap
        p2 = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr,
            json={"filename": "b2.csv", "csv_text": csv_batch2},
        ).json()
        assert client.post(f"/api/v1/sales/imports/{p2['import_id']}/commit", headers=hdr, json={}).status_code == 202
        assert worker.run_once(sales_pg_env.settings, fail_before_gold_publish=True) is True

        # Verify PG kept both orders, status is COMMITTED + FAILED_PUBLISH, and prior Gold manifest & Dashboard stayed intact!
        det2_fail = client.get(f"/api/v1/sales/imports/{p2['import_id']}", headers=hdr).json()
        assert det2_fail["batch"]["import_status"] == "COMMITTED"
        assert det2_fail["batch"]["publish_status"] == "FAILED_PUBLISH"
        assert det2_fail["batch"]["can_retry"] is True
        assert paths.published_gold_manifest_path.read_bytes() == manifest_v1_bytes
        assert client.get("/api/v1/dashboard/summary", headers=hdr).json()["total_revenue"] == 50_000
        assert client.get("/api/v1/sales/orders", headers=hdr).json()["total"] == 2

        # Retry Batch 2 -> PUBLISH_ONLY without duplicating orders -> Dashboard reaches 130,000 VND
        retry2 = client.post(
            f"/api/v1/sales/imports/{p2['import_id']}/retry",
            headers=hdr,
            json={},
        )
        assert retry2.status_code == 202
        assert retry2.json()["job_type"] if "job_type" in retry2.json() else retry2.json()["checkpoint"] == "DB_COMMITTED"
        assert worker.run_once(sales_pg_env.settings) is True

        det2_ok = client.get(f"/api/v1/sales/imports/{p2['import_id']}", headers=hdr).json()
        assert det2_ok["batch"]["publish_status"] == "PUBLISHED"
        assert det2_ok["latest_job"]["job_type"] == "PUBLISH_ONLY"
        assert client.get("/api/v1/sales/orders", headers=hdr).json()["total"] == 2
        assert client.get("/api/v1/dashboard/summary", headers=hdr).json()["total_revenue"] == 130_000

        # Crash right inside pointer swap hook on Batch 3 -> manifest stays Batch 2, retry recovers
        manifest_v2_bytes = paths.published_gold_manifest_path.read_bytes()
        p3 = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr,
            json={"filename": "b3.csv", "csv_text": csv_batch3},
        ).json()
        assert client.post(f"/api/v1/sales/imports/{p3['import_id']}/commit", headers=hdr, json={}).status_code == 202

        def _crash_at_swap(_lineage: object) -> None:
            raise RuntimeError("Simulated crash right at pointer swap")

        assert worker.run_once(sales_pg_env.settings, publish_hook=_crash_at_swap) is True
        assert paths.published_gold_manifest_path.read_bytes() == manifest_v2_bytes
        assert client.get("/api/v1/dashboard/summary", headers=hdr).json()["total_revenue"] == 130_000

        assert client.post(f"/api/v1/sales/imports/{p3['import_id']}/retry", headers=hdr, json={}).status_code == 202
        assert worker.run_once(sales_pg_env.settings) is True
        assert client.get("/api/v1/sales/orders", headers=hdr).json()["total"] == 3
        assert client.get("/api/v1/dashboard/summary", headers=hdr).json()["total_revenue"] == 160_000


def test_stale_watermark_fencing_and_publisher_lease_yield(
    sales_pg_env: SalesPgTestContext,
) -> None:
    _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="fence_admin",
        display_name="Admin Fence",
        password="FenceAdminPass#2026!",
        is_admin=True,
    )
    paths = PipelinePaths.from_settings(sales_pg_env.settings)

    csv_older = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "ORD-F1,2026-11-19,SKU-1,Cà phê,Đồ uống,1,50000,POS,VND\n"
    )
    csv_newer = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "ORD-F2,2026-11-19,SKU-2,Trà,Đồ uống,1,70000,POS,VND\n"
    )

    with TestClient(app) as client:
        hdr = _login_bearer(client, username="fence_admin", password="FenceAdminPass#2026!")

        p_old = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr,
            json={"filename": "old.csv", "csv_text": csv_older},
        ).json()
        p_new = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdr,
            json={"filename": "new.csv", "csv_text": csv_newer},
        ).json()
        assert client.post(f"/api/v1/sales/imports/{p_old['import_id']}/commit", headers=hdr, json={}).status_code == 202
        assert client.post(f"/api/v1/sales/imports/{p_new['import_id']}/commit", headers=hdr, json={}).status_code == 202

        # Prepare newer Gold snapshot first, OR advance published_version while older worker is building
        # First let's verify active publisher lease blocks concurrent publisher cleanly:
        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as session:
                state = SalesPublishState(
                    source_namespace=sales_pg_env.settings.sales_default_namespace,
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    data_version=0,
                    published_version=0,
                    active_publisher_lease_token="other_worker_lease_xyz",
                    active_publisher_lease_expires_at=datetime.now(timezone.utc) + timedelta(minutes=5),
                )
                session.add(state)
                session.commit()
        finally:
            engine.dispose()

        w_yield = SalesImportWorker(lambda: sales_pg_env.settings, worker_id="w_yield")
        assert w_yield.run_once(sales_pg_env.settings) is True
        det_yield = client.get(f"/api/v1/sales/imports/{p_old['import_id']}", headers=hdr).json()
        assert det_yield["batch"]["import_status"] == "COMMITTED"
        assert det_yield["batch"]["publish_status"] == "PENDING"
        assert det_yield["latest_job"]["status"] == "QUEUED"

        # Clear synthetic active lease and run newer batch first? No, FIFO runs queued jobs;
        # simulate published_version=99 advancing during older job's publish_hook before pointer swap!
        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as session:
                state = session.scalar(select(SalesPublishState))
                assert state is not None
                state.active_publisher_lease_token = None
                state.active_publisher_lease_expires_at = None
                session.commit()
        finally:
            engine.dispose()

        sentinel_manifest_text = '{"sentinel":"newer_already_published"}'

        def _advance_newer_published_version(_lineage: object) -> None:
            paths.ensure_directories()
            paths.published_gold_manifest_path.write_text(sentinel_manifest_text, encoding="utf-8")
            eng = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                with Session(eng) as s:
                    st = s.scalar(select(SalesPublishState))
                    assert st is not None
                    st.published_version = 99
                    st.published_gold_run_id = "gold_newer_99"
                    st.published_snapshot_id = "snap_newer_99"
                    s.commit()
            finally:
                eng.dispose()

        assert w_yield.run_once(sales_pg_env.settings, publish_hook=_advance_newer_published_version) is True
        # Stale snapshot was fenced: manifest NOT overwritten, batch recorded newer gold_run_id/watermark=99
        assert paths.published_gold_manifest_path.read_text(encoding="utf-8") == sentinel_manifest_text
        fenced_det = client.get(f"/api/v1/sales/imports/{p_old['import_id']}", headers=hdr).json()
        assert fenced_det["batch"]["publish_status"] == "PUBLISHED"
        assert fenced_det["batch"]["gold_run_id"] == "gold_newer_99"
        assert fenced_det["batch"]["snapshot_watermark"] == 99
        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as session:
                assert len(session.scalars(select(SalesOrder)).all()) == 1
                assert session.scalar(select(SalesImportBatch).where(SalesImportBatch.public_id == p_old["import_id"])) is not None
        finally:
            engine.dispose()


def test_worker_claims_only_matching_namespace_classification_and_recovers_expired_lease(
    sales_pg_env: SalesPgTestContext,
) -> None:
    admin = _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="ns_worker_admin",
        display_name="Namespace Worker Admin",
        password="NsWorkerAdminPass#2026!",
        is_admin=True,
    )
    assert admin is not None

    settings_a = replace(
        sales_pg_env.settings,
        sales_default_namespace="ns_alpha",
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        lakehouse_dir=sales_pg_env.settings.lakehouse_dir / "ns_alpha",
        metadata_dir=sales_pg_env.settings.metadata_dir / "ns_alpha",
        quality_dir=sales_pg_env.settings.quality_dir / "ns_alpha",
    )
    settings_b = replace(
        sales_pg_env.settings,
        sales_default_namespace="ns_beta",
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        lakehouse_dir=sales_pg_env.settings.lakehouse_dir / "ns_beta",
        metadata_dir=sales_pg_env.settings.metadata_dir / "ns_beta",
        quality_dir=sales_pg_env.settings.quality_dir / "ns_beta",
    )
    settings_alpha_real = replace(
        settings_a,
        sales_default_classification="REAL_DATA",
        sales_provenance_confirmed_by="qa_reviewer",
    )

    csv_b = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "ORD-B1,2026-11-20,SKU-B1,Sản phẩm B,Đồ uống,2,35000,Tại cửa hàng,VND\n"
    )
    csv_a = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        "ORD-A1,2026-11-20,SKU-A1,Sản phẩm A,Đồ uống,3,40000,Tại cửa hàng,VND\n"
    )

    from app.modules.auth.models import AuthUser
    from app.modules.auth.schemas import AuthUserPublic
    from app.modules.sales.schemas import SalesImportPreviewRequest
    from app.modules.sales.service import create_import_preview, enqueue_import_commit

    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            admin_row = session.scalar(select(AuthUser).where(AuthUser.id == admin))
            assert admin_row is not None
            actor = AuthUserPublic.model_validate(admin_row)
            prev_b = create_import_preview(
                session,
                settings=settings_b,
                current_user=actor,
                payload=SalesImportPreviewRequest(filename="b.csv", csv_text=csv_b, source_confirmed=True),
            )
            enqueue_import_commit(
                session,
                settings=settings_b,
                current_user=actor,
                import_public_id=prev_b.import_id,
            )

            prev_a = create_import_preview(
                session,
                settings=settings_a,
                current_user=actor,
                payload=SalesImportPreviewRequest(filename="a.csv", csv_text=csv_a, source_confirmed=True),
            )
            enqueue_import_commit(
                session,
                settings=settings_a,
                current_user=actor,
                import_public_id=prev_a.import_id,
            )

        # Worker A must NOT claim Worker B's queued job; it claims only ns_alpha job.
        worker_a = SalesImportWorker(lambda: settings_a, worker_id="worker_alpha")
        worker_alpha_real = SalesImportWorker(lambda: settings_alpha_real, worker_id="worker_alpha_real")
        assert worker_alpha_real.run_once(settings_alpha_real) is False

        # Simulate expired lease on job A while job B stays QUEUED ahead of it by id
        with Session(engine) as session:
            batch_b = session.scalar(select(SalesImportBatch).where(SalesImportBatch.public_id == prev_b.import_id))
            batch_a = session.scalar(select(SalesImportBatch).where(SalesImportBatch.public_id == prev_a.import_id))
            assert batch_b is not None and batch_a is not None
            job_b = session.scalar(select(SalesImportJob).where(SalesImportJob.batch_id == batch_b.id))
            job_a = session.scalar(select(SalesImportJob).where(SalesImportJob.batch_id == batch_a.id))
            assert job_b is not None and job_a is not None
            job_a.status = "RUNNING"
            job_a.lease_expires_at = datetime.now(timezone.utc) - timedelta(minutes=2)
            session.commit()

        # Worker A skips queued job B and recovers expired-lease job A
        assert worker_a.run_once(settings_a) is True
        assert worker_a.run_once(settings_a) is False

        with Session(engine) as session:
            batch_b = session.scalar(select(SalesImportBatch).where(SalesImportBatch.public_id == prev_b.import_id))
            batch_a = session.scalar(select(SalesImportBatch).where(SalesImportBatch.public_id == prev_a.import_id))
            assert batch_a is not None and batch_b is not None
            assert batch_a.import_status == "COMMITTED"
            assert batch_a.publish_status == "PUBLISHED"
            assert batch_b.import_status == "QUEUED"
            assert batch_b.publish_status == "PENDING"

        # Worker B now claims and finishes its own job cleanly
        worker_b = SalesImportWorker(lambda: settings_b, worker_id="worker_beta")
        assert worker_b.run_once(settings_b) is True
        with Session(engine) as session:
            orders_a = session.scalars(select(SalesOrder).where(SalesOrder.source_namespace == "ns_alpha")).all()
            orders_b = session.scalars(select(SalesOrder).where(SalesOrder.source_namespace == "ns_beta")).all()
            assert len(orders_a) == 1 and orders_a[0].total_revenue == 120_000
            assert len(orders_b) == 1 and orders_b[0].total_revenue == 70_000
    finally:
        engine.dispose()
