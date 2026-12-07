from __future__ import annotations

import base64
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import io

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.orm import Session

from app.main import app
from app.modules.sales.models import SalesImportBatch, SalesImportMappingProfile, SalesOrder
from app.modules.sales.worker import SalesImportWorker
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    _create_user_in_schema,
    _login_bearer,
    sales_pg_env,  # noqa: F401
)
from tests.sales.test_xlsx_parser_unit import build_test_xlsx_bytes

pytestmark = pytest.mark.postgres_integration


def test_migration_0009_downgrade_and_upgrade_roundtrip(sales_pg_env: SalesPgTestContext) -> None:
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
            assert "sales_import_mapping_profiles" in inspector.get_table_names(schema=sales_pg_env.schema_name)
            batch_cols = {
                c["name"]
                for c in inspector.get_columns("sales_import_batches", schema=sales_pg_env.schema_name)
            }
            assert {
                "file_format",
                "selected_sheet_name",
                "formula_policy",
                "mapping_profile_id",
                "applied_mapping_json",
                "batch_group_id",
            } <= batch_cols

            command.downgrade(cfg, "20261124_0008")
            inspector_after_down = inspect(conn)
            assert "sales_import_mapping_profiles" not in inspector_after_down.get_table_names(
                schema=sales_pg_env.schema_name
            )

            command.upgrade(cfg, "head")
            inspector_after_up = inspect(conn)
            assert "sales_import_mapping_profiles" in inspector_after_up.get_table_names(
                schema=sales_pg_env.schema_name
            )
    finally:
        engine.dispose()


