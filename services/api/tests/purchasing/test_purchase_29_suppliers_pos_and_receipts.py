from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Iterator

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text

from app.core.config import Settings, get_settings
from app.core.errors import PurchasingConflictError
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.inventory.models import StockBalance, StockCutoverRun, StockLedgerEntry
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import (
    InventoryItem,
    InventoryLocationStock,
    Product,
    ProductCategory,
)
from app.modules.purchasing import service as purchasing_service
from app.modules.purchasing.models import PurchaseCostSnapshot
from app.modules.purchasing.schemas import GoodsReceiptLineInput, PostGoodsReceiptRequest
from app.modules.purchasing.service import post_goods_receipt
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration

_LOC_UNK = "loc_29aa000000000000"
_LOC_Q1 = "loc_29aa000000000001"
_LOC_Q7 = "loc_29aa000000000002"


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


def _seed_sales_gold(tmp_path: Path, ns: str, settings: Settings) -> None:
    csv_path = tmp_path / "sales_p29.csv"
    csv_path.write_text(
        "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency",
                "OD-P1,2026-04-08,SP-1,Cà phê Hòa Tan Hộp 12,Đồ uống,5,120000,CH_Q1,VND",
                "OD-P2,2026-04-09,SP-2,Bánh Quy Sữa,Đồ ăn,3,45000,CH_Q7,VND",
                "OD-P3,2026-04-10,SP-1,Cà phê Hòa Tan Hộp 12,Đồ uống,4,120000,CH_Q1,VND",
            ]
        )
        + "\n",
        encoding="utf-8",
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
        snapshot_id="snap_p29_e2e",
        snapshot_version=1,
        min_forecasting_days=1,
    )


