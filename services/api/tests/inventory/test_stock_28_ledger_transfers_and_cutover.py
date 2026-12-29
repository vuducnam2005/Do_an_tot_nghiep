"""Tests for STOCK-28: Opening Cutover, Stock Ledger, Stocktakes, Transfers, Reversals & Concurrency."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator

from alembic import command
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import column as sql_column, create_engine, insert, inspect, literal, pool, select, table as sql_table, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import InsufficientStockError, StockConflictError
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.inventory.models import (
    StockBalance,
    StockCutoverRun,
    StockLedgerEntry,
    StockTransfer,
    StockTransferReceipt,
)
from app.modules.inventory.schemas import (
    AdjustmentDocLineInput,
    CreateAdjustmentDocRequest,
    CreateTransferRequest,
    ReverseAdjustmentDocRequest,
    StageCutoverRequest,
    TransferLineInput,
    TransferReceiptLineInput,
)
from app.modules.inventory.service import create_adjustment_doc, stage_opening_cutover
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import (
    InventoryItem,
    InventoryLocationStock,
    InventorySnapshotRecord,
    Product,
    ProductCategory,
    ProductImportBatch,
)
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration

_LOC_WH = "loc_a280000111223344"
_LOC_Q1 = "loc_a280000211223344"
_LOC_Q7 = "loc_a280000311223344"
_LOC_UNK = "loc_a280000411223344"


def _insert_old_row(session: Session, row: Any) -> int | None:
    """Insert into a database stepped back to an older release, using only the columns it has there."""
    table = row.__table__
    now = datetime.now(timezone.utc)
    present = {c["name"]: c for c in inspect(session.connection()).get_columns(table.name, schema=session.scalar(text("SELECT current_schema()")))}
    values: dict[str, Any] = {}
    for column in table.columns:
        if column.name not in present:
            continue
        value = getattr(row, column.key, None)
        if value is None and column.default is not None and column.default.is_scalar:
            value = column.default.arg
        if value is None and column.name in ("created_at", "updated_at"):
            value = now
        if value is not None:
            values[column.name] = value
    # A bare table of the present columns: insert() on the mapped table would add the defaults of newer columns
    old_table = sql_table(table.name, *(sql_column(name, table.c[name].type) for name in present if name in table.c))
    result = session.execute(insert(old_table).values(values).returning(*([old_table.c.id] if "id" in present else [literal(None)])))
    return result.scalar_one()


@contextmanager
def _override_settings(settings: Settings) -> Iterator[None]:
    prev = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


def _login_headers(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_stock_28_schema_validators_block_invalid_operations() -> None:
    with pytest.raises(ValidationError):
        CreateTransferRequest(
            source_location_id=_LOC_WH,
            destination_location_id=_LOC_WH,
            lines=[TransferLineInput(product_id="SP-1", requested_qty=5)],
        )
    with pytest.raises(ValidationError):
        TransferReceiptLineInput(
            product_id="SP-1",
            received_qty=0,
            discrepancy_qty=0,
        )
    with pytest.raises(ValidationError):
        TransferReceiptLineInput(
            product_id="SP-1",
            received_qty=3,
            discrepancy_qty=2,
            discrepancy_resolution=None,
            discrepancy_reason="Thiếu lý do",
        )
    with pytest.raises(ValidationError):
        CreateAdjustmentDocRequest(
            location_id=_LOC_Q1,
            doc_type="DAMAGE_WRITE_OFF",
            reason="Hủy hàng hết hạn",
            lines=[AdjustmentDocLineInput(product_id="SP-1", quantity_delta=5)],
        )


def test_stock_28_alembic_0026_roundtrip_and_auto_cutover_with_unknown_and_no_sales_deduction(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    csv_path = tmp_path / "sales_cut.csv"
    csv_path.write_text(
        "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency",
                "OD-C1,2026-04-01,SP-CUT1,Trà Sen,Đồ uống,500,30000,TaiQuay,VND",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    ns = "ns_stock28_cut_boot"
    settings = Settings(
        data_source_path=csv_path,
        analytics_source_mode="gold",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace=ns,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        database_url=sales_pg_env.scoped_dsn,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=csv_path, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        source_namespace=ns,
        source_origin="postgresql_sales",
        snapshot_id="snap_s28_boot",
        snapshot_version=1,
        min_forecasting_days=1,
    )

    try:
        # 1. Downgrade to 20261126_0025 BEFORE populating legacy data, verify clean teardown & historical sales preservation!
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            command.downgrade(cfg, "20261126_0025")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "stock_balances" not in tables_down
            assert "stock_transfers" not in tables_down
            assert "stock_cutover_runs" not in tables_down

        # 2. Seed org_locations (UNKNOWN + Q1), historical SalesOrder (500 units sold!), Product (on_hand=25: 20 at Q1 + 5 at unmapped loc)
        with session_scope(settings) as session:
            now = datetime.now(timezone.utc)
            admin_u = AuthUser(
                username="s28_boot_admin",
                display_name="Quản trị mở sổ",
                password_hash=hash_password("StockPass!12345"),
                role="admin",
                is_admin=True,
                is_active=True,
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            admin_u.id = _insert_old_row(session, admin_u)

            for location in (
                OrgLocation(
                    public_id=_LOC_UNK,
                    source_namespace=ns,
                    location_code="UNKNOWN",
                    location_name="Chưa xác định đơn vị",
                    location_type="UNKNOWN",
                    status="ACTIVE",
                    is_system_unknown=True,
                ),
                OrgLocation(
                    public_id=_LOC_Q1,
                    source_namespace=ns,
                    location_code="CN-Q1",
                    location_name="Chi nhánh Quận 1",
                    location_type="STORE",
                    status="ACTIVE",
                    legacy_inventory_location="Chi nhánh Quận 1",
                ),
            ):
                _insert_old_row(session, location)
            cat = ProductCategory(
                public_id="cat_s28boot00112233",
                source_namespace=ns,
                name="Đồ uống",
                normalized_name="đồ uống",
            )
            cat.id = _insert_old_row(session, cat)
            prod = Product(
                public_id="prd_s28boot00112233",
                source_namespace=ns,
                external_product_id="SP-CUT1",
                product_name="Trà Sen",
                category_id=cat.id,
                unit="Ly",
                selling_price=Decimal("30000"),
                cost_price=Decimal("14000"),
                currency="VND",
                reorder_point=10,
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
                created_by_user_id=admin_u.id,
                updated_by_user_id=admin_u.id,
            )
            prod.id = _insert_old_row(session, prod)

            # Insert committed SalesOrder using 0025-compatible SQL to prove cutover NEVER deducts historical sales!
            s_batch_id = int(
                session.execute(
                    text(
                        """
                        INSERT INTO sales_import_batches (
                            public_id, source_namespace, source_profile, data_classification,
                            currency, original_filename, file_checksum_sha256, file_size_bytes,
                            raw_artifact_relpath, import_status, publish_status,
                            total_rows, valid_rows, error_rows, created_by_user_id
                        ) VALUES (
                            'imp_a280000111223344', :ns, 'standard_retail_vnd', 'DEMO_SYNTHETIC_DATA',
                            'VND', 'hist.csv', :chk, 120,
                            'raw/hist.csv', 'COMMITTED', 'NOT_STARTED',
                            1, 1, 0, :uid
                        ) RETURNING id
                        """
                    ),
                    {"ns": ns, "chk": "a" * 64, "uid": admin_u.id},
                ).scalar_one()
            )
            s_ord_id = int(
                session.execute(
                    text(
                        """
                        INSERT INTO sales_orders (
                            public_id, source_namespace, external_order_id, order_date,
                            channel, currency, data_classification, item_count,
                            total_quantity, total_revenue, content_hash_sha256, import_batch_id
                        ) VALUES (
                            'ord_a280000111223344', :ns, 'OD-C1', :odate,
                            'TaiQuay', 'VND', 'DEMO_SYNTHETIC_DATA', 1,
                            500, 15000000, :hsh, :bid
                        ) RETURNING id
                        """
                    ),
                    {"ns": ns, "odate": date(2026, 4, 1), "hsh": "c" * 64, "bid": s_batch_id},
                ).scalar_one()
            )
            session.execute(
                text(
                    """
                    INSERT INTO sales_order_items (
                        order_id, product_id, product_name, category,
                        quantity, unit_price, line_revenue, source_row_number
                    ) VALUES (
                        :oid, 'SP-CUT1', 'Trà Sen', 'Đồ uống',
                        500, 30000, 15000000, 2
                    )
                    """
                ),
                {"oid": s_ord_id},
            )

            # Inventory: total=25, Q1=20, Unmapped Legacy="Kho phụ chưa gán"=5 -> maps into UNKNOWN without inventing fake store!
            _insert_old_row(
                session,
                InventoryItem(
                    product_id=prod.id,
                    source_namespace=ns,
                    on_hand_quantity=25,
                    updated_at=now,
                ),
            )
            for stock in (
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=prod.id,
                    location="Chi nhánh Quận 1",
                    snapshot_date=date(2026, 11, 23),
                    quantity_on_hand=20,
                    reorder_level=10,
                    unit="Ly",
                    currency="VND",
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=prod.id,
                    location="Kho phụ chưa gán",
                    snapshot_date=date(2026, 11, 23),
                    quantity_on_hand=5,
                    reorder_level=None,
                    unit="Ly",
                    currency="VND",
                ),
            ):
                _insert_old_row(session, stock)
            session.commit()

        # 3. Run Alembic upgrade to 20261126_0026 and assert auto-bootstrap reconciled accurately!
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            command.upgrade(cfg, "head")
            conn.commit()

        with session_scope(settings) as session:
            run = session.scalar(
                select(StockCutoverRun).where(StockCutoverRun.source_namespace == ns)
            )
            assert run is not None
            assert run.status == "APPLIED"
            assert run.reconcile_status == "RECONCILED_OK"
            assert run.historical_sales_deducted is False
            assert run.opening_cost_status == "UNVERIFIED_OPENING_COST"
            assert run.total_snapshot_qty == 25
            assert run.total_inventory_item_qty == 25
            assert run.unmapped_locations_count == 1
            assert run.unknown_bucket_qty == 5

            # Did NOT invent "Kho phụ chưa gán" in org_locations!
            locs = session.scalars(
                select(OrgLocation).where(OrgLocation.source_namespace == ns)
            ).all()
            assert {l.location_code for l in locs} == {"UNKNOWN", "CN-Q1"}

            # unit_cost MUST remain NULL (no fabricated opening cost); 500 sold historical NOT subtracted!
            entries = session.scalars(
                select(StockLedgerEntry).where(StockLedgerEntry.source_namespace == ns)
            ).all()
            assert len(entries) == 2
            assert all(e.movement_type == "OPENING_CUTOVER" for e in entries)
            assert all(e.unit_cost is None for e in entries)
            assert all(e.cost_basis_status == "UNVERIFIED_OPENING_COST" for e in entries)
            assert sum(e.quantity_after for e in entries) == 25
    finally:
        engine.dispose()


def test_stock_28_end_to_end_cutover_staging_transfers_stocktake_reversals_rbac_concurrency_and_sync(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    csv_path = tmp_path / "sales_e2e.csv"
    csv_path.write_text(
        "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency",
                "OD-1,2026-04-08,SP-1,Cà phê Rang,Đồ uống,6,45000,CH_Q1,VND",
                "OD-2,2026-04-09,SP-2,Bánh Mì Bơ,Đồ ăn,2,30000,CH_Q7,VND",
                "OD-3,2026-04-10,SP-1,Cà phê Rang,Đồ uống,8,45000,CH_Q1,VND",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    ns = "ns_stock28_e2e"
    settings = Settings(
        data_source_path=csv_path,
        analytics_source_mode="gold",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace=ns,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        database_url=sales_pg_env.scoped_dsn,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=csv_path, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        source_namespace=ns,
        source_origin="postgresql_sales",
        snapshot_id="snap_s28_e2e",
        snapshot_version=1,
        min_forecasting_days=1,
    )

    with session_scope(settings) as session:
        now = datetime.now(timezone.utc)
        mgr = AuthUser(
            username="s28_mgr",
            display_name="Quản lý Toàn Hệ Thống",
            password_hash=hash_password("StockMgr!12345"),
            role="manager",
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        mgr_q1 = AuthUser(
            username="s28_mgr_q1",
            display_name="Quản lý Quận 1",
            password_hash=hash_password("StockQ1!12345"),
            role="manager",
            is_active=True,
            location_access_mode="SCOPED",
            must_change_password=False,
        )
        analyst_u = AuthUser(
            username="s28_analyst",
            display_name="Chuyên viên Phân tích",
            password_hash=hash_password("StockAna!12345"),
            role="analyst",
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        viewer_u = AuthUser(
            username="s28_viewer",
            display_name="Người xem",
            password_hash=hash_password("StockView!12345"),
            role="viewer",
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        session.add_all([mgr, mgr_q1, analyst_u, viewer_u])
        session.flush()

        loc_wh = OrgLocation(
            public_id=_LOC_WH,
            source_namespace=ns,
            location_code="KHO-TT",
            location_name="Kho trung tâm",
            location_type="WAREHOUSE",
            status="ACTIVE",
            legacy_inventory_location="Kho trung tâm",
        )
        loc_q1 = OrgLocation(
            public_id=_LOC_Q1,
            source_namespace=ns,
            location_code="CN-Q1",
            location_name="Chi nhánh Quận 1",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Chi nhánh Quận 1",
        )
        loc_q7 = OrgLocation(
            public_id=_LOC_Q7,
            source_namespace=ns,
            location_code="CN-Q7",
            location_name="Chi nhánh Quận 7",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Chi nhánh Quận 7",
        )
        loc_unk = OrgLocation(
            public_id=_LOC_UNK,
            source_namespace=ns,
            location_code="UNKNOWN",
            location_name="Chưa xác định đơn vị",
            location_type="UNKNOWN",
            status="ACTIVE",
            is_system_unknown=True,
        )
        session.add_all([loc_wh, loc_q1, loc_q7, loc_unk])
        session.flush()
        session.add(
            UserLocationMembership(
                user_id=mgr_q1.id,
                location_id=loc_q1.id,
                source_namespace=ns,
                is_active=True,
            )
        )

        cat_bev = ProductCategory(
            public_id="cat_s28bev00112233",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="đồ uống",
        )
        cat_food = ProductCategory(
            public_id="cat_s28food0112233",
            source_namespace=ns,
            name="Đồ ăn",
            normalized_name="đồ ăn",
        )
        session.add_all([cat_bev, cat_food])
        session.flush()

        p1 = Product(
            public_id="prd_s28p1000112233",
            source_namespace=ns,
            external_product_id="SP-1",
            product_name="Cà phê Rang",
            category_id=cat_bev.id,
            unit="Gói",
            selling_price=Decimal("45000"),
            cost_price=Decimal("22000"),
            currency="VND",
            reorder_point=10,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=mgr.id,
            updated_by_user_id=mgr.id,
        )
        p2 = Product(
            public_id="prd_s28p2000112233",
            source_namespace=ns,
            external_product_id="SP-2",
            product_name="Bánh Mì Bơ",
            category_id=cat_food.id,
            unit="Ổ",
            selling_price=Decimal("30000"),
            cost_price=Decimal("12000"),
            currency="VND",
            reorder_point=5,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=mgr.id,
            updated_by_user_id=mgr.id,
        )
        session.add_all([p1, p2])
        session.flush()

        # Deliberately set InventoryItem(SP-1)=29 instead of 30 (20 WH + 10 Q1) first to test MISMATCH_BLOCKED!
        session.add_all(
            [
                InventoryItem(product_id=p1.id, source_namespace=ns, on_hand_quantity=29, updated_at=now),
                InventoryItem(product_id=p2.id, source_namespace=ns, on_hand_quantity=10, updated_at=now),
            ]
        )
        inv_batch = ProductImportBatch(
            public_id="pip_s28fake0011223344",
            source_namespace=ns,
            source_profile="standard_retail_vnd",
            data_classification="DEMO_SYNTHETIC_DATA",
            currency="VND",
            original_filename="init.csv",
            file_checksum_sha256="b" * 64,
            file_size_bytes=50,
            import_status="COMMITTED",
            created_by_user_id=mgr.id,
        )
        session.add(inv_batch)
        session.flush()
        session.add_all(
            [
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p1.id,
                    location="Kho trung tâm",
                    snapshot_date=date(2026, 11, 23),
                    quantity_on_hand=20,
                    reorder_level=10,
                    unit="Gói",
                    currency="VND",
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p1.id,
                    location="Chi nhánh Quận 1",
                    snapshot_date=date(2026, 11, 23),
                    quantity_on_hand=10,
                    reorder_level=5,
                    unit="Gói",
                    currency="VND",
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p2.id,
                    location="Kho trung tâm",
                    snapshot_date=date(2026, 11, 23),
                    quantity_on_hand=10,
                    reorder_level=5,
                    unit="Ổ",
                    currency="VND",
                ),
            ]
        )
        session.commit()
        mgr_id = mgr.id
        p1_id = p1.id
        loc_q1_id = loc_q1.id

    with _override_settings(settings):
        with TestClient(app) as client:
            mgr_h = _login_headers(client, "s28_mgr", "StockMgr!12345")
            q1_h = _login_headers(client, "s28_mgr_q1", "StockQ1!12345")
            ana_h = _login_headers(client, "s28_analyst", "StockAna!12345")
            view_h = _login_headers(client, "s28_viewer", "StockView!12345")

            # 1. SCOPED manager & analyst & viewer are blocked from staging cutover (403)!
            assert (
                client.post("/api/v1/inventory/cutover/stage", headers=q1_h, json={}).status_code
                == 403
            )
            assert (
                client.post("/api/v1/inventory/cutover/stage", headers=ana_h, json={}).status_code
                == 403
            )
            assert (
                client.post("/api/v1/inventory/cutover/stage", headers=view_h, json={}).status_code
                == 403
            )

            # 2. Staging mismatch MUST be blocked from applying (409 STOCK_CUTOVER_RECONCILE_FAILED)
            bad_stage = client.post("/api/v1/inventory/cutover/stage", headers=mgr_h, json={})
            assert bad_stage.status_code == 201, bad_stage.text
            bad_body = bad_stage.json()
            assert bad_body["cutover"]["reconcile_status"] == "MISMATCH_BLOCKED"
            bad_cutover_id = bad_body["cutover"]["cutover_id"]
            apply_bad = client.post(f"/api/v1/inventory/cutover/{bad_cutover_id}/apply", headers=mgr_h)
            assert apply_bad.status_code == 409
            assert apply_bad.json()["error_code"] == "STOCK_CUTOVER_RECONCILE_FAILED"

            # Fix InventoryItem(SP-1) -> 30, restage -> RECONCILED_OK -> apply & idempotent replay!
            with session_scope(settings) as session:
                inv1 = session.scalar(select(InventoryItem).where(InventoryItem.product_id == p1_id))
                assert inv1 is not None
                inv1.on_hand_quantity = 30
                session.commit()

            good_stage = client.post("/api/v1/inventory/cutover/stage", headers=mgr_h, json={})
            assert good_stage.status_code == 201, good_stage.text
            assert good_stage.json()["cutover"]["reconcile_status"] == "RECONCILED_OK"
            cutover_id = good_stage.json()["cutover"]["cutover_id"]

            app1 = client.post(f"/api/v1/inventory/cutover/{cutover_id}/apply", headers=mgr_h)
            assert app1.status_code == 200, app1.text
            assert app1.json()["cutover"]["status"] == "APPLIED"
            assert app1.json()["idempotent_replay"] is False

            app2 = client.post(f"/api/v1/inventory/cutover/{cutover_id}/apply", headers=mgr_h)
            assert app2.status_code == 200
            assert app2.json()["idempotent_replay"] is True

            # 3. Transfer flow: WH (20 SP-1, 10 SP-2) -> Q1 (10 SP-1)
            # Create + dispatch 8 SP-1 & 4 SP-2 -> Q1
            trf_create = client.post(
                "/api/v1/inventory/transfers",
                headers=mgr_h,
                json={
                    "source_location_id": _LOC_WH,
                    "destination_location_id": _LOC_Q1,
                    "note": "Điều chuyển bổ sung Quận 1",
                    "lines": [
                        {"product_id": "SP-1", "requested_qty": 8},
                        {"product_id": "SP-2", "requested_qty": 4},
                    ],
                },
            )
            assert trf_create.status_code == 201, trf_create.text
            trf_id = trf_create.json()["transfer_id"]

            # SCOPED Q1 user cannot dispatch from WH (not permitted on source WH -> 403)!
            assert (
                client.post(
                    f"/api/v1/inventory/transfers/{trf_id}/dispatch",
                    headers=q1_h,
                    json={"idempotency_key": "disp-q1-block"},
                ).status_code
                == 403
            )

            disp1 = client.post(
                f"/api/v1/inventory/transfers/{trf_id}/dispatch",
                headers=mgr_h,
                json={"idempotency_key": "disp-001"},
            )
            assert disp1.status_code == 200, disp1.text
            assert disp1.json()["status"] == "IN_TRANSIT"
            assert disp1.json()["total_in_transit_units"] == 12

            # Replay dispatch idempotently -> still 12 in transit, no double deduction!
            disp2 = client.post(
                f"/api/v1/inventory/transfers/{trf_id}/dispatch",
                headers=mgr_h,
                json={"idempotency_key": "disp-001"},
            )
            assert disp2.status_code == 200
            assert disp2.json()["idempotent_replay"] is True

            # Critical invariant while IN_TRANSIT:
            # WH SP-1 on_hand=12, outbound_in_transit=8
            # Q1 SP-1 on_hand=10 (NOT 18!), inbound_in_transit=8
            # Total sellable SP-1 across company = 12 + 10 = 22; Total owned = 22 + 8 = 30!
            bal_q1_sp1 = client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SP-1", headers=q1_h)
            assert bal_q1_sp1.status_code == 200
            assert bal_q1_sp1.json()["balance"]["on_hand_quantity"] == 10
            assert bal_q1_sp1.json()["balance"]["sellable_quantity"] == 10
            assert bal_q1_sp1.json()["balance"]["inbound_in_transit_quantity"] == 8

            rec_mid = client.get("/api/v1/inventory/reconcile", headers=mgr_h)
            assert rec_mid.status_code == 200
            assert rec_mid.json()["equation_all_balanced"] is True
            assert rec_mid.json()["in_transit_symmetrical"] is True
            assert rec_mid.json()["total_on_hand_units"] == 28  # 40 - 12 in transit
            assert rec_mid.json()["total_inbound_in_transit_units"] == 12
            assert rec_mid.json()["total_owned_units"] == 40

            # Attempt to consume unreceived in-transit stock at Q1 (write off 12 when on_hand is 10) -> MUST FAIL 409 INSUFFICIENT_STOCK!
            double_spend = client.post(
                "/api/v1/inventory/documents",
                headers=q1_h,
                json={
                    "location_id": _LOC_Q1,
                    "doc_type": "DAMAGE_WRITE_OFF",
                    "reason": "Thử xuất vượt tồn khả dụng bằng hàng đang đi đường",
                    "lines": [{"product_id": "SP-1", "quantity_delta": -12}],
                },
            )
            assert double_spend.status_code == 409
            assert double_spend.json()["error_code"] == "INSUFFICIENT_STOCK"

            # Verify Recommendations sees live sellable SP-1 (22) + in_transit_inbound_quantity (8)!
            rec_api = client.get("/api/v1/recommendations/overview", headers=mgr_h)
            assert rec_api.status_code == 200
            rec_json = rec_api.json()
            assert rec_json["inventory_summary"]["ledger_active"] is True
            assert rec_json["inventory_summary"]["total_on_hand_units"] == 28
            assert rec_json["inventory_summary"]["total_in_transit_units"] == 12
            assert rec_json["inventory_summary"]["total_owned_units"] == 40
            sp1_alert = next(a for a in rec_json["product_alerts"] if a["product_id"] == "SP-1")
            assert sp1_alert["on_hand_quantity"] == 22
            assert sp1_alert["in_transit_inbound_quantity"] == 8

            # Dashboard D18 summary shows exact 28 on-hand / 12 in-transit / 40 owned with 0 LLM calls!
            d18 = client.get("/api/v1/inventory/overview-summary", headers=mgr_h)
            assert d18.status_code == 200
            assert d18.json()["total_on_hand_units"] == 28
            assert d18.json()["total_in_transit_units"] == 12
            assert d18.json()["total_owned_units"] == 40

            # Q1 manager CAN receive at Q1! Partial receive: 5 SP-1 arrived (0 disc), 3 SP-2 arrived + 1 RETURN_TO_SOURCE!
            rcv1 = client.post(
                f"/api/v1/inventory/transfers/{trf_id}/receive",
                headers=q1_h,
                json={
                    "note": "Đợt nhận 1 tại Q1",
                    "idempotency_key": "rcv-part-1",
                    "lines": [
                        {"product_id": "SP-1", "received_qty": 5},
                        {
                            "product_id": "SP-2",
                            "received_qty": 3,
                            "discrepancy_qty": 1,
                            "discrepancy_resolution": "RETURN_TO_SOURCE",
                            "discrepancy_reason": "Bánh cận hạn trả lại kho trung tâm",
                        },
                    ],
                },
            )
            assert rcv1.status_code == 200, rcv1.text
            assert rcv1.json()["status"] == "PARTIALLY_RECEIVED"
            assert rcv1.json()["total_in_transit_units"] == 3  # 8 - 5 SP-1 remaining!

            # Over-receive (trying to receive 4 SP-1 when only 3 left) -> 409 STOCK_TRANSFER_OVER_RECEIVE!
            over_rcv = client.post(
                f"/api/v1/inventory/transfers/{trf_id}/receive",
                headers=q1_h,
                json={"lines": [{"product_id": "SP-1", "received_qty": 4}]},
            )
            assert over_rcv.status_code == 409
            assert over_rcv.json()["error_code"] == "STOCK_TRANSFER_OVER_RECEIVE"

            # The short list keeps the lines of a transfer somebody still has to receive
            brief = {"finished_lines": "false"}
            full_list = client.get("/api/v1/inventory/transfers", headers=q1_h).json()
            assert client.get("/api/v1/inventory/transfers", headers=q1_h, params=brief).json() == full_list
            assert [len(t["lines"]) for t in full_list["items"]] == [t["line_count"] for t in full_list["items"]]

            # Final receive for remaining 3 SP-1: 2 received + 1 WRITE_OFF_TRANSIT_LOSS!
            rcv2 = client.post(
                f"/api/v1/inventory/transfers/{trf_id}/receive",
                headers=q1_h,
                json={
                    "note": "Hoàn tất nhận đợt 2",
                    "idempotency_key": "rcv-part-2",
                    "lines": [
                        {
                            "product_id": "SP-1",
                            "received_qty": 2,
                            "discrepancy_qty": 1,
                            "discrepancy_resolution": "WRITE_OFF_TRANSIT_LOSS",
                            "discrepancy_reason": "Bị rách 1 gói khi vận chuyển",
                        }
                    ],
                },
            )
            assert rcv2.status_code == 200, rcv2.text
            assert rcv2.json()["status"] == "RECEIVED"
            assert rcv2.json()["total_in_transit_units"] == 0
            assert len(rcv2.json()["receipts"]) == 2
            assert rcv2.json()["receipts"][0]["lines"][0]["linked_adjustment_doc_id"].startswith("sdoc_")

            # Once finished it comes with the same totals but without its lines; the detail still has them
            whole = client.get("/api/v1/inventory/transfers", headers=q1_h).json()["items"]
            short = client.get("/api/v1/inventory/transfers", headers=q1_h, params=brief).json()["items"]
            assert short == [{**t, "lines": [], "receipts": []} for t in whole]
            assert whole[0]["line_count"] == 2 and whole[0]["total_received_units"] > 0
            assert client.get(f"/api/v1/inventory/transfers/{trf_id}", headers=q1_h).json() == whole[0]

            # Check single-source sync across Products & Reports after transfer:
            # SP-1 total: 30 initial - 1 transit loss = 29 (WH=12, Q1=10+5+2=17)
            # SP-2 total: 10 initial (WH=10-4+1=7, Q1=3)
            prd1_detail = client.get("/api/v1/products/SP-1", headers=mgr_h)
            assert prd1_detail.status_code == 200
            assert prd1_detail.json()["product"]["on_hand_quantity"] == 29

            rep_inv = client.get("/api/v1/reports/preview?report_type=current_inventory", headers=mgr_h)
            assert rep_inv.status_code == 200
            inv_rows = rep_inv.json()["rows"]
            rep_sp1_wh = next(r for r in inv_rows if r["product_id"] == "SP-1" and r["location"] == "Kho trung tâm")
            rep_sp1_q1 = next(r for r in inv_rows if r["product_id"] == "SP-1" and r["location"] == "Chi nhánh Quận 1")
            assert rep_sp1_wh["quantity_on_hand"] == 12
            assert rep_sp1_q1["quantity_on_hand"] == 17

            # Balance detail shows receipt linkage & equation verified
            bal_detail = client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SP-1", headers=q1_h)
            assert bal_detail.status_code == 200
            assert bal_detail.json()["equation_verified"] is True
            assert len(bal_detail.json()["receipts_linkage"]) == 2

            # 4. Stocktake book drift guard + explicit choice
            stk_res = client.post(
                "/api/v1/inventory/stocktakes",
                headers=q1_h,
                json={
                    "location_id": _LOC_Q1,
                    "notes": "Kiểm kê cuối ngày Q1",
                    "lines": [{"product_id": "SP-1", "counted_quantity": 20}],
                },
            )
            assert stk_res.status_code == 201, stk_res.text
            stk_id = stk_res.json()["stocktake_id"]
            assert stk_res.json()["lines"][0]["book_quantity"] == 17

            # Mutate Q1 SP-1 via adjustment doc (+1) before posting stocktake -> creates book drift (17 -> 18)
            adj_doc = client.post(
                "/api/v1/inventory/documents",
                headers=q1_h,
                json={
                    "location_id": _LOC_Q1,
                    "doc_type": "DISCREPANCY_ADJUSTMENT",
                    "reason": "Tìm thấy thêm 1 gói tồn kiểm nhanh",
                    "idempotency_key": "doc-drift-1",
                    "lines": [{"product_id": "SP-1", "quantity_delta": 1}],
                },
            )
            assert adj_doc.status_code == 201
            adj_doc_id = adj_doc.json()["doc_id"]

            post_blocked = client.post(
                f"/api/v1/inventory/stocktakes/{stk_id}/post",
                headers=q1_h,
                json={"idempotency_key": "stk-post-1"},
            )
            assert post_blocked.status_code == 409
            assert post_blocked.json()["error_code"] == "STOCKTAKE_BOOK_CHANGED"

            stk_detail = client.get(f"/api/v1/inventory/stocktakes/{stk_id}", headers=q1_h)
            keep_count = {
                "conflict_resolution": "KEEP_COUNT",
                "conflict_token": stk_detail.json()["conflict"]["token"],
                "idempotency_key": "stk-post-1",
            }
            post_ok = client.post(
                f"/api/v1/inventory/stocktakes/{stk_id}/post",
                headers=q1_h,
                json=keep_count,
            )
            assert post_ok.status_code == 200, post_ok.text
            assert post_ok.json()["status"] == "POSTED"
            assert post_ok.json()["lines"][0]["book_quantity"] == 18
            assert post_ok.json()["lines"][0]["posted_delta"] == 2  # 20 counted - 18 refreshed book

            # Replay stocktake post idempotently
            post_replay = client.post(
                f"/api/v1/inventory/stocktakes/{stk_id}/post",
                headers=q1_h,
                json=keep_count,
            )
            assert post_replay.status_code == 200
            assert post_replay.json()["idempotent_replay"] is True

            # 5. Reversal document & atomic multi-line negative stock guard!
            # Reverse adj_doc (+1 -> -1, Q1 SP-1 goes 20 -> 19)
            rev1 = client.post(
                f"/api/v1/inventory/documents/{adj_doc_id}/reverse",
                headers=q1_h,
                json={"reason": "Hủy chứng từ thừa kiểm nhầm", "idempotency_key": "rev-doc-1"},
            )
            assert rev1.status_code == 201, rev1.text
            assert rev1.json()["doc_type"] == "REVERSAL"
            assert rev1.json()["lines"][0]["quantity_delta"] == -1
            assert rev1.json()["lines"][0]["quantity_after"] == 19

            # Second reverse without same key -> 409 STOCK_DOC_ALREADY_REVERSED
            rev2_blocked = client.post(
                f"/api/v1/inventory/documents/{adj_doc_id}/reverse",
                headers=q1_h,
                json={"reason": "Thử đảo lại lần 2"},
            )
            assert rev2_blocked.status_code == 409
            assert rev2_blocked.json()["error_code"] == "STOCK_DOC_ALREADY_REVERSED"

            # Atomic multi-line rollback: line 1 SP-2 (-1 valid, 3->2), line 2 SP-1 (-99 invalid) -> SP-2 MUST stay 3!
            atomic_fail = client.post(
                "/api/v1/inventory/documents",
                headers=q1_h,
                json={
                    "location_id": _LOC_Q1,
                    "doc_type": "DAMAGE_WRITE_OFF",
                    "reason": "Test atomic rollback",
                    "lines": [
                        {"product_id": "SP-2", "quantity_delta": -1},
                        {"product_id": "SP-1", "quantity_delta": -99},
                    ],
                },
            )
            assert atomic_fail.status_code == 409
            assert atomic_fail.json()["error_code"] == "INSUFFICIENT_STOCK"
            q1_sp2_after = client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SP-2", headers=q1_h)
            assert q1_sp2_after.json()["balance"]["on_hand_quantity"] == 3

            # Cross-branch isolation: Q1 manager blocked from Q7 balances & documents (403)!
            assert (
                client.get(f"/api/v1/inventory/balances/{_LOC_Q7}/SP-1", headers=q1_h).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/inventory/documents",
                    headers=q1_h,
                    json={
                        "location_id": _LOC_Q7,
                        "doc_type": "DAMAGE_WRITE_OFF",
                        "reason": "Cross branch blocked",
                        "lines": [{"product_id": "SP-1", "quantity_delta": -1}],
                    },
                ).status_code
                == 403
            )

    # 6. Multi-threaded PostgreSQL Concurrency + Idempotent Replay Stress Test
    # Currently Q1 SP-1 on_hand = 19.
    # Thread pool of 2 concurrent transactions each writing off -12 (total 24 > 19):
    # Exactly 1 MUST succeed (19 -> 7) and 1 MUST fail cleanly with InsufficientStockError!
    actor_user = AuthUserPublic(
        id=mgr_id,
        username="s28_mgr",
        display_name="Quản lý Toàn Hệ Thống",
        role="manager",
        is_admin=False,
        is_active=True,
        location_access_mode="ALL_LOCATIONS",
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS["manager"]),
    )

    def _run_writeoff(idx: int) -> str:
        with session_scope(settings) as thread_sess:
            try:
                create_adjustment_doc(
                    thread_sess,
                    settings=settings,
                    current_user=actor_user,
                    payload=CreateAdjustmentDocRequest(
                        location_id=_LOC_Q1,
                        doc_type="DAMAGE_WRITE_OFF",
                        reason=f"Concurrent writeoff {idx}",
                        lines=[AdjustmentDocLineInput(product_id="SP-1", quantity_delta=-12)],
                    ),
                )
                return "OK"
            except InsufficientStockError:
                return "INSUFFICIENT"

    with ThreadPoolExecutor(max_workers=2) as pool_exec:
        outcomes = list(pool_exec.map(_run_writeoff, [1, 2]))
    assert sorted(outcomes) == ["INSUFFICIENT", "OK"]

    # Concurrent idempotency key collision: two threads call with identical key -> only 1 adjustment (-2: 7 -> 5)!
    def _run_idemp(idx: int) -> tuple[bool, int]:
        with session_scope(settings) as thread_sess:
            res = create_adjustment_doc(
                thread_sess,
                settings=settings,
                current_user=actor_user,
                payload=CreateAdjustmentDocRequest(
                    location_id=_LOC_Q1,
                    doc_type="DAMAGE_WRITE_OFF",
                    reason="Concurrent duplicate submit",
                    idempotency_key="concurrent-same-key-01",
                    lines=[AdjustmentDocLineInput(product_id="SP-1", quantity_delta=-2)],
                ),
            )
            return res.idempotent_replay, res.lines[0].quantity_after

    with ThreadPoolExecutor(max_workers=2) as pool_exec:
        idemp_results = list(pool_exec.map(_run_idemp, [1, 2]))
    assert sorted(r[0] for r in idemp_results) == [False, True]
    assert all(r[1] == 5 for r in idemp_results)

    with session_scope(settings) as session:
        final_bal = session.scalar(
            select(StockBalance).where(
                StockBalance.source_namespace == ns,
                StockBalance.location_id == loc_q1_id,
                StockBalance.product_id == p1_id,
            )
        )
        assert final_bal is not None
        assert final_bal.on_hand_quantity == 5
        assert final_bal.opening_quantity + final_bal.posted_movements_net == 5

    with _override_settings(settings):
        with TestClient(app) as client:
            mgr_h = _login_headers(client, "s28_mgr", "StockMgr!12345")
            final_rec = client.get("/api/v1/inventory/reconcile", headers=mgr_h)
            assert final_rec.status_code == 200
            assert final_rec.json()["equation_all_balanced"] is True
            assert final_rec.json()["in_transit_symmetrical"] is True
            assert final_rec.json()["legacy_inventory_items_match"] is True