def test_xlsx_inspect_mapping_profile_preview_commit_worker_and_errors_csv(
    sales_pg_env: SalesPgTestContext,
) -> None:
    _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="sales_admin",
        display_name="Sales Admin",
        password="AdminPassword#2026",
        is_admin=True,
    )
    _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="sales_viewer",
        display_name="Sales Viewer",
        password="ViewerPassword#2026",
        is_admin=False,
    )

    xlsx_valid = build_test_xlsx_bytes(
        [
            ("Meta", [["note"], ["metadata sheet"]]),
            (
                "PosData",
                [
                    ["MaHoaDon", "NgayGiaoDich", "MaSP", "TenSP", "Nhom", "SL", "GiaBan", "Kenh"],
                    ["ORD-XLSX-101", 46350, "SKU-X1", "Áo khoác gió", "Áo khoác", 2, 250000, "Tại quầy"],
                    ["ORD-XLSX-102", 46351, "SKU-X2", "Quần jeans", "Quần", 1, 320000, "Online"],
                ],
            ),
        ],
        date_style_coords={("PosData", 1, 1), ("PosData", 2, 1)},
    )
    xlsx_b64 = base64.b64encode(xlsx_valid).decode("ascii")
    custom_mapping = {
        "MaHoaDon": "order_id",
        "NgayGiaoDich": "order_date",
        "MaSP": "product_id",
        "TenSP": "product_name",
        "Nhom": "category",
        "SL": "quantity",
        "GiaBan": "unit_price",
        "Kenh": "channel",
    }

    with TestClient(app) as client:
        admin_hdrs = _login_bearer(client, username="sales_admin", password="AdminPassword#2026")
        viewer_hdrs = _login_bearer(client, username="sales_viewer", password="ViewerPassword#2026")

        # 1. Inspect sheets & columns
        ins_res = client.post(
            "/api/v1/sales/imports/inspect",
            headers=admin_hdrs,
            json={
                "filename": "pos_nov.xlsx",
                "file_content_base64": xlsx_b64,
                "sheet_name": "PosData",
                "formula_policy": "REJECT",
            },
        )
        assert ins_res.status_code == 200, ins_res.text
        ins_body = ins_res.json()
        assert ins_body["file_format"] == "XLSX"
        assert ins_body["sheet_names"] == ["Meta", "PosData"]
        assert ins_body["selected_sheet_name"] == "PosData"
        assert len(ins_body["sample_rows"]) == 2

        # 2. RBAC: viewer cannot write mapping profile or preview, but can read profiles & errors.csv
        assert (
            client.post(
                "/api/v1/sales/imports/mapping-profiles",
                headers=viewer_hdrs,
                json={
                    "profile_name": "ShouldFail",
                    "file_format": "XLSX",
                    "sheet_name": "PosData",
                    "formula_policy": "REJECT",
                    "column_mapping": custom_mapping,
                },
            ).status_code
            == 403
        )

        # 3. Create + update mapping profile
        mp_res = client.post(
            "/api/v1/sales/imports/mapping-profiles",
            headers=admin_hdrs,
            json={
                "profile_name": "POS Quầy Hàng Chuẩn",
                "file_format": "XLSX",
                "sheet_name": "PosData",
                "formula_policy": "REJECT",
                "column_mapping": custom_mapping,
            },
        )
        assert mp_res.status_code == 201, mp_res.text
        mp_id = mp_res.json()["profile_id"]
        assert mp_id.startswith("smp_")

        put_res = client.put(
            f"/api/v1/sales/imports/mapping-profiles/{mp_id}",
            headers=admin_hdrs,
            json={
                "profile_name": "POS Quầy Hàng Chuẩn v2",
                "file_format": "XLSX",
                "sheet_name": "PosData",
                "formula_policy": "REJECT",
                "column_mapping": custom_mapping,
            },
        )
        assert put_res.status_code == 200, put_res.text
        assert put_res.json()["profile_name"] == "POS Quầy Hàng Chuẩn v2"

        # 4. Suggest mapping requires confirmation
        sug_res = client.post(
            "/api/v1/sales/imports/suggest-mapping",
            headers=admin_hdrs,
            json={"headers": ins_body["headers"], "file_format": "XLSX", "sheet_name": "PosData"},
        )
        assert sug_res.status_code == 200
        assert sug_res.json()["requires_confirmation"] is True

        # 5. Preview + commit XLSX using saved mapping profile
        prev_res = client.post(
            "/api/v1/sales/imports/preview",
            headers=admin_hdrs,
            json={
                "filename": "pos_nov.xlsx",
                "file_content_base64": xlsx_b64,
                "mapping_profile_id": mp_id,
                "source_confirmed": True,
            },
        )
        assert prev_res.status_code == 200, prev_res.text
        prev = prev_res.json()
        assert prev["import_status"] == "PREVIEW_VALID"
        assert prev["file_format"] == "XLSX"
        assert prev["selected_sheet_name"] == "PosData"
        assert prev["mapping_profile_id"] == mp_id
        assert prev["file_checksum_sha256"] == hashlib.sha256(xlsx_valid).hexdigest()

        # Commit concurrently -> both safe, idempotent_replay once
        def _do_commit() -> int:
            return client.post(
                f"/api/v1/sales/imports/{prev['import_id']}/commit",
                headers=admin_hdrs,
                json={},
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool_exec:
            statuses = list(pool_exec.map(lambda _: _do_commit(), range(2)))
        assert statuses == [202, 202]

        worker = SalesImportWorker(lambda: sales_pg_env.settings)
        assert worker.run_once(sales_pg_env.settings) is True

        detail = client.get(f"/api/v1/sales/imports/{prev['import_id']}", headers=viewer_hdrs)
        assert detail.status_code == 200
        djson = detail.json()
        assert djson["batch"]["import_status"] == "COMMITTED"
        assert djson["batch"]["publish_status"] == "PUBLISHED"
        assert djson["batch"]["inserted_orders_count"] == 2

        # Verify raw.xlsx preserved immutably on disk with exact original bytes
        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as s:
                b_row = s.scalar(
                    select(SalesImportBatch).where(SalesImportBatch.public_id == prev["import_id"])
                )
                assert b_row is not None
                assert b_row.raw_artifact_relpath.endswith("raw.xlsx")
                raw_disk = (sales_pg_env.settings.lakehouse_dir / b_row.raw_artifact_relpath).read_bytes()
                assert raw_disk == xlsx_valid
                mp_count = s.query(SalesImportMappingProfile).count()
                assert mp_count == 1
        finally:
            engine.dispose()

        # 6. Create an invalid batch containing CSV formula-injection payload in product_id/order_id & export errors.csv
        bad_csv = (
            "order_id,order_date,product_id,product_name,quantity,unit_price\n"
            "=HYPERLINK(\"http://evil\"),2026-11-24,SKU-ERR,Test,-5,10000\n"
        )
        bad_prev = client.post(
            "/api/v1/sales/imports/preview",
            headers=admin_hdrs,
            json={"filename": "bad_rows.csv", "csv_text": bad_csv, "source_confirmed": True},
        )
        assert bad_prev.status_code == 200
        bad_id = bad_prev.json()["import_id"]
        assert bad_prev.json()["import_status"] == "PREVIEW_INVALID"

        err_csv_res = client.get(f"/api/v1/sales/imports/{bad_id}/errors.csv", headers=viewer_hdrs)
        assert err_csv_res.status_code == 200
        assert err_csv_res.headers["content-type"].startswith("text/csv")
        assert err_csv_res.headers.get("x-content-type-options") == "nosniff"
        raw_text = err_csv_res.content.decode("utf-8-sig")
        rows = list(csv.reader(io.StringIO(raw_text)))
        assert rows[0] == ["row_number", "field_name", "error_code", "message", "order_id_ref", "product_id_ref"]
        assert len(rows) == 2
        # Formula injection prefix escaped cleanly
        assert rows[1][4].startswith("'=")


def test_batch_commit_multi_file_dedup_prevents_double_count(sales_pg_env: SalesPgTestContext) -> None:
    _create_user_in_schema(
        sales_pg_env.scoped_dsn,
        username="batch_admin",
        display_name="Batch Admin",
        password="BatchPassword#2026",
        is_admin=True,
    )
    csv_one = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel\n"
        "ORD-B-1,2026-11-24,SKU-B1,Áo sơ mi,Áo,1,200000,Online\n"
    )
    # Second file intentionally repeats ORD-B-1 + adds ORD-B-2
    csv_two = (
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel\n"
        "ORD-B-1,2026-11-24,SKU-B1,Áo sơ mi,Áo,1,200000,Online\n"
        "ORD-B-2,2026-11-24,SKU-B2,Quần tây,Quần,1,300000,Tại quầy\n"
    )
    with TestClient(app) as client:
        hdrs = _login_bearer(client, username="batch_admin", password="BatchPassword#2026")
        p1 = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdrs,
            json={"filename": "file1.csv", "csv_text": csv_one, "source_confirmed": True},
        )
        p2 = client.post(
            "/api/v1/sales/imports/preview",
            headers=hdrs,
            json={"filename": "file2.csv", "csv_text": csv_two, "source_confirmed": True},
        )
        assert p1.status_code == 200 and p2.status_code == 200
        id1, id2 = p1.json()["import_id"], p2.json()["import_id"]

        bc = client.post(
            "/api/v1/sales/imports/batch-commit",
            headers=hdrs,
            json={"import_ids": [id1, id2]},
        )
        assert bc.status_code == 202, bc.text
        bc_json = bc.json()
        assert bc_json["queued_count"] == 2
        assert bc_json["batch_group_id"].startswith("grp_")

        worker = SalesImportWorker(lambda: sales_pg_env.settings)
        assert worker.run_once(sales_pg_env.settings) is True
        assert worker.run_once(sales_pg_env.settings) is True
        assert worker.run_once(sales_pg_env.settings) is False

        d1 = client.get(f"/api/v1/sales/imports/{id1}", headers=hdrs).json()["batch"]
        d2 = client.get(f"/api/v1/sales/imports/{id2}", headers=hdrs).json()["batch"]
        assert d1["publish_status"] == "PUBLISHED"
        assert d2["publish_status"] == "PUBLISHED"
        assert d1["inserted_orders_count"] == 1
        # Batch 2 skips duplicate ORD-B-1 cleanly when worker commits after Batch 1!
        assert d2["skipped_duplicate_orders_count"] == 1
        assert d2["inserted_orders_count"] == 1

        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as s:
                total_orders = s.query(SalesOrder).count()
                assert total_orders == 2
        finally:
            engine.dispose()
