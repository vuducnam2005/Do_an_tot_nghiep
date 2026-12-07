"""PostgreSQL integration tests for LAKE-72: advanced lakehouse lifecycle, pinned compatibility,
isolated Iceberg fail-closed guard, non-destructive compaction, schema evolution, multi-source
versioned semantics, backfill/rollback, concurrent publish, retention refs, and restore evidence."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import LakehouseRetentionProtectedError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import compute_file_sha256
from app.data_pipeline.schemas import LineageRecord
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.lakehouse.schemas import ActivateSnapshotRequest
from app.modules.lakehouse.service import (
    activate_snapshot,
    assert_cannot_delete_protected_snapshot,
)
from app.modules.organization.models import OrgLocation, UserLocationMembership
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


def _import_and_publish(
    ctx: SalesPgTestContext,
    *,
    settings,
    actor_user_id: int,
    csv_text: str,
    filename: str,
) -> LineageRecord:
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
    paths = PipelinePaths.from_settings(settings)
    return LineageRecord.model_validate_json(
        paths.published_gold_manifest_path.read_text(encoding="utf-8")
    )


def _build_csv(prefix: str, start: date, days: int, unit_price: int = 75000) -> str:
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    for i in range(days):
        d = (start + timedelta(days=i)).isoformat()
        ch = "Online" if i % 2 == 0 else "Tại quầy"
        lines.append(
            f"{prefix}-{i:03d},{d},SP-{(i % 3) + 1},Trà Sữa Vị {(i % 3) + 1},Đồ uống,2,{unit_price},{ch}"
        )
    return "\n".join(lines) + "\n"


def test_migration_0043_roundtrip_and_unprovisioned_iceberg_db_guards(
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    new_tables = {
        "lakehouse_storage_targets",
        "lakehouse_source_semantics",
        "lakehouse_schema_evolutions",
        "lakehouse_compaction_runs",
        "lakehouse_migration_runs",
    }
    try:
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            tables_head = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert new_tables <= tables_head

            # DB CheckConstraint strictly blocks activating unprovisioned Iceberg target
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        """
                        INSERT INTO lakehouse_storage_targets
                            (public_id, source_namespace, target_code, display_name,
                             environment_scope, table_format, catalog_type,
                             provisioning_status, is_active)
                        VALUES
                            ('ltgt_bad_iceberg', 'ns_bad', 'ISOLATED_ICEBERG_REST_S3',
                             'Fake Iceberg Active', 'ISOLATED_STAGING', 'APACHE_ICEBERG_V2',
                             'ICEBERG_REST_CATALOG', 'NOT_PROVISIONED', true)
                        """
                    )
                )
            conn.rollback()

            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            command.downgrade(cfg, "20261127_0042")
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert new_tables.isdisjoint(tables_down)

            command.upgrade(cfg, "20261128_0043")
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert new_tables <= tables_up
            assert len(tables_up) == len(tables_down) + len(new_tables)

            command.upgrade(cfg, "head")
    finally:
        engine.dispose()


def test_runtime_pin_compatibility_honesty_and_isolated_target_fail_closed_503(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    test_settings = replace(
        sales_pg_env.settings,
        forecast_models_dir=tmp_path / "models_iso",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    prev = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        admin_id = _create_user(
            sales_pg_env.scoped_dsn,
            username="lk72_admin",
            role="admin",
            password="Lake72Admin#2026",
        )
        _create_user(
            sales_pg_env.scoped_dsn,
            username="lk72_analyst",
            role="analyst",
            password="Lake72Analyst#2026",
        )
        _create_user(
            sales_pg_env.scoped_dsn,
            username="lk72_viewer",
            role="viewer",
            password="Lake72Viewer#2026",
        )
        scoped_id = _create_user(
            sales_pg_env.scoped_dsn,
            username="lk72_scoped",
            role="manager",
            password="Lake72Scoped#2026",
            location_access_mode="SCOPED",
        )
        eng = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(eng) as s:
                loc = OrgLocation(
                    public_id="loc_72000000000000000001",
                    source_namespace=test_settings.sales_default_namespace,
                    location_code="CN-72",
                    location_name="Chi nhánh 72",
                    location_type="STORE",
                    status="ACTIVE",
                    is_system_unknown=False,
                )
                s.add(loc)
                s.flush()
                s.add(
                    UserLocationMembership(
                        user_id=scoped_id,
                        source_namespace=test_settings.sales_default_namespace,
                        location_id=loc.id,
                    )
                )
                s.commit()
        finally:
            eng.dispose()

        _import_and_publish(
            sales_pg_env,
            settings=test_settings,
            actor_user_id=admin_id,
            csv_text=_build_csv("L72A", date(2026, 9, 1), 40),
            filename="l72_batch1.csv",
        )

        with TestClient(app) as client:
            admin_hdr = _login_hdrs(client, "lk72_admin", "Lake72Admin#2026")
            analyst_hdr = _login_hdrs(client, "lk72_analyst", "Lake72Analyst#2026")
            viewer_hdr = _login_hdrs(client, "lk72_viewer", "Lake72Viewer#2026")
            scoped_hdr = _login_hdrs(client, "lk72_scoped", "Lake72Scoped#2026")

            # RBAC: viewer denied 403; analyst read-only 200 GET / 403 PUT; scoped manager 403 mutate
            assert client.get("/api/v1/lakehouse/lifecycle/workspace", headers=viewer_hdr).status_code == 403
            assert client.get("/api/v1/lakehouse/overview-summary", headers=viewer_hdr).status_code == 403

            ws_resp = client.get("/api/v1/lakehouse/lifecycle/workspace", headers=analyst_hdr)
            assert ws_resp.status_code == 200, ws_resp.text
            ws = ws_resp.json()
            rt = ws["runtime_compatibility"]
            assert rt["active_engine_mode"] == "LIGHTWEIGHT_LOCAL_DUCKDB_PARQUET"
            assert rt["iceberg_enabled"] is False
            assert rt["spark_enabled"] is False
            assert rt["streaming_enabled"] is False
            assert rt["distributed_catalog_enabled"] is False
            assert rt["object_store_deployed"] is False
            assert rt["all_core_pins_ok"] is True
            assert rt["isolated_compose_present"] is True
            assert rt["duckdb_extensions"]["parquet"] is True
            assert rt["duckdb_extensions"]["iceberg"] is False

            # Analyst blocked from mutating storage target
            assert (
                client.put(
                    "/api/v1/lakehouse/lifecycle/storage-targets",
                    headers=analyst_hdr,
                    json={
                        "target_code": "ISOLATED_ICEBERG_REST_S3",
                        "activate": False,
                        "reason": "Analyst thử sửa đích lưu trữ",
                    },
                ).status_code
                == 403
            )
            # Scoped manager blocked from lifecycle mutation
            assert (
                client.put(
                    "/api/v1/lakehouse/lifecycle/storage-targets",
                    headers=scoped_hdr,
                    json={
                        "target_code": "ISOLATED_ICEBERG_REST_S3",
                        "activate": False,
                        "reason": "Scoped manager thử sửa đích lưu trữ",
                    },
                ).status_code
                == 403
            )

            # Reject forbidden canonical ports (8000 / 20128) & invalid warehouse scheme
            for bad_cat, bad_wh in [
                ("http://127.0.0.1:8000/catalog", "s3://isolated/wh"),
                ("http://127.0.0.1:20128/catalog", "s3://isolated/wh"),
                ("http://127.0.0.1:18181", "file:///etc/passwd"),
            ]:
                bad_r = client.put(
                    "/api/v1/lakehouse/lifecycle/storage-targets",
                    headers=admin_hdr,
                    json={
                        "target_code": "ISOLATED_ICEBERG_REST_S3",
                        "catalog_uri": bad_cat,
                        "warehouse_uri": bad_wh,
                        "activate": False,
                        "reason": "Kiểm tra chặn cổng canonical và đường dẫn không hợp lệ",
                    },
                )
                assert bad_r.status_code == 422, bad_r.text

            # Save valid isolated target blueprint (activate=False) -> PREFLIGHT_BLOCKED honestly
            save_r = client.put(
                "/api/v1/lakehouse/lifecycle/storage-targets",
                headers=admin_hdr,
                json={
                    "target_code": "ISOLATED_ICEBERG_REST_S3",
                    "catalog_uri": "http://127.0.0.1:18181",
                    "warehouse_uri": "s3://retail-lakehouse-isolated/warehouse",
                    "activate": False,
                    "run_preflight": True,
                    "reason": "Khai báo cấu hình đích tách biệt để kiểm tra tiền điều kiện",
                },
            )
            assert save_r.status_code == 200, save_r.text
            saved = save_r.json()
            assert saved["provisioning_status"] == "PREFLIGHT_BLOCKED"
            assert saved["is_active"] is False
            assert any("pyiceberg" in m for m in saved["missing_prerequisites"])

            # Attempting activate=True on unprovisioned Iceberg FAILS CLOSED 503!
            act_r = client.put(
                "/api/v1/lakehouse/lifecycle/storage-targets",
                headers=admin_hdr,
                json={
                    "target_code": "ISOLATED_ICEBERG_REST_S3",
                    "catalog_uri": "http://127.0.0.1:18181",
                    "warehouse_uri": "s3://retail-lakehouse-isolated/warehouse",
                    "activate": True,
                    "reason": "Thử bật đích tách biệt khi chưa cấp phát hạ tầng",
                },
            )
            assert act_r.status_code == 503, act_r.text
            assert act_r.json()["error_code"] == "LAKEHOUSE_UPGRADE_INFRA_NOT_PROVISIONED"
    finally:
        app.dependency_overrides = prev


def test_partitioned_compaction_schema_evolution_semantics_backfill_and_rollback(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    test_settings = replace(
        sales_pg_env.settings,
        forecast_models_dir=tmp_path / "models_cmp",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    prev = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        admin_id = _create_user(
            sales_pg_env.scoped_dsn,
            username="lk72_ops",
            role="admin",
            password="Lake72Ops#2026",
        )
        m1 = _import_and_publish(
            sales_pg_env,
            settings=test_settings,
            actor_user_id=admin_id,
            csv_text=_build_csv("L72C", date(2026, 8, 20), 45, unit_price=80000),
            filename="l72_cmp.csv",
        )
        paths = PipelinePaths.from_settings(test_settings)
        manifest_sha_before = compute_file_sha256(paths.published_gold_manifest_path)
        bronze_before = {
            p.relative_to(paths.lakehouse_dir).as_posix(): compute_file_sha256(p)
            for p in (paths.lakehouse_dir / "bronze").rglob("*")
            if p.is_file()
        }

        with TestClient(app) as client:
            hdr = _login_hdrs(client, "lk72_ops", "Lake72Ops#2026")

            # 1. Dry-run then real non-destructive partitioned compaction (YEAR_MONTH, ZSTD)
            dry_c = client.post(
                "/api/v1/lakehouse/lifecycle/compaction-runs",
                headers=hdr,
                json={
                    "partition_granularity": "YEAR_MONTH",
                    "compression_codec": "ZSTD",
                    "dry_run": True,
                    "reason": "Kiểm tra thử kế hoạch phân vùng theo tháng",
                },
            )
            assert dry_c.status_code == 200, dry_c.text
            assert dry_c.json()["status"] == "DRY_RUN_PLANNED"
            assert dry_c.json()["partitions_written"] == 3  # Aug, Sep, Oct 2026

            real_c = client.post(
                "/api/v1/lakehouse/lifecycle/compaction-runs",
                headers=hdr,
                json={
                    "partition_granularity": "YEAR_MONTH",
                    "compression_codec": "ZSTD",
                    "dry_run": False,
                    "reason": "Thực thi nén gộp phân vùng theo tháng không phá hủy",
                },
            )
            assert real_c.status_code == 200, real_c.text
            cj = real_c.json()
            assert cj["status"] == "SUCCEEDED"
            assert cj["rows_verified"] == 45
            assert cj["revenue_verified"] == 45 * 2 * 80000
            assert cj["canonical_untouched"] is True
            assert cj["manifest_sha256"]

            # Verify canonical Gold manifest and Bronze files are 100% byte-identical!
            assert compute_file_sha256(paths.published_gold_manifest_path) == manifest_sha_before
            bronze_after = {
                p.relative_to(paths.lakehouse_dir).as_posix(): compute_file_sha256(p)
                for p in (paths.lakehouse_dir / "bronze").rglob("*")
                if p.is_file()
            }
            assert bronze_after == bronze_before

            # 2. Multi-source versioned semantics v1 -> v2 aligned with quality/overview
            sem_r = client.post(
                "/api/v1/lakehouse/lifecycle/source-semantics",
                headers=hdr,
                json={
                    "dedup_strategy": "ORDER_PRODUCT_LAST_WRITE_WINS",
                    "cancellation_policy": "EXCLUDE_CANCELLED",
                    "currency_policy": "SINGLE_CURRENCY_VND",
                    "late_arrival_mode": "WATERMARK_REBUILD_SNAPSHOT",
                    "change_summary": "Chốt quy tắc đa nguồn ưu tiên bản cập nhật mới nhất khi đồng bộ POS/CDC",
                },
            )
            assert sem_r.status_code == 200, sem_r.text
            assert sem_r.json()["semantics_version"] == 2
            assert sem_r.json()["status"] == "ACTIVE"

            ov_lake = client.get("/api/v1/lakehouse/overview-summary", headers=hdr).json()
            ov_qual = client.get("/api/v1/quality/overview", headers=hdr).json()
            assert ov_lake["source_namespace"] == ov_qual["source_namespace"]
            assert ov_lake["active_snapshot_id"] == m1.snapshot_id
            assert ov_lake["semantics_version"] == 2
            assert ov_lake["semantics_aligned_with_contracts"] is True

            # 3. Schema Evolution: additive approved cleanly; breaking blocked without migration_plan_ref
            add_prop = client.post(
                "/api/v1/lakehouse/lifecycle/schema-evolutions",
                headers=hdr,
                json={
                    "dataset_id": "daily_revenue",
                    "compatibility_mode": "BACKWARD_COMPATIBLE",
                    "proposed_columns": [
                        {"column_name": "date", "storage_type": "DATE", "nullable": False},
                        {"column_name": "revenue", "storage_type": "BIGINT", "nullable": False},
                        {"column_name": "order_count", "storage_type": "BIGINT", "nullable": False},
                        {"column_name": "quantity_sold", "storage_type": "BIGINT", "nullable": False},
                        {"column_name": "data_classification", "storage_type": "VARCHAR", "nullable": False},
                        {"column_name": "silver_run_id", "storage_type": "VARCHAR", "nullable": False},
                        {"column_name": "bronze_batch_id", "storage_type": "VARCHAR", "nullable": False},
                        {"column_name": "discount_total", "storage_type": "BIGINT", "nullable": True},
                    ],
                    "change_summary": "Bổ sung cột tổng chiết khấu tùy chọn tương thích ngược",
                },
            )
            assert add_prop.status_code == 200, add_prop.text
            add_ev = add_prop.json()
            assert add_ev["compatibility_result"] == "ADDITIVE_COMPATIBLE"
            assert add_ev["added_columns"] == ["discount_total"]

            app_add = client.post(
                f"/api/v1/lakehouse/lifecycle/schema-evolutions/{add_ev['evolution_id']}/decide",
                headers=hdr,
                json={"decision": "APPROVE", "review_note": "Tương thích ngược, phê duyệt v1"},
            )
            assert app_add.status_code == 200, app_add.text
            assert app_add.json()["status"] == "APPROVED"

            # Breaking evolution (drops order_count) without migration_plan_ref -> blocked 409!
            brk_prop = client.post(
                "/api/v1/lakehouse/lifecycle/schema-evolutions",
                headers=hdr,
                json={
                    "dataset_id": "daily_revenue",
                    "compatibility_mode": "BACKWARD_COMPATIBLE",
                    "proposed_columns": [
                        {"column_name": "date", "storage_type": "DATE", "nullable": False},
                        {"column_name": "revenue", "storage_type": "BIGINT", "nullable": False},
                        {"column_name": "quantity_sold", "storage_type": "BIGINT", "nullable": False},
                        {"column_name": "data_classification", "storage_type": "VARCHAR", "nullable": False},
                        {"column_name": "silver_run_id", "storage_type": "VARCHAR", "nullable": False},
                        {"column_name": "bronze_batch_id", "storage_type": "VARCHAR", "nullable": False},
                        {"column_name": "discount_total", "storage_type": "BIGINT", "nullable": True},
                    ],
                    "change_summary": "Đề xuất bỏ cột order_count để kiểm tra cổng chặn phá vỡ",
                },
            )
            assert brk_prop.status_code == 200, brk_prop.text
            brk_ev = brk_prop.json()
            assert brk_ev["compatibility_result"] == "BREAKING_INCOMPATIBLE"
            assert "order_count" in brk_ev["removed_columns"]

            blk_dec = client.post(
                f"/api/v1/lakehouse/lifecycle/schema-evolutions/{brk_ev['evolution_id']}/decide",
                headers=hdr,
                json={"decision": "APPROVE", "review_note": "Thử duyệt thiếu kế hoạch chuyển đổi"},
            )
            assert blk_dec.status_code == 409, blk_dec.text
            assert blk_dec.json()["error_code"] == "SCHEMA_BREAKING_REQUIRES_MIGRATION_PLAN"

            # 4. Migration: shadow verify + staged backfill + honest Iceberg preflight + safe rollback
            shadow_r = client.post(
                "/api/v1/lakehouse/lifecycle/migrations",
                headers=hdr,
                json={
                    "target_code": "LOCAL_DUCKDB_PARQUET",
                    "operation_type": "DUAL_WRITE_SHADOW_VERIFY",
                    "dry_run": False,
                    "reason": "Đối chiếu song song bảng tổng hợp và phân vùng đã nén gộp",
                },
            )
            assert shadow_r.status_code == 200, shadow_r.text
            assert shadow_r.json()["status"] == "SUCCEEDED"
            assert shadow_r.json()["parity_verified"] is True

            bf_r = client.post(
                "/api/v1/lakehouse/lifecycle/migrations",
                headers=hdr,
                json={
                    "target_code": "LOCAL_DUCKDB_PARQUET",
                    "operation_type": "BACKFILL_REBUILD_STAGING",
                    "dry_run": False,
                    "backfill_start_date": "2026-09-01",
                    "backfill_end_date": "2026-09-15",
                    "reason": "Tái dựng lát lịch sử tháng 9 cô lập phục vụ kiểm chứng",
                },
            )
            assert bf_r.status_code == 200, bf_r.text
            bf_id = bf_r.json()["migration_id"]
            assert bf_r.json()["status"] == "SUCCEEDED"
            assert bf_r.json()["checksum_sha256"]

            ice_pf = client.post(
                "/api/v1/lakehouse/lifecycle/migrations",
                headers=hdr,
                json={
                    "target_code": "ISOLATED_ICEBERG_REST_S3",
                    "operation_type": "ICEBERG_TARGET_PREFLIGHT",
                    "dry_run": True,
                    "reason": "Kiểm tra tiền điều kiện hạ tầng tách biệt trước nâng cấp",
                },
            )
            assert ice_pf.status_code == 200, ice_pf.text
            assert ice_pf.json()["status"] == "BLOCKED_INFRA_NOT_PROVISIONED"
            assert ice_pf.json()["parity_verified"] is False
            assert ice_pf.json()["duckdb_local_compatible"] is True

            # Roll back staged backfill cleanly to local DuckDB mode
            rb_r = client.post(
                f"/api/v1/lakehouse/lifecycle/migrations/{bf_id}/rollback",
                headers=hdr,
                json={"reason": "Hoàn nguyên lát backfill cô lập về chế độ cục bộ chuẩn"},
            )
            assert rb_r.status_code == 200, rb_r.text
            assert rb_r.json()["status"] == "ROLLED_BACK"
            assert rb_r.json()["duckdb_local_compatible"] is True
            assert compute_file_sha256(paths.published_gold_manifest_path) == manifest_sha_before
    finally:
        app.dependency_overrides = prev


def test_concurrent_publish_retention_refs_and_live_backup_restore_evidence(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    test_settings = replace(
        sales_pg_env.settings,
        forecast_models_dir=tmp_path / "models_conc",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    prev = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        admin_id = _create_user(
            sales_pg_env.scoped_dsn,
            username="lk72_conc",
            role="admin",
            password="Lake72Conc#2026",
        )
        m1 = _import_and_publish(
            sales_pg_env,
            settings=test_settings,
            actor_user_id=admin_id,
            csv_text=_build_csv("C72A", date(2026, 8, 1), 32, unit_price=50000),
            filename="c72_v1.csv",
        )
        m2 = _import_and_publish(
            sales_pg_env,
            settings=test_settings,
            actor_user_id=admin_id,
            csv_text=_build_csv("C72B", date(2026, 9, 5), 5, unit_price=90000),
            filename="c72_v2.csv",
        )
        snap_v1 = str(m1.snapshot_id)
        snap_v2 = str(m2.snapshot_id)

        # 1. Concurrent snapshot activation with same expected_active_snapshot_id: exactly 1 succeeds, 1 gets 409!
        admin_pub = AuthUserPublic(
            id=admin_id,
            username="lk72_conc",
            display_name="Conc Admin",
            is_admin=True,
            role="admin",
            must_change_password=False,
            permissions=list(ROLE_PERMISSIONS["admin"]),
        )

        def _try_rollback(idx: int) -> str:
            eng_t = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                with Session(eng_t) as s:
                    activate_snapshot(
                        s,
                        settings=test_settings,
                        current_user=admin_pub,
                        snapshot_ref=snap_v1,
                        payload=ActivateSnapshotRequest(
                            reason=f"Concurrent worker {idx} rollback to v1",
                            expected_active_snapshot_id=snap_v2,
                        ),
                    )
                    return "OK"
            except Exception as exc:
                return getattr(exc, "error_code", type(exc).__name__)
            finally:
                eng_t.dispose()

        with ThreadPoolExecutor(max_workers=2) as pool_ex:
            f1 = pool_ex.submit(_try_rollback, 1)
            f2 = pool_ex.submit(_try_rollback, 2)
            outcomes = sorted([f1.result(), f2.result()])
        assert outcomes == ["ACTIVE_SNAPSHOT_CHANGED", "OK"], f"Unexpected concurrent outcomes: {outcomes}"

        with TestClient(app) as client:
            hdr = _login_hdrs(client, "lk72_conc", "Lake72Conc#2026")

            # Re-activate v2 cleanly, run compaction on v2, then create real AUDIT-67 backup + isolated restore verify!
            prom = client.post(
                f"/api/v1/lakehouse/snapshots/{snap_v2}/activate",
                headers=hdr,
                json={"reason": "Khôi phục lại phiên bản v2 sau kiểm thử đồng thời"},
            )
            assert prom.status_code == 200, prom.text

            cmp_r = client.post(
                "/api/v1/lakehouse/lifecycle/compaction-runs",
                headers=hdr,
                json={
                    "partition_granularity": "YEAR_MONTH",
                    "compression_codec": "ZSTD",
                    "dry_run": False,
                    "reason": "Gắn tham chiếu nén gộp cho phiên bản v2",
                },
            )
            assert cmp_r.status_code == 200, cmp_r.text

            # Verify retention protection guard blocks deleting compaction-referenced v2
            eng_chk = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                with Session(eng_chk) as s_chk:
                    with pytest.raises(LakehouseRetentionProtectedError):
                        assert_cannot_delete_protected_snapshot(
                            s_chk,
                            settings=test_settings,
                            snapshot_ref=snap_v2,
                        )
            finally:
                eng_chk.dispose()

            # Create real AUDIT-67 backup & verify isolated restore (proves LAKE-72 tables restore cleanly!)
            bk_create = client.post(
                "/api/v1/audit/backups",
                headers=hdr,
                json={
                    "bundle_scope": "FULL_SYSTEM_CONSISTENT",
                    "include_auth_partition": True,
                },
            )
            assert bk_create.status_code == 201, bk_create.text
            bk_id = bk_create.json()["backup_id"]

            bk_verify = client.post(
                f"/api/v1/audit/backups/{bk_id}/verify-restore",
                headers=hdr,
                json={"notes": "Kiểm chứng khôi phục cô lập kèm 5 bảng LAKE-72"},
            )
            assert bk_verify.status_code == 200, bk_verify.text
            assert bk_verify.json()["restore_verification_status"] == "PASSED"

            # Verify live restore evidence surfaces immediately in LAKE-72 workspace & overview-summary!
            ws_after = client.get("/api/v1/lakehouse/lifecycle/workspace", headers=hdr).json()
            assert ws_after["restore_evidence"]["has_backup_manifest"] is True
            assert ws_after["restore_evidence"]["latest_restore_verified"] is True
            assert ws_after["restore_evidence"]["latest_restore_status"] == "PASSED"

            ov_after = client.get("/api/v1/lakehouse/overview-summary", headers=hdr).json()
            assert ov_after["latest_restore_verified"] is True
            assert ov_after["latest_restore_status"] == "PASSED"
    finally:
        app.dependency_overrides = prev
