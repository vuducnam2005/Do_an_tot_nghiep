from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
import shutil

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import LakehouseRetentionProtectedError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.schemas import LineageRecord
from app.main import app
from app.ml.source import pin_active_snapshot
from app.ml.training import run_training_pipeline
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.lakehouse.schemas import ActivateSnapshotRequest
from app.modules.lakehouse.service import (
    activate_snapshot,
    assert_cannot_delete_protected_snapshot,
)
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.worker import SalesImportWorker
from app.modules.sources.service import _commit_canonical_csv_in_tx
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
        with Session(engine) as session:
            user = AuthUser(
                username=username,
                display_name=username.replace("_", " ").title(),
                password_hash=hash_password(password),
                is_active=True,
                is_admin=(role == "admin"),
                role=role,
                location_access_mode=location_access_mode,
                must_change_password=False,
            )
            session.add(user)
            session.commit()
            return int(user.id)
    finally:
        engine.dispose()


def _login_hdrs(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _import_and_publish_csv(
    ctx: SalesPgTestContext,
    *,
    settings,
    actor_user_id: int,
    csv_text: str,
    filename: str,
) -> None:
    profile = resolve_sales_source_profile(settings, None)
    engine = create_engine(ctx.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            _commit_canonical_csv_in_tx(
                session,
                settings=settings,
                profile=profile,
                actor_user_id=actor_user_id,
                csv_text=csv_text,
                source_filename=filename,
            )
            session.commit()
    finally:
        engine.dispose()
    SalesImportWorker(lambda: settings).run_once(settings)


def test_migration_0012_downgrade_upgrade_and_bronze_immutable_constraint(
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            tables_head = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "lakehouse_retention_policies" in tables_head
            assert "lakehouse_governance_events" in tables_head

            # Verify DB check constraint strictly forbids keep_bronze_immutable = false
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        """
                        INSERT INTO lakehouse_retention_policies
                            (public_id, source_namespace, min_retain_versions, min_retain_days, keep_bronze_immutable)
                        VALUES ('lpol_bad_bronze', 'ns_test', 3, 7, false)
                        """
                    )
                )
            conn.rollback()

            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            command.downgrade(cfg, "20261124_0011")
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "lakehouse_retention_policies" not in tables_down
            assert "lakehouse_governance_events" not in tables_down

            command.upgrade(cfg, "head")
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "lakehouse_retention_policies" in tables_up
            assert "lakehouse_governance_events" in tables_up
    finally:
        engine.dispose()


def test_as_of_consistency_atomic_rollback_forecast_stale_guard_and_retention_protection(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    isolated_models_dir = tmp_path / "isolated_models"
    test_settings = replace(
        sales_pg_env.settings,
        forecast_models_dir=isolated_models_dir,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: test_settings

    try:
        admin_id = _create_user(
            sales_pg_env.scoped_dsn,
            username="lake_admin",
            role="admin",
            password="LakeAdminPass#2026",
        )
        _create_user(
            sales_pg_env.scoped_dsn,
            username="lake_analyst",
            role="analyst",
            password="LakeAnalystPass#2026",
        )
        _create_user(
            sales_pg_env.scoped_dsn,
            username="lake_viewer",
            role="viewer",
            password="LakeViewerPass#2026",
        )
        scoped_mgr_id = _create_user(
            sales_pg_env.scoped_dsn,
            username="lake_scoped_mgr",
            role="manager",
            password="LakeManagerPass#2026",
            location_access_mode="SCOPED",
        )

        # Configure one mapped location for SCOPED manager ("Online" -> Chi nhánh Online)
        eng = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(eng) as s:
                ns = test_settings.sales_default_namespace
                loc_online = OrgLocation(
                    public_id="loc_0123456789abcdef0001",
                    source_namespace=ns,
                    location_code="CN-ONLINE",
                    location_name="Chi nhánh Trực tuyến",
                    location_type="ONLINE",
                    status="ACTIVE",
                    is_system_unknown=False,
                )
                loc_store = OrgLocation(
                    public_id="loc_0123456789abcdef0002",
                    source_namespace=ns,
                    location_code="CN-QUAY",
                    location_name="Cửa hàng Tại quầy",
                    location_type="STORE",
                    status="ACTIVE",
                    is_system_unknown=False,
                )
                s.add_all([loc_online, loc_store])
                s.flush()
                s.add(
                    OrgChannelLocationMapping(
                        public_id="map_0123456789abcdef0001",
                        source_namespace=ns,
                        legacy_channel="Online",
                        location_id=loc_online.id,
                        mapping_status="VERIFIED",
                    )
                )
                s.add(
                    UserLocationMembership(
                        user_id=scoped_mgr_id,
                        source_namespace=ns,
                        location_id=loc_online.id,
                    )
                )
                s.commit()
        finally:
            eng.dispose()

        # Batch 1: 90 continuous days -> Snapshot v1 (Online + Tại quầy)
        batch1_lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
        start_day = date(2026, 8, 15)
        for i in range(90):
            d = (start_day + timedelta(days=i)).isoformat()
            ch = "Online" if i % 2 == 0 else "Tại quầy"
            batch1_lines.append(
                f"LK-B1-{i:03d},{d},SP-{(i % 3) + 1},Cà phê Hạt {(i % 3) + 1},Đồ uống,2,60000,{ch}"
            )
        _import_and_publish_csv(
            sales_pg_env,
            settings=test_settings,
            actor_user_id=admin_id,
            csv_text="\n".join(batch1_lines) + "\n",
            filename="batch_v1.csv",
        )

        paths = PipelinePaths.from_settings(test_settings)
        manifest_v1 = LineageRecord.model_validate_json(
            paths.published_gold_manifest_path.read_text(encoding="utf-8")
        )
        snap_v1_id = str(manifest_v1.snapshot_id)

        # Batch 2: 5 new days -> Snapshot v2 (adds 5 * 200,000 = 1,000,000 VND)
        batch2_lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
        for j in range(5):
            d = (start_day + timedelta(days=90 + j)).isoformat()
            batch2_lines.append(
                f"LK-B2-{j:03d},{d},SP-NEW,Trà Ô Long Đặc Biệt,Trà,2,100000,Online"
            )
        _import_and_publish_csv(
            sales_pg_env,
            settings=test_settings,
            actor_user_id=admin_id,
            csv_text="\n".join(batch2_lines) + "\n",
            filename="batch_v2.csv",
        )
        manifest_v2 = LineageRecord.model_validate_json(
            paths.published_gold_manifest_path.read_text(encoding="utf-8")
        )
        snap_v2_id = str(manifest_v2.snapshot_id)
        assert snap_v2_id != snap_v1_id

        # Train ML forecast model on active Snapshot v2 in isolated_models_dir
        pinned_v2 = pin_active_snapshot(test_settings)
        run_training_pipeline(
            source_path=pinned_v2.daily_parquet,
            models_dir=isolated_models_dir,
            preferred_model="auto",
            missing_day_policy="reject",
            source_snapshot=pinned_v2,
            settings=test_settings,
        )

        with TestClient(app) as client:
            admin_hdr = _login_hdrs(client, "lake_admin", "LakeAdminPass#2026")
            analyst_hdr = _login_hdrs(client, "lake_analyst", "LakeAnalystPass#2026")
            viewer_hdr = _login_hdrs(client, "lake_viewer", "LakeViewerPass#2026")
            scoped_hdr = _login_hdrs(client, "lake_scoped_mgr", "LakeManagerPass#2026")

            # Viewer denied; Analyst read-only allowed
            assert client.get("/api/v1/lakehouse/snapshots", headers=viewer_hdr).status_code == 403
            snaps_resp = client.get("/api/v1/lakehouse/snapshots", headers=analyst_hdr)
            assert snaps_resp.status_code == 200
            snaps_json = snaps_resp.json()
            assert snaps_json["active_snapshot_id"] == snap_v2_id
            assert snaps_json["architecture"]["forecast_alignment_status"] == "ALIGNED"
            assert len(snaps_json["items"]) == 2

            # As-Of read on historical v1 compared against v2: internally consistent across summary/daily/products/categories
            as_of_v1 = client.get(
                f"/api/v1/lakehouse/snapshots/{snap_v1_id}/as-of?compare_with={snap_v2_id}",
                headers=analyst_hdr,
            )
            assert as_of_v1.status_code == 200
            as_of_data = as_of_v1.json()
            rev_v1 = 90 * 120000
            rev_v2 = rev_v1 + 5 * 200000
            assert as_of_data["summary"]["total_revenue"] == rev_v1
            assert sum(p["revenue"] for p in as_of_data["daily_trend"]) == rev_v1
            assert sum(c["revenue"] for c in as_of_data["categories"]) == rev_v1
            assert as_of_data["comparison"]["revenue_delta"] == -1_000_000

            # SCOPED manager as-of read sees ONLY Online channel orders (45 days * 120,000), and CANNOT promote/rollback
            scoped_as_of = client.get(
                f"/api/v1/lakehouse/snapshots/{snap_v1_id}/as-of",
                headers=scoped_hdr,
            )
            assert scoped_as_of.status_code == 200
            assert scoped_as_of.json()["applied_location_scope"] == "SCOPED"
            assert scoped_as_of.json()["summary"]["total_revenue"] == 45 * 120000

            scoped_act = client.post(
                f"/api/v1/lakehouse/snapshots/{snap_v1_id}/activate",
                headers=scoped_hdr,
                json={"reason": "Thử rollback từ tài khoản giới hạn chi nhánh"},
            )
            assert scoped_act.status_code == 403
            assert scoped_act.json()["error_code"] == "LOCATION_ACCESS_DENIED"

            # Analyst blocked from mutating snapshots
            assert (
                client.post(
                    f"/api/v1/lakehouse/snapshots/{snap_v1_id}/activate",
                    headers=analyst_hdr,
                    json={"reason": "Analyst không có quyền manage"},
                ).status_code
                == 403
            )

            # Atomic rollback safety: simulated crash after pointer swap restores exact v2 manifest bytes
            v2_manifest_bytes_before = paths.published_gold_manifest_path.read_bytes()
            eng2 = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                with Session(eng2) as fail_session:
                    admin_pub = AuthUserPublic(
                        id=admin_id,
                        username="lake_admin",
                        display_name="Lake Admin",
                        is_admin=True,
                        role="admin",
                        must_change_password=False,
                        permissions=list(ROLE_PERMISSIONS["admin"]),
                    )
                    with pytest.raises(RuntimeError, match="Simulated failure"):
                        activate_snapshot(
                            fail_session,
                            settings=test_settings,
                            current_user=admin_pub,
                            snapshot_ref=snap_v1_id,
                            payload=ActivateSnapshotRequest(reason="Kiểm tra khôi phục lỗi DB"),
                            fail_before_db_commit_for_test=True,
                        )
            finally:
                eng2.dispose()
            assert paths.published_gold_manifest_path.read_bytes() == v2_manifest_bytes_before

            # Real Rollback (v2 -> v1): active analytics switches to v1 AND Forecast model becomes SOURCE_MISMATCH!
            rb_resp = client.post(
                f"/api/v1/lakehouse/snapshots/{snap_v1_id}/activate",
                headers=admin_hdr,
                json={
                    "reason": "Khôi phục về phiên chụp v1 để đối soát",
                    "expected_active_snapshot_id": snap_v2_id,
                },
            )
            assert rb_resp.status_code == 200, rb_resp.text
            rb_json = rb_resp.json()
            assert rb_json["action"] == "ROLLED_BACK"
            assert rb_json["forecast_alignment_status"] == "SOURCE_MISMATCH"

            # Verify live /analytics/overview reads v1 AND /forecast/status + /forecast/latest enforce stale model guard!
            ov_after_rb = client.get("/api/v1/analytics/overview", headers=admin_hdr)
            assert ov_after_rb.status_code == 200
            assert ov_after_rb.json()["total_revenue"] == rev_v1

            fc_status_stale = client.get("/api/v1/forecast/status", headers=admin_hdr)
            assert fc_status_stale.status_code == 200
            assert fc_status_stale.json()["status"] == "SOURCE_MISMATCH"
            assert client.get("/api/v1/forecast/latest", headers=admin_hdr).status_code == 503

            # Retention Protection while v1 is ACTIVE and v2 is REFERENCED_BY_FORECAST:
            # Create a 90-day-old unreferenced clone snapshot v0 to verify selective cleanup without touching Bronze!
            old_run_id = "gold_20250101T000000000000Z_0000aabb"
            old_ver_rel = f"gold/versions/{old_run_id}"
            assert manifest_v1.gold_version_dir_relpath is not None
            shutil.copytree(
                paths.lakehouse_dir / manifest_v1.gold_version_dir_relpath,
                paths.lakehouse_dir / old_ver_rel,
            )
            old_datasets = [
                ds.model_copy(
                    update={
                        "parquet_relpath": f"{old_ver_rel}/{ds.dataset_name}.parquet"
                        if ds.parquet_relpath
                        else None
                    }
                )
                for ds in manifest_v1.datasets
            ]
            manifest_v0 = manifest_v1.model_copy(
                update={
                    "gold_run_id": old_run_id,
                    "snapshot_id": "snap_0000000000000000old0",
                    "snapshot_version": 0,
                    "gold_version_dir_relpath": old_ver_rel,
                    "published_at": datetime.now(timezone.utc) - timedelta(days=90),
                    "datasets": old_datasets,
                }
            )
            (paths.lineage_dir / f"{old_run_id}.json").write_text(
                manifest_v0.model_dump_json(indent=2),
                encoding="utf-8",
            )

            pol_put = client.put(
                "/api/v1/lakehouse/retention-policy",
                headers=admin_hdr,
                json={"min_retain_versions": 2, "min_retain_days": 7, "notes": "Giữ 2 bản mới nhất"},
            )
            assert pol_put.status_code == 200

            plan_resp = client.get("/api/v1/lakehouse/retention-plan", headers=admin_hdr)
            assert plan_resp.status_code == 200
            plan_data = plan_resp.json()
            assert plan_data["bronze_batches_protected_count"] >= 2
            assert plan_data["eligible_cleanup_count"] == 1
            by_snap = {c["snapshot_id"]: c for c in plan_data["candidates"]}
            assert "ACTIVE_SNAPSHOT" in by_snap[snap_v1_id]["protection_reasons"]
            assert "REFERENCED_BY_FORECAST" in by_snap[snap_v2_id]["protection_reasons"]
            assert by_snap["snap_0000000000000000old0"]["status"] == "ELIGIBLE_FOR_CLEANUP"

            # Explicit protection guard blocks deleting v1 or v2
            eng3 = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                with Session(eng3) as check_s:
                    for protected_id in (snap_v1_id, snap_v2_id):
                        with pytest.raises(LakehouseRetentionProtectedError):
                            assert_cannot_delete_protected_snapshot(
                                check_s,
                                settings=test_settings,
                                snapshot_ref=protected_id,
                            )
            finally:
                eng3.dispose()

            bronze_files_before = sorted(
                p.relative_to(paths.lakehouse_dir).as_posix()
                for p in (paths.lakehouse_dir / "bronze").rglob("*")
                if p.is_file()
            )
            assert len(bronze_files_before) >= 2

            # Dry run leaves v0 on disk; apply removes ONLY v0 and keeps Bronze 100% intact
            dry_resp = client.post(
                "/api/v1/lakehouse/retention-plan/apply",
                headers=admin_hdr,
                json={"dry_run": True, "reason": "Chạy thử nghiệm thu hồi phiên bản cũ"},
            )
            assert dry_resp.status_code == 200
            assert (paths.lakehouse_dir / old_ver_rel).is_dir()

            exec_resp = client.post(
                "/api/v1/lakehouse/retention-plan/apply",
                headers=admin_hdr,
                json={"dry_run": False, "reason": "Thu hồi phiên bản v0 không còn tham chiếu"},
            )
            assert exec_resp.status_code == 200
            assert exec_resp.json()["removed_snapshot_ids"] == ["snap_0000000000000000old0"]
            assert not (paths.lakehouse_dir / old_ver_rel).exists()
            assert (paths.lakehouse_dir / str(manifest_v1.gold_version_dir_relpath)).is_dir()
            assert (paths.lakehouse_dir / str(manifest_v2.gold_version_dir_relpath)).is_dir()

            bronze_files_after = sorted(
                p.relative_to(paths.lakehouse_dir).as_posix()
                for p in (paths.lakehouse_dir / "bronze").rglob("*")
                if p.is_file()
            )
            assert bronze_files_after == bronze_files_before

            # Re-promote (v1 -> v2) restores Forecast READY / ALIGNED
            prom_resp = client.post(
                f"/api/v1/lakehouse/snapshots/{snap_v2_id}/activate",
                headers=admin_hdr,
                json={"reason": "Kích hoạt lại phiên bản v2 khớp dự báo"},
            )
            assert prom_resp.status_code == 200
            assert prom_resp.json()["action"] == "PROMOTED"
            assert prom_resp.json()["forecast_alignment_status"] == "ALIGNED"
            assert client.get("/api/v1/forecast/status", headers=admin_hdr).json()["status"] == "READY"

            gov_events = client.get("/api/v1/lakehouse/governance-events", headers=admin_hdr)
            assert gov_events.status_code == 200
            ev_types = [e["event_type"] for e in gov_events.json()]
            assert "SNAPSHOT_ROLLED_BACK" in ev_types
            assert "SNAPSHOT_PROMOTED" in ev_types
            assert "RETENTION_CLEANUP_EXECUTED" in ev_types
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