def test_alembic_0027_upgrade_downgrade_roundtrip(
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    expected_tables = {
        "suppliers",
        "supplier_product_terms",
        "purchase_orders",
        "purchase_order_lines",
        "purchase_order_events",
        "goods_receipts",
        "goods_receipt_lines",
        "purchase_vendor_returns",
        "purchase_vendor_return_lines",
        "purchase_cost_snapshots",
    }
    try:
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            insp_up = inspect(conn)
            tables_up = set(insp_up.get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_up)
            sb_cols_up = {c["name"] for c in insp_up.get_columns("stock_balances", schema=sales_pg_env.schema_name)}
            assert {
                "pending_po_inbound_quantity",
                "verified_costed_quantity",
                "verified_cost_pool_amount",
                "latest_verified_unit_cost",
            }.issubset(sb_cols_up)

            command.downgrade(cfg, "20261126_0026")
            conn.commit()
            insp_down = inspect(conn)
            tables_down = set(insp_down.get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.isdisjoint(tables_down)
            sb_cols_down = {c["name"] for c in insp_down.get_columns("stock_balances", schema=sales_pg_env.schema_name)}
            assert "pending_po_inbound_quantity" not in sb_cols_down

            command.upgrade(cfg, "head")
            conn.commit()
            tables_head = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_head)
    finally:
        engine.dispose()


def test_purchase_29_end_to_end_suppliers_moq_po_receipts_returns_atomic_concurrency_alerts_and_rbac(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    ns = "ns_purchase29_e2e"
    settings = Settings(
        data_source_path=tmp_path / "empty.csv",
        analytics_source_mode="gold",
        lakehouse_dir=tmp_path / "lakehouse",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace=ns,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        database_url=sales_pg_env.scoped_dsn,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    _seed_sales_gold(tmp_path, ns, settings)

    with session_scope(settings) as session:
        mgr_all = AuthUser(
            username="p29_mgr_all",
            display_name="Quản lý Toàn Hệ Thống",
            password_hash=hash_password("PurchaseMgr!12345"),
            role="manager",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        mgr_q1 = AuthUser(
            username="p29_mgr_q1",
            display_name="Quản lý Quận 1",
            password_hash=hash_password("PurchaseQ1!12345"),
            role="manager",
            is_admin=False,
            is_active=True,
            location_access_mode="SCOPED",
            must_change_password=False,
        )
        viewer_u = AuthUser(
            username="p29_viewer",
            display_name="Người xem",
            password_hash=hash_password("PurchaseVw!12345"),
            role="viewer",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        session.add_all([mgr_all, mgr_q1, viewer_u])
        session.flush()
        mgr_all_id = mgr_all.id

        loc_unk = OrgLocation(
            public_id=_LOC_UNK,
            source_namespace=ns,
            location_code="UNKNOWN",
            location_name="Chưa xác định đơn vị",
            location_type="UNKNOWN",
            status="ACTIVE",
            is_system_unknown=True,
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
        session.add_all([loc_unk, loc_q1, loc_q7])
        session.flush()
        loc_q1_id = loc_q1.id

        session.add(
            UserLocationMembership(
                user_id=mgr_q1.id,
                location_id=loc_q1.id,
                source_namespace=ns,
                is_active=True,
            )
        )
        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_29aa000000000001",
                    source_namespace=ns,
                    legacy_channel="CH_Q1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_ADMIN_MAPPING",
                ),
                OrgChannelLocationMapping(
                    public_id="map_29aa000000000002",
                    source_namespace=ns,
                    legacy_channel="CH_Q7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_ADMIN_MAPPING",
                ),
            ]
        )

        cat = ProductCategory(
            public_id="cat_29aa000000000001",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="đồ uống",
        )
        session.add(cat)
        session.flush()

        p1 = Product(
            public_id="prd_29aa000000000001",
            source_namespace=ns,
            external_product_id="SP-1",
            product_name="Cà phê Hòa Tan Hộp 12",
            category_id=cat.id,
            unit="Hộp",
            selling_price=Decimal("120000"),
            cost_price=Decimal("70000"),
            currency="VND",
            reorder_point=15,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=mgr_all.id,
            updated_by_user_id=mgr_all.id,
        )
        p2 = Product(
            public_id="prd_29aa000000000002",
            source_namespace=ns,
            external_product_id="SP-2",
            product_name="Bánh Quy Sữa",
            category_id=cat.id,
            unit="Hộp",
            selling_price=Decimal("45000"),
            cost_price=Decimal("25000"),
            currency="VND",
            reorder_point=10,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=mgr_all.id,
            updated_by_user_id=mgr_all.id,
        )
        session.add_all([p1, p2])
        session.flush()
        p1_id = p1.id
        p2_id = p2.id

        # SP-1 starts with Q1=10 (opening unverified), SP-2 starts with 0 (will achieve FULL_VERIFIED on receipt!)
        session.add_all(
            [
                InventoryItem(product_id=p1.id, source_namespace=ns, on_hand_quantity=10),
                InventoryItem(product_id=p2.id, source_namespace=ns, on_hand_quantity=0),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p1.id,
                    location="Chi nhánh Quận 1",
                    snapshot_date=date(2026, 11, 24),
                    quantity_on_hand=10,
                    reorder_level=15,
                    unit="Hộp",
                    currency="VND",
                ),
            ]
        )
        session.commit()

    with _override_settings(settings):
        with TestClient(app) as client:
            mgr_h = _login_headers(client, "p29_mgr_all", "PurchaseMgr!12345")
            q1_h = _login_headers(client, "p29_mgr_q1", "PurchaseQ1!12345")
            vw_h = _login_headers(client, "p29_viewer", "PurchaseVw!12345")

            # 1. Create two suppliers + terms + swap preferred supplier cleanly
            sup1_res = client.post(
                "/api/v1/purchasing/suppliers",
                headers=mgr_h,
                json={
                    "supplier_code": "NCC-CAFFE",
                    "supplier_name": "Công ty Cà Phê Tây Nguyên",
                    "contact_name": "Anh Minh",
                    "phone": "0901234567",
                    "default_lead_time_days": 3,
                    "payment_terms_days": 15,
                },
            )
            assert sup1_res.status_code == 201, sup1_res.text
            sup1_id = sup1_res.json()["supplier_id"]

            sup2_res = client.post(
                "/api/v1/purchasing/suppliers",
                headers=mgr_h,
                json={
                    "supplier_code": "NCC-PHU",
                    "supplier_name": "Nhà phân phối Miền Nam",
                    "default_lead_time_days": 5,
                },
            )
            assert sup2_res.status_code == 201
            sup2_id = sup2_res.json()["supplier_id"]

            # Viewer & SCOPED manager blocked on master supplier/term writes
            assert client.post("/api/v1/purchasing/suppliers", headers=vw_h, json={"supplier_code": "NCC-X", "supplier_name": "Nhà cung cấp X"}).status_code == 403
            assert client.post("/api/v1/purchasing/suppliers", headers=q1_h, json={"supplier_code": "NCC-X", "supplier_name": "Nhà cung cấp X"}).status_code == 403

            # Term 1: 1 Thùng = 12 Hộp, MOQ = 2 Thùng, Order multiple = 1, price = 240,000 VND/Thùng
            term1_res = client.post(
                "/api/v1/purchasing/terms",
                headers=mgr_h,
                json={
                    "supplier_id": sup1_id,
                    "product_id": "SP-1",
                    "purchase_unit": "Thùng",
                    "unit_conversion_factor": 12,
                    "contract_unit_price": "240000",
                    "lead_time_days": 4,
                    "moq_purchase_units": 2,
                    "order_multiple_purchase_units": 2,
                    "safety_stock_units": 15,
                    "is_preferred": True,
                },
            )
            assert term1_res.status_code == 201, term1_res.text
            assert term1_res.json()["moq_base_units"] == 24
            assert term1_res.json()["contract_base_unit_cost"] == "20000"
            term1_id = term1_res.json()["term_id"]

            # Term 2 for SP-1 on sup2 initially preferred -> swaps cleanly off sup1 then back!
            term2_res = client.post(
                "/api/v1/purchasing/terms",
                headers=mgr_h,
                json={
                    "supplier_id": sup2_id,
                    "product_id": "SP-1",
                    "purchase_unit": "Hộp",
                    "unit_conversion_factor": 1,
                    "contract_unit_price": "22000",
                    "lead_time_days": 6,
                    "moq_purchase_units": 10,
                    "is_preferred": True,
                },
            )
            assert term2_res.status_code == 201, term2_res.text
            # Swap preferred back to term1
            assert client.patch(
                f"/api/v1/purchasing/terms/{term1_id}",
                headers=mgr_h,
                json={"is_preferred": True},
            ).status_code == 200

            # Term for SP-2 (1 Thùng = 6 Hộp, MOQ=1, price=150000)
            assert (
                client.post(
                    "/api/v1/purchasing/terms",
                    headers=mgr_h,
                    json={
                        "supplier_id": sup1_id,
                        "product_id": "SP-2",
                        "purchase_unit": "Thùng",
                        "unit_conversion_factor": 6,
                        "contract_unit_price": "150000",
                        "lead_time_days": 2,
                        "moq_purchase_units": 1,
                        "safety_stock_units": 10,
                        "is_preferred": True,
                    },
                ).status_code
                == 201
            )

            # MOQ & Order Multiple & UNKNOWN location guards (422)
            assert (
                client.post(
                    "/api/v1/purchasing/orders",
                    headers=mgr_h,
                    json={
                        "supplier_id": sup1_id,
                        "destination_location_id": _LOC_UNK,
                        "lines": [{"product_id": "SP-1", "ordered_purchase_qty": 2}],
                    },
                ).status_code
                == 422
            )
            bad_moq = client.post(
                "/api/v1/purchasing/orders",
                headers=mgr_h,
                json={
                    "supplier_id": sup1_id,
                    "destination_location_id": _LOC_Q1,
                    "lines": [{"product_id": "SP-1", "ordered_purchase_qty": 1}],
                },
            )
            assert bad_moq.status_code == 422
            assert bad_moq.json()["error_code"] == "PO_MOQ_VIOLATION"

            bad_mult = client.post(
                "/api/v1/purchasing/orders",
                headers=mgr_h,
                json={
                    "supplier_id": sup1_id,
                    "destination_location_id": _LOC_Q1,
                    "lines": [{"product_id": "SP-1", "ordered_purchase_qty": 3}],
                },
            )
            assert bad_mult.status_code == 422
            assert bad_mult.json()["error_code"] == "PO_ORDER_MULTIPLE_VIOLATION"

            # 2. Create Draft PO -> Submit -> Approve (stock MUST NOT increase yet!)
            po1_res = client.post(
                "/api/v1/purchasing/orders",
                headers=q1_h,
                json={
                    "supplier_id": sup1_id,
                    "destination_location_id": _LOC_Q1,
                    "idempotency_key": "po-create-1",
                    "lines": [
                        {"product_id": "SP-1", "ordered_purchase_qty": 2},
                        {"product_id": "SP-2", "ordered_purchase_qty": 1},
                    ],
                },
            )
            assert po1_res.status_code == 201, po1_res.text
            po1_data = po1_res.json()
            po1_id = po1_data["purchase_order_id"]
            assert po1_data["status"] == "DRAFT"
            assert po1_data["payment_settlement_status"] == "UNTRACKED_NO_AP_SCOPE"
            assert po1_data["over_receipt_policy"] == "STRICT_NO_OVER_RECEIPT"
            assert po1_data["total_ordered_base_units"] == 30  # 24 SP-1 + 6 SP-2
            assert po1_data["total_ordered_amount"] == "630000"  # 480k + 150k

            # Cannot receive DRAFT or SUBMITTED PO
            assert (
                client.post(
                    f"/api/v1/purchasing/orders/{po1_id}/receipts",
                    headers=q1_h,
                    json={"lines": [{"product_id": "SP-1", "accepted_base_qty": 1}]},
                ).status_code
                == 409
            )

            sub_res = client.post(f"/api/v1/purchasing/orders/{po1_id}/submit", headers=q1_h, json={})
            assert sub_res.status_code == 200
            assert sub_res.json()["status"] == "SUBMITTED"

            app_res = client.post(
                f"/api/v1/purchasing/orders/{po1_id}/approve",
                headers=q1_h,
                json={"idempotency_key": "po-app-1"},
            )
            assert app_res.status_code == 200, app_res.text
            assert app_res.json()["status"] == "APPROVED"

            # Pre-cutover receipt blocked with 409 CUTOVER_REQUIRED!
            pre_cut_grn = client.post(
                f"/api/v1/purchasing/orders/{po1_id}/receipts",
                headers=q1_h,
                json={"lines": [{"product_id": "SP-1", "accepted_base_qty": 12}]},
            )
            assert pre_cut_grn.status_code == 409
            assert pre_cut_grn.json()["error_code"] == "CUTOVER_REQUIRED"

            # Verify on_hand did NOT change and ZERO ledger rows exist after PO approval
            with session_scope(settings) as sess:
                assert int(sess.scalar(select(StockBalance.on_hand_quantity).where(StockBalance.source_namespace == ns, StockBalance.location_id == loc_q1_id, StockBalance.product_id == p1_id)) or 0) == 0
                assert int(sess.scalar(select(StockBalance.pending_po_inbound_quantity).where(StockBalance.source_namespace == ns, StockBalance.location_id == loc_q1_id, StockBalance.product_id == p1_id)) or 0) == 24
                assert len(sess.scalars(select(StockLedgerEntry).where(StockLedgerEntry.source_namespace == ns)).all()) == 0

            # 3. Apply Opening Cutover via STOCK-28 -> Q1 SP-1 opens with 10 unverified units, SP-2 opens with 0!
            st_cut = client.post("/api/v1/inventory/cutover/stage", headers=mgr_h, json={"notes": "Cutover P29"})
            assert st_cut.status_code == 201, st_cut.text
            cut_id = st_cut.json()["cutover"]["cutover_id"]
            ap_cut = client.post(f"/api/v1/inventory/cutover/{cut_id}/apply", headers=mgr_h)
            assert ap_cut.status_code == 200, ap_cut.text

            # Notice: cutover applied 10 for SP-1; re-check pending_po_inbound stays 24!
            q1_bal = client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SP-1", headers=q1_h).json()["balance"]
            assert q1_bal["on_hand_quantity"] == 10
            assert q1_bal["pending_po_inbound_quantity"] == 24
            assert q1_bal["cost_coverage_status"] == "UNVERIFIED_OPENING_ONLY"

            # 4. Atomic rollback check: inject failure in _sync_legacy_projections_for_products_in_tx -> NO orphan GRN/ledger/cost snapshot!
            with monkeypatch.context() as mp:
                def _boom(*args, **kwargs):
                    raise RuntimeError("Simulated DB flush fault")
                mp.setattr(purchasing_service, "_sync_legacy_projections_for_products_in_tx", _boom)
                with pytest.raises(RuntimeError, match="Simulated DB flush fault"):
                    with session_scope(settings) as fail_sess:
                        post_goods_receipt(
                            fail_sess,
                            settings=settings,
                            current_user=AuthUserPublic(
                                id=mgr_all_id,
                                username="p29_mgr_all",
                                display_name="Quản lý Toàn Hệ Thống",
                                role="manager",
                                is_admin=False,
                                is_active=True,
                                location_access_mode="ALL_LOCATIONS",
                                must_change_password=False,
                                permissions=list(ROLE_PERMISSIONS["manager"]),
                            ),
                            po_id=po1_id,
                            payload=PostGoodsReceiptRequest(
                                idempotency_key="grn-atomic-fail",
                                lines=[GoodsReceiptLineInput(product_id="SP-1", accepted_base_qty=12)],
                            ),
                        )

            assert client.get("/api/v1/purchasing/receipts", headers=mgr_h).json()["total"] == 0
            assert client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SP-1", headers=q1_h).json()["balance"]["on_hand_quantity"] == 10

            # 5. Post Partial Goods Receipt #1: SP-1 accepts 12 + 1 damaged + 1 shortage (close_disc=2 -> rem drops 24 -> 10)
            # Actual price = 252,000 VND/Thùng + 12,000 landed cost -> 264,000 / 12 = 22,000 VND/Hộp!
            # SP-2 accepts full 6 (1 Thùng) at 150,000 -> 25,000 VND/Hộp!
            grn1_res = client.post(
                f"/api/v1/purchasing/orders/{po1_id}/receipts",
                headers=q1_h,
                json={
                    "supplier_delivery_ref": "GH-NCC-001",
                    "note": "Nhận đợt 1 tại Quận 1",
                    "idempotency_key": "grn-part-1",
                    "lines": [
                        {
                            "product_id": "SP-1",
                            "accepted_base_qty": 12,
                            "damaged_base_qty": 1,
                            "shortage_base_qty": 1,
                            "close_discrepancy_qty": 2,
                            "actual_unit_price_purchase": "252000",
                            "landed_extra_cost_amount": "12000",
                            "discrepancy_note": "1 hộp rách bao bì, 1 hộp thiếu từ xe tải",
                        },
                        {
                            "product_id": "SP-2",
                            "accepted_base_qty": 6,
                        },
                    ],
                },
            )
            assert grn1_res.status_code == 201, grn1_res.text
            grn1 = grn1_res.json()
            grn1_id = grn1["receipt_id"]
            assert grn1["payment_settlement_status"] == "UNTRACKED_NO_AP_SCOPE"
            assert grn1["total_accepted_base_qty"] == 18
            assert grn1["total_damaged_base_qty"] == 1
            assert grn1["total_shortage_base_qty"] == 1
            assert grn1["total_actual_cost_amount"] == "414000"  # 264k + 150k

            # Idempotent replay (exact same key + payload -> replay True, no stock double increment!)
            grn1_replay = client.post(
                f"/api/v1/purchasing/orders/{po1_id}/receipts",
                headers=q1_h,
                json={
                    "supplier_delivery_ref": "GH-NCC-001",
                    "note": "Nhận đợt 1 tại Quận 1",
                    "idempotency_key": "grn-part-1",
                    "lines": [
                        {
                            "product_id": "SP-1",
                            "accepted_base_qty": 12,
                            "damaged_base_qty": 1,
                            "shortage_base_qty": 1,
                            "close_discrepancy_qty": 2,
                            "actual_unit_price_purchase": "252000",
                            "landed_extra_cost_amount": "12000",
                            "discrepancy_note": "1 hộp rách bao bì, 1 hộp thiếu từ xe tải",
                        },
                        {"product_id": "SP-2", "accepted_base_qty": 6},
                    ],
                },
            )
            assert grn1_replay.status_code == 201
            assert grn1_replay.json()["idempotent_replay"] is True

            # Key reuse with altered qty -> 409 IDEMPOTENCY_KEY_CONFLICT
            assert (
                client.post(
                    f"/api/v1/purchasing/orders/{po1_id}/receipts",
                    headers=q1_h,
                    json={
                        "idempotency_key": "grn-part-1",
                        "lines": [{"product_id": "SP-1", "accepted_base_qty": 5}],
                    },
                ).status_code
                == 409
            )

            # Over-receipt blocked (SP-1 only has 10 remaining!) -> 409 PO_OVER_RECEIPT_BLOCKED
            over_grn = client.post(
                f"/api/v1/purchasing/orders/{po1_id}/receipts",
                headers=q1_h,
                json={"lines": [{"product_id": "SP-1", "accepted_base_qty": 11}]},
            )
            assert over_grn.status_code == 409
            assert over_grn.json()["error_code"] == "PO_OVER_RECEIPT_BLOCKED"

            # Verify Inventory Balances & Ledger & Catalog isolation & Legacy Sync
            bal_p1 = client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SP-1", headers=q1_h).json()
            assert bal_p1["balance"]["on_hand_quantity"] == 22  # 10 + 12
            assert bal_p1["balance"]["pending_po_inbound_quantity"] == 10
            assert bal_p1["balance"]["verified_costed_quantity"] == 12
            assert bal_p1["balance"]["latest_verified_unit_cost"] == "22000"
            assert bal_p1["balance"]["cost_coverage_status"] == "PARTIAL_OPENING_UNVERIFIED"
            assert len(bal_p1["purchase_receipts_linkage"]) == 1
            assert bal_p1["movements"][0]["movement_type"] == "PURCHASE_RECEIPT"
            assert bal_p1["movements"][0]["cost_basis_status"] == "VERIFIED_RECEIPT_COST"
            assert bal_p1["movements"][0]["unit_cost"] == "22000"

            bal_p2 = client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SP-2", headers=q1_h).json()
            assert bal_p2["balance"]["on_hand_quantity"] == 6
            assert bal_p2["balance"]["cost_coverage_status"] == "FULL_VERIFIED"

            # Catalog Product.cost_price MUST stay untouched at 70000 while Products.on_hand_quantity updated 1:1 to 22!
            prd1_detail = client.get("/api/v1/products/SP-1", headers=mgr_h).json()["product"]
            assert prd1_detail["on_hand_quantity"] == 22
            assert prd1_detail["cost_price"] == "70000"

            # 6. Cancel blocked when partial receipt exists; Close clears remaining=10 and keeps receipt history!
            cancel_blk = client.post(f"/api/v1/purchasing/orders/{po1_id}/cancel", headers=q1_h, json={"reason": "Hủy"})
            assert cancel_blk.status_code == 409
            assert cancel_blk.json()["error_code"] == "PO_HAS_POSTED_RECEIPTS_USE_CLOSE"

            close_res = client.post(
                f"/api/v1/purchasing/orders/{po1_id}/close",
                headers=q1_h,
                json={"reason": "NCC hết hàng bổ sung cho phần còn lại"},
            )
            assert close_res.status_code == 200, close_res.text
            closed_po = close_res.json()
            assert closed_po["status"] == "CLOSED"
            assert closed_po["total_remaining_base_units"] == 0
            assert len(closed_po["receipts"]) == 1  # Receipt history intact!
            assert (
                client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SP-1", headers=q1_h).json()["balance"][
                    "pending_po_inbound_quantity"
                ]
                == 0
            )

            # 7. Vendor Return from Receipt #1 (return 2 of 12 SP-1 -> 22 -> 20, verified pool 264k -> 220k)
            vret_res = client.post(
                f"/api/v1/purchasing/receipts/{grn1_id}/vendor-returns",
                headers=q1_h,
                json={
                    "reason": "Trả 2 hộp lỗi seal sau nhập",
                    "idempotency_key": "vret-1",
                    "lines": [{"product_id": "SP-1", "return_base_qty": 2}],
                },
            )
            assert vret_res.status_code == 201, vret_res.text
            vret = vret_res.json()
            assert vret["total_returned_base_qty"] == 2
            assert vret["total_reversed_cost_amount"] == "44000"  # 2 * 22,000 exact GRN unit cost!
            assert vret["payment_settlement_status"] == "UNTRACKED_NO_AP_SCOPE"

            # Replay vendor return
            vret_replay = client.post(
                f"/api/v1/purchasing/receipts/{grn1_id}/vendor-returns",
                headers=q1_h,
                json={
                    "reason": "Trả 2 hộp lỗi seal sau nhập",
                    "idempotency_key": "vret-1",
                    "lines": [{"product_id": "SP-1", "return_base_qty": 2}],
                },
            )
            assert vret_replay.status_code == 201
            assert vret_replay.json()["idempotent_replay"] is True

            # Over-return (trying 11 when only 10 remaining returnable) -> 409 VENDOR_RETURN_EXCEEDS_ACCEPTED
            over_vret = client.post(
                f"/api/v1/purchasing/receipts/{grn1_id}/vendor-returns",
                headers=q1_h,
                json={
                    "reason": "Trả quá số nhận",
                    "lines": [{"product_id": "SP-1", "return_base_qty": 11}],
                },
            )
            assert over_vret.status_code == 409
            assert over_vret.json()["error_code"] == "VENDOR_RETURN_EXCEEDS_ACCEPTED"

            bal_after_vret = client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SP-1", headers=q1_h).json()["balance"]
            assert bal_after_vret["on_hand_quantity"] == 20
            assert bal_after_vret["verified_costed_quantity"] == 10

            # 8. Create an Overdue PO at Q7 (cross-location SCOPED Q1 manager blocked 403!) + check Cancel + Alerts + D18 + Recs!
            # First test cancel on a DRAFT/APPROVED Q7 PO
            po_cancel_res = client.post(
                "/api/v1/purchasing/orders",
                headers=mgr_h,
                json={
                    "supplier_id": sup1_id,
                    "destination_location_id": _LOC_Q7,
                    "lines": [{"product_id": "SP-2", "ordered_purchase_qty": 1}],
                },
            )
            po_cancel_id = po_cancel_res.json()["purchase_order_id"]
            assert client.post(f"/api/v1/purchasing/orders/{po_cancel_id}/submit", headers=mgr_h, json={}).status_code == 200
            assert client.post(f"/api/v1/purchasing/orders/{po_cancel_id}/approve", headers=mgr_h, json={}).status_code == 200
            assert client.get(f"/api/v1/purchasing/orders/{po_cancel_id}", headers=q1_h).status_code == 403
            assert client.post(f"/api/v1/purchasing/orders/{po_cancel_id}/cancel", headers=mgr_h, json={"reason": "Đổi kế hoạch"}).json()["status"] == "CANCELLED"

            # Now create an APPROVED Overdue PO at Q1 (ordered 10 days ago, expected 5 days ago)
            past_order_dt = (date.today() - timedelta(days=10)).isoformat()
            past_exp_dt = (date.today() - timedelta(days=5)).isoformat()
            po_late_res = client.post(
                "/api/v1/purchasing/orders",
                headers=q1_h,
                json={
                    "supplier_id": sup1_id,
                    "destination_location_id": _LOC_Q1,
                    "order_date": past_order_dt,
                    "expected_delivery_date": past_exp_dt,
                    "lines": [{"product_id": "SP-1", "ordered_purchase_qty": 2}],
                },
            )
            assert po_late_res.status_code == 201, po_late_res.text
            po_late_id = po_late_res.json()["purchase_order_id"]
            assert client.post(f"/api/v1/purchasing/orders/{po_late_id}/submit", headers=q1_h, json={}).status_code == 200
            assert client.post(f"/api/v1/purchasing/orders/{po_late_id}/approve", headers=q1_h, json={}).status_code == 200

            # D18 Overview Summary shows pending_po_inbound=24 & overdue_purchase_orders_count=1 & open POs!
            d18 = client.get("/api/v1/inventory/overview-summary", headers=q1_h).json()
            assert d18["open_purchase_orders_count"] == 1
            assert d18["pending_po_inbound_units"] == 24
            assert d18["overdue_purchase_orders_count"] == 1
            assert len(d18["late_purchase_orders"]) == 1
            assert d18["late_purchase_orders"][0]["days_overdue"] == 5

            # Alerts workspace unlocks PURCHASE_ORDER_OVERDUE & emits signal pointing to /purchasing!
            al_ws = client.get("/api/v1/alerts/workspace", headers=mgr_h)
            assert al_ws.status_code == 200, al_ws.text
            po_rule = next(r for r in al_ws.json()["rules"] if r["rule_code"] == "PURCHASE_ORDER_OVERDUE")
            assert po_rule["capability_status"] == "AVAILABLE"
            assert po_rule["is_enabled"] is True
            assert any(
                a["rule_code"] == "PURCHASE_ORDER_OVERDUE" and a["source_ref_id"] == po_late_id
                for a in al_ws.json()["alerts"]
            )

            # Recommendations exposes pending_po_inbound_quantity & supplier terms while NOT fabricating suggested_order_quantity!
            recs = client.get("/api/v1/recommendations/overview?window_days=7", headers=mgr_h)
            assert recs.status_code == 200, recs.text
            sp1_rec = next(p for p in recs.json()["product_alerts"] if p["product_id"] == "SP-1")
            assert sp1_rec["pending_po_inbound_quantity"] == 24
            assert sp1_rec["preferred_supplier_name"] == "Công ty Cà Phê Tây Nguyên"
            assert sp1_rec["preferred_lead_time_days"] == 4
            assert sp1_rec["preferred_moq_base_units"] == 24
            assert sp1_rec["preferred_safety_stock_units"] == 15
            assert sp1_rec["suggested_order_quantity"] is None

    # 9. Concurrent Over-Receipt Race Test on po_late_id (remaining = 24 units)
    # Two threads try to receive 15 units each concurrently (total 30 > 24): strictly 1 succeeds, 1 raises PurchasingConflictError!
    actor_user = AuthUserPublic(
        id=mgr_all_id,
        username="p29_mgr_all",
        display_name="Quản lý Toàn Hệ Thống",
        role="manager",
        is_admin=False,
        is_active=True,
        location_access_mode="ALL_LOCATIONS",
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS["manager"]),
    )

    def _race_receive(idx: int) -> str:
        with session_scope(settings) as t_sess:
            try:
                post_goods_receipt(
                    t_sess,
                    settings=settings,
                    current_user=actor_user,
                    po_id=po_late_id,
                    payload=PostGoodsReceiptRequest(
                        idempotency_key=f"race-grn-{idx}",
                        lines=[GoodsReceiptLineInput(product_id="SP-1", accepted_base_qty=15)],
                    ),
                )
                return "OK"
            except PurchasingConflictError as exc:
                return exc.error_code

    with ThreadPoolExecutor(max_workers=2) as pool_exec:
        outcomes = sorted(list(pool_exec.map(_race_receive, [1, 2])))
    assert outcomes == ["OK", "PO_OVER_RECEIPT_BLOCKED"]

    with session_scope(settings) as sess:
        bal_final = sess.scalar(
            select(StockBalance).where(
                StockBalance.source_namespace == ns,
                StockBalance.location_id == loc_q1_id,
                StockBalance.product_id == p1_id,
            )
        )
        assert bal_final is not None
        assert bal_final.on_hand_quantity == 35  # 20 + 15
        assert bal_final.pending_po_inbound_quantity == 9  # 24 - 15
        assert bal_final.opening_quantity + bal_final.posted_movements_net == bal_final.on_hand_quantity
        snaps = sess.scalars(
            select(PurchaseCostSnapshot).where(
                PurchaseCostSnapshot.source_namespace == ns,
                PurchaseCostSnapshot.product_id == p1_id,
            )
        ).all()
        # 2 receipts + 1 vendor return = 3 cost snapshots for SP-1!
        assert len(snaps) == 3

    with _override_settings(settings):
        with TestClient(app) as client:
            mgr_h = _login_headers(client, "p29_mgr_all", "PurchaseMgr!12345")
            reconcile = client.get("/api/v1/inventory/reconcile", headers=mgr_h)
            assert reconcile.status_code == 200
            assert reconcile.json()["equation_all_balanced"] is True
            assert reconcile.json()["legacy_inventory_items_match"] is True
