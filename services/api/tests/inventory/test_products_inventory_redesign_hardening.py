from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, select
from sqlalchemy.orm import Session

from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.commerce.models import CommerceProductProfile
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockBalance, StockCutoverRun, StockLedgerEntry
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import InventoryItem, Product, ProductCategory
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _login_bearer,
    sales_pg_env,  # noqa: F401 - pytest fixture
)

pytestmark = pytest.mark.postgres_integration


def _seed_products_inventory_fixture(scoped_dsn: str, source_namespace: str) -> dict[str, str]:
    engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    now = datetime.now(timezone.utc)
    today_vn = (now + timedelta(hours=7)).date()
    try:
        with Session(engine) as session:
            admin = AuthUser(
                username="pi_admin",
                display_name="Quản trị hệ thống",
                password_hash=hash_password("AdminPass#2026!"),
                is_active=True,
                is_admin=True,
                role="admin",
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            viewer = AuthUser(
                username="pi_viewer",
                display_name="Nhân viên xem kho",
                password_hash=hash_password("ViewerPass#2026!"),
                is_active=True,
                is_admin=False,
                role="viewer",
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            branch_mgr = AuthUser(
                username="pi_branch_mgr",
                display_name="Quản lý CN A",
                password_hash=hash_password("BranchPass#2026!"),
                is_active=True,
                is_admin=False,
                role="branch_manager",
                location_access_mode="SCOPED",
                must_change_password=False,
            )
            session.add_all([admin, viewer, branch_mgr])
            session.flush()

            loc_a = OrgLocation(
                public_id=f"loc_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                location_code="CN-A",
                location_name="Chi nhánh An Bình",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            loc_b = OrgLocation(
                public_id=f"loc_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                location_code="CN-B",
                location_name="Chi nhánh Bình Minh",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            session.add_all([loc_a, loc_b])
            session.flush()

            session.add(
                UserLocationMembership(
                    user_id=branch_mgr.id,
                    location_id=loc_a.id,
                    source_namespace=source_namespace,
                )
            )

            cat = ProductCategory(
                public_id=f"cat_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                name="Sữa tươi",
                normalized_name="sữa tươi",
                is_active=True,
            )
            session.add(cat)
            session.flush()

            prod_1 = Product(
                public_id=f"prd_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                external_product_id="SKU-MILK-01",
                product_code="SP0001",
                product_name="Sữa tươi tiệt trùng 1L",
                category_id=cat.id,
                unit="hộp",
                pack_spec="Hộp 1L",
                selling_price=Decimal("35000.00"),
                cost_price=Decimal("24000.00"),
                currency="VND",
                reorder_point=5,
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
                created_by_user_id=admin.id,
                updated_by_user_id=admin.id,
                created_at=now,
                updated_at=now,
            )
            prod_2 = Product(
                public_id=f"prd_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                external_product_id="SKU-TEA-02",
                product_code="SP0002",
                product_name="Trà xanh không đường",
                category_id=cat.id,
                unit=None,
                pack_spec=None,
                selling_price=Decimal("12000.00"),
                cost_price=None,
                currency="VND",
                reorder_point=10,
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
                created_by_user_id=admin.id,
                updated_by_user_id=admin.id,
                created_at=now,
                updated_at=now,
            )
            session.add_all([prod_1, prod_2])
            session.flush()

            # Legacy InventoryItem intentionally diverges (999) to prove StockBalance wins after cutover
            session.add_all(
                [
                    InventoryItem(
                        product_id=prod_1.id,
                        source_namespace=source_namespace,
                        on_hand_quantity=999,
                        updated_at=now,
                    ),
                    InventoryItem(
                        product_id=prod_2.id,
                        source_namespace=source_namespace,
                        on_hand_quantity=888,
                        updated_at=now,
                    ),
                ]
            )

            cutover = StockCutoverRun(
                public_id=f"scut_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                cutover_code="CUT-TEST-01",
                status="APPLIED",
                reconcile_status="RECONCILED_OK",
                snapshot_date=today_vn,
                locations_count=2,
                products_count=2,
                total_snapshot_qty=22,
                total_inventory_item_qty=22,
                unmapped_locations_count=0,
                unknown_bucket_qty=0,
                historical_sales_deducted=False,
                opening_cost_status="UNVERIFIED_OPENING_COST",
                staged_by_user_id=admin.id,
                applied_by_user_id=admin.id,
                staged_at=now,
                applied_at=now,
            )
            session.add(cutover)

            # StockBalance: prod_1 has 20 on_hand at loc_a (2 reserved, 5 expired -> 13 sellable) + 0 at loc_b
            # prod_2 has 2 on_hand at loc_a (low stock <= 10)
            sb1_a = StockBalance(
                source_namespace=source_namespace,
                location_id=loc_a.id,
                product_id=prod_1.id,
                opening_quantity=20,
                posted_movements_net=0,
                on_hand_quantity=20,
                reserved_quantity=2,
                inbound_in_transit_quantity=0,
                outbound_in_transit_quantity=0,
                pending_po_inbound_quantity=4,
                verified_costed_quantity=10,
                verified_cost_pool_amount=Decimal("240000.00"),
                latest_verified_unit_cost=Decimal("24000.00"),
                reorder_level=5,
                cutover_snapshot_date=today_vn,
                updated_at=now,
            )
            sb1_b = StockBalance(
                source_namespace=source_namespace,
                location_id=loc_b.id,
                product_id=prod_1.id,
                opening_quantity=0,
                posted_movements_net=0,
                on_hand_quantity=0,
                reserved_quantity=0,
                inbound_in_transit_quantity=0,
                outbound_in_transit_quantity=0,
                pending_po_inbound_quantity=0,
                reorder_level=5,
                cutover_snapshot_date=today_vn,
                updated_at=now,
            )
            sb2_a = StockBalance(
                source_namespace=source_namespace,
                location_id=loc_a.id,
                product_id=prod_2.id,
                opening_quantity=2,
                posted_movements_net=0,
                on_hand_quantity=2,
                reserved_quantity=0,
                inbound_in_transit_quantity=0,
                outbound_in_transit_quantity=0,
                pending_po_inbound_quantity=0,
                reorder_level=10,
                cutover_snapshot_date=today_vn,
                updated_at=now,
            )
            session.add_all([sb1_a, sb1_b, sb2_a])
            session.flush()

            # Ledger entry with unit_cost so we can verify RBAC cost stripping on /inventory/movements & detail
            session.add(
                StockLedgerEntry(
                    public_id=f"sle_{uuid.uuid4().hex[:16]}",
                    source_namespace=source_namespace,
                    location_id=loc_a.id,
                    product_id=prod_1.id,
                    movement_type="PURCHASE_RECEIPT",
                    quantity_before=10,
                    quantity_delta=10,
                    quantity_after=20,
                    unit_cost=Decimal("24000.00"),
                    cost_basis_status="VERIFIED_RECEIPT_COST",
                    reference_doc_type="GOODS_RECEIPT",
                    reference_doc_id="prc_test_01",
                    reference_code="PNK-TEST-01",
                    reason="Nhập mua kiểm thử giá vốn",
                    created_by_user_id=admin.id,
                    occurred_at=now,
                )
            )

            # Expired lot of 5 units at loc_a for prod_1 -> non_sellable = 5, sellable = 20 - 2 - 5 = 13
            session.add(
                InventoryLot(
                    public_id=f"lot_{uuid.uuid4().hex[:16]}",
                    source_namespace=source_namespace,
                    location_id=loc_a.id,
                    product_id=prod_1.id,
                    lot_code="LOT-EXP-01",
                    expiry_date=today_vn - timedelta(days=3),
                    expiry_date_type="EXPIRY",
                    received_date=today_vn - timedelta(days=30),
                    initial_quantity=5,
                    remaining_quantity=5,
                    quarantined_quantity=0,
                    status="ACTIVE",
                    source_type="OPENING_ASSIGNMENT",
                    created_by_user_id=admin.id,
                    created_at=now,
                    updated_at=now,
                )
            )

            # Publish prod_1 online so we can verify published filter & auto-unpublish on INACTIVE
            session.add(
                CommerceProductProfile(
                    source_namespace=source_namespace,
                    product_id=prod_1.id,
                    slug="sua-tuoi-tiet-trung-1l",
                    is_published_online=True,
                    created_at=now,
                    updated_at=now,
                )
            )

            session.commit()
            return {
                "loc_a_id": loc_a.public_id,
                "loc_b_id": loc_b.public_id,
                "prod_1_id": prod_1.public_id,
                "prod_2_id": prod_2.public_id,
            }
    finally:
        engine.dispose()


def test_products_and_inventory_unified_stock_rbac_lots_and_unpublish(
    sales_pg_env: SalesPgTestContext,
) -> None:
    ns = sales_pg_env.settings.sales_default_namespace
    ids = _seed_products_inventory_fixture(sales_pg_env.scoped_dsn, ns)

    with TestClient(app) as client:
        admin_h = _login_bearer(client, username="pi_admin", password="AdminPass#2026!")
        viewer_h = _login_bearer(client, username="pi_viewer", password="ViewerPass#2026!")
        bm_h = _login_bearer(client, username="pi_branch_mgr", password="BranchPass#2026!")

        # 1. Unified StockBalance truth between /products and /inventory/workspace + /inventory/balances
        ws_res = client.get("/api/v1/inventory/workspace", headers=admin_h)
        assert ws_res.status_code == 200, ws_res.text
        ws = ws_res.json()
        assert ws["total_on_hand_units"] == 22
        assert ws["total_reserved_units"] == 2
        assert ws["total_non_sellable_units"] == 5
        assert ws["total_sellable_units"] == 15  # 13 (prod_1) + 2 (prod_2)

        prod_res = client.get("/api/v1/products", headers=admin_h)
        assert prod_res.status_code == 200, prod_res.text
        prod_body = prod_res.json()
        assert prod_body["summary"]["stock_source_mode"] == "STOCK_LEDGER"
        assert prod_body["summary"]["total_on_hand_units"] == ws["total_on_hand_units"]
        assert prod_body["summary"]["total_sellable_units"] == ws["total_sellable_units"]
        assert prod_body["summary"]["total_reserved_units"] == ws["total_reserved_units"]
        assert prod_body["summary"]["total_non_sellable_units"] == ws["total_non_sellable_units"]
        assert prod_body["summary"]["published_online_count"] == 1
        assert prod_body["summary"]["incomplete_info_count"] == 2  # both lack media

        by_code = {it["product_code"]: it for it in prod_body["items"]}
        assert by_code["SP0001"]["on_hand_quantity"] == 20
        assert by_code["SP0001"]["reserved_quantity"] == 2
        assert by_code["SP0001"]["non_sellable_quantity"] == 5
        assert by_code["SP0001"]["available_quantity"] == 13
        assert by_code["SP0001"]["is_published_online"] is True

        # Product detail reads StockBalance breakdown (not stale InventoryLocationStock)
        det_res = client.get(f"/api/v1/products/{ids['prod_1_id']}", headers=admin_h)
        assert det_res.status_code == 200, det_res.text
        det = det_res.json()
        assert det["product"]["available_quantity"] == 13
        loc_a_row = next(r for r in det["location_stocks"] if r["location_id"] == ids["loc_a_id"])
        assert loc_a_row["quantity_on_hand"] == 20
        assert loc_a_row["reserved_quantity"] == 2
        assert loc_a_row["non_sellable_quantity"] == 5
        assert loc_a_row["available_quantity"] == 13
        assert loc_a_row["pending_po_quantity"] == 4

        # 2. Filters on /api/v1/products (published_filter, stock_level, incomplete + cost anti-side-channel)
        pub_only = client.get("/api/v1/products?published_filter=PUBLISHED", headers=admin_h)
        assert pub_only.status_code == 200
        assert pub_only.json()["total"] == 1
        assert pub_only.json()["items"][0]["product_code"] == "SP0001"

        low_only = client.get("/api/v1/products?stock_level=LOW_STOCK", headers=admin_h)
        assert low_only.status_code == 200
        assert low_only.json()["total"] == 1
        assert low_only.json()["items"][0]["product_code"] == "SP0002"

        miss_cost = client.get("/api/v1/products?incomplete=missing_cost", headers=admin_h)
        assert miss_cost.status_code == 200
        assert miss_cost.json()["total"] == 1
        assert miss_cost.json()["items"][0]["product_code"] == "SP0002"

        # Viewer lacking finance:view_cost cannot probe missing_cost (neutralized -> sees all 2)
        viewer_miss_cost = client.get("/api/v1/products?incomplete=missing_cost", headers=viewer_h)
        assert viewer_miss_cost.status_code == 200
        assert viewer_miss_cost.json()["total"] == 2

        # 3. RBAC cost stripping on /inventory/balances, /inventory/balances/{loc}/{prod}, and /inventory/movements
        bal_viewer = client.get("/api/v1/inventory/balances", headers=viewer_h)
        assert bal_viewer.status_code == 200
        for row in bal_viewer.json()["items"]:
            assert row["reference_catalog_cost"] is None
            assert row["latest_verified_unit_cost"] is None
            assert row["verified_weighted_avg_unit_cost"] is None

        bal_det_viewer = client.get(
            f"/api/v1/inventory/balances/{ids['loc_a_id']}/SKU-MILK-01",
            headers=viewer_h,
        )
        assert bal_det_viewer.status_code == 200
        assert bal_det_viewer.json()["balance"]["latest_verified_unit_cost"] is None
        assert all(m["unit_cost"] is None for m in bal_det_viewer.json()["movements"])

        mv_viewer = client.get("/api/v1/inventory/movements?product_id=SP000", headers=viewer_h)
        assert mv_viewer.status_code == 200  # partial search returns 200 (never 404!)
        assert mv_viewer.json()["total"] >= 1
        assert all(m["unit_cost"] is None for m in mv_viewer.json()["items"])

        # Vietnamese diacritic-insensitive search on /inventory/balances & SP0001 search on /inventory/lots
        bal_vi = client.get("/api/v1/inventory/balances?q=sua+tuoi", headers=admin_h)
        assert bal_vi.status_code == 200
        assert bal_vi.json()["total"] >= 1

        lots_sp = client.get("/api/v1/inventory/lots?q=SP0001", headers=admin_h)
        assert lots_sp.status_code == 200
        assert lots_sp.json()["total"] == 1
        assert lots_sp.json()["items"][0]["lot_code"] == "LOT-EXP-01"

        # 4. dispatch_transfer blocks dispatching expired/non-sellable stock (sellable=13, requesting 15 -> 409)
        trf_create = client.post(
            "/api/v1/inventory/transfers",
            headers=admin_h,
            json={
                "source_location_id": ids["loc_a_id"],
                "destination_location_id": ids["loc_b_id"],
                "note": "Thử điều chuyển vượt tồn khả dụng do có lô hết hạn",
                "lines": [{"product_id": "SP0001", "requested_qty": 15}],
            },
        )
        assert trf_create.status_code == 201, trf_create.text
        trf_id = trf_create.json()["transfer_id"]
        assert trf_create.json()["lines"][0]["product_code"] == "SP0001"

        trf_dispatch = client.post(
            f"/api/v1/inventory/transfers/{trf_id}/dispatch",
            headers=admin_h,
            json={"idempotency_key": f"disp_{uuid.uuid4().hex[:12]}"},
        )
        assert trf_dispatch.status_code == 409, trf_dispatch.text
        assert trf_dispatch.json()["error_code"] == "INSUFFICIENT_STOCK"

        # 5. CSV export contains SP0001 product_code and round-trips cleanly
        csv_res = client.get("/api/v1/products/export.csv", headers=admin_h)
        assert csv_res.status_code == 200
        csv_text = csv_res.content.decode("utf-8-sig")
        assert "product_code,product_id," in csv_text
        assert "SP0001,SKU-MILK-01," in csv_text
        pv_res = client.post(
            "/api/v1/products/preview",
            headers=admin_h,
            json={"filename": "rt.csv", "csv_text": csv_text, "source_confirmed": True},
        )
        assert pv_res.status_code == 200, pv_res.text
        assert pv_res.json()["conflict_products_count"] == 0
        assert pv_res.json()["duplicate_products_count"] == 2

        # 6. Branch manager (SCOPED) cannot write master catalog -> 403
        bm_patch = client.patch(
            f"/api/v1/products/{ids['prod_1_id']}",
            headers=bm_h,
            json={"product_name": "Không được phép"},
        )
        assert bm_patch.status_code == 403

        # 7. Admin sets prod_1 INACTIVE -> automatically unpublishes CommerceProductProfile
        inact_res = client.patch(
            f"/api/v1/products/{ids['prod_1_id']}",
            headers=admin_h,
            json={"status": "INACTIVE"},
        )
        assert inact_res.status_code == 200, inact_res.text
        assert inact_res.json()["status"] == "INACTIVE"
        assert inact_res.json()["is_published_online"] is False

        engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as session:
                prof_after = session.scalar(
                    select(CommerceProductProfile).where(
                        CommerceProductProfile.source_namespace == ns,
                        CommerceProductProfile.slug == "sua-tuoi-tiet-trung-1l",
                    )
                )
                assert prof_after is not None
                assert prof_after.is_published_online is False
        finally:
            engine.dispose()

        after_list = client.get("/api/v1/products", headers=admin_h)
        assert after_list.status_code == 200
        assert after_list.json()["summary"]["published_online_count"] == 0
