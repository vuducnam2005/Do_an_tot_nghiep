from __future__ import annotations

from datetime import date
from decimal import Decimal
import uuid

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool
from sqlalchemy.orm import Session

from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _login_bearer,
    sales_pg_env,  # noqa: F401 - pytest fixture
)

pytestmark = pytest.mark.postgres_integration


def _seed_scoped_sales_fixture(scoped_dsn: str, source_namespace: str) -> dict[str, str]:
    engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            admin = AuthUser(
                username="rd_admin",
                display_name="Admin Redesign",
                password_hash=hash_password("AdminPass#2026!"),
                is_active=True,
                is_admin=True,
                role="admin",
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            bm = AuthUser(
                username="rd_branch_mgr",
                display_name="Quản lý CN A",
                password_hash=hash_password("MgrPass#2026!"),
                is_active=True,
                is_admin=False,
                role="branch_manager",
                location_access_mode="SCOPED",
                must_change_password=False,
            )
            staff = AuthUser(
                username="rd_branch_staff",
                display_name="Thu ngân CN A",
                password_hash=hash_password("StaffPass#2026!"),
                is_active=True,
                is_admin=False,
                role="branch_staff",
                location_access_mode="SCOPED",
                must_change_password=False,
            )
            session.add_all([admin, bm, staff])
            session.flush()

            loc_a = OrgLocation(
                public_id=f"loc_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                location_code="CN-A",
                location_name="Chi nhánh A",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            loc_b = OrgLocation(
                public_id=f"loc_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                location_code="CN-B",
                location_name="Chi nhánh B",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            session.add_all([loc_a, loc_b])
            session.flush()

            session.add_all(
                [
                    UserLocationMembership(
                        user_id=bm.id,
                        source_namespace=source_namespace,
                        location_id=loc_a.id,
                    ),
                    UserLocationMembership(
                        user_id=staff.id,
                        source_namespace=source_namespace,
                        location_id=loc_a.id,
                    ),
                ]
            )

            cat = ProductCategory(
                public_id=f"cat_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                name="Đồ uống",
                normalized_name="do uong",
            )
            session.add(cat)
            session.flush()

            prod = Product(
                public_id=f"prd_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                external_product_id="SKU-RD-01",
                product_code="SP0099",
                product_name="Sữa tươi nguyên chất 1L",
                category_id=cat.id,
                unit="hộp",
                selling_price=Decimal("45000"),
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            session.add(prod)
            session.flush()

            # Synthetic commerce_sync batch (must be hidden from Import History & classified ONLINE_STOREFRONT)
            comm_batch = SalesImportBatch(
                public_id=f"imp_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                source_profile="standard_retail_vnd",
                data_classification="DEMO_SYNTHETIC_DATA",
                currency="VND",
                original_filename="commerce_sync_ORD-SHOP-001.json",
                raw_artifact_relpath="commerce_sync/ORD-SHOP-001.json",
                file_checksum_sha256="a" * 64,
                file_size_bytes=120,
                import_status="COMMITTED",
                publish_status="PUBLISHED",
                total_rows=1,
                valid_rows=1,
                error_rows=0,
                warning_count=0,
                total_orders_in_file=1,
                new_orders_count=1,
                duplicate_orders_count=0,
                conflict_orders_count=0,
                inserted_orders_count=1,
                inserted_items_count=1,
                skipped_duplicate_orders_count=0,
                created_by_user_id=admin.id,
            )
            # Admin's failed-publish historical batch (to test scoped retry denial + scoped GET /imports 200)
            admin_batch = SalesImportBatch(
                public_id=f"imp_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                source_profile="standard_retail_vnd",
                data_classification="DEMO_SYNTHETIC_DATA",
                currency="VND",
                original_filename="admin_history.csv",
                raw_artifact_relpath="bronze/admin_history.csv",
                file_checksum_sha256="b" * 64,
                file_size_bytes=200,
                import_status="COMMITTED",
                publish_status="FAILED_PUBLISH",
                total_rows=1,
                valid_rows=1,
                error_rows=0,
                warning_count=0,
                total_orders_in_file=1,
                new_orders_count=1,
                duplicate_orders_count=0,
                conflict_orders_count=0,
                inserted_orders_count=1,
                inserted_items_count=1,
                skipped_duplicate_orders_count=0,
                created_by_user_id=admin.id,
            )
            session.add_all([comm_batch, admin_batch])
            session.flush()

            online_order = SalesOrder(
                public_id=f"ord_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                external_order_id="WEB-2026-001",
                order_date=date(2026, 11, 15),
                channel="Online",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=1,
                total_quantity=2,
                total_revenue=Decimal("90000"),
                content_hash_sha256="c" * 64,
                import_batch_id=comm_batch.id,
                location_id=loc_a.id,
            )
            hist_order = SalesOrder(
                public_id=f"ord_{uuid.uuid4().hex[:16]}",
                source_namespace=source_namespace,
                external_order_id="HIST-2026-001",
                order_date=date(2026, 11, 14),
                channel="POS",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=1,
                total_quantity=1,
                total_revenue=Decimal("45000"),
                content_hash_sha256="d" * 64,
                import_batch_id=admin_batch.id,
                location_id=loc_a.id,
            )
            session.add_all([online_order, hist_order])
            session.flush()

            session.add_all(
                [
                    SalesOrderItem(
                        order_id=online_order.id,
                        product_id="SKU-RD-01",
                        product_name="Sữa tươi nguyên chất 1L",
                        category="Đồ uống",
                        quantity=2,
                        unit_price=Decimal("45000"),
                        line_revenue=Decimal("90000"),
                        source_row_number=2,
                    ),
                    SalesOrderItem(
                        order_id=hist_order.id,
                        product_id="SKU-RD-01",
                        product_name="Sữa tươi nguyên chất 1L",
                        category="Đồ uống",
                        quantity=1,
                        unit_price=Decimal("45000"),
                        line_revenue=Decimal("45000"),
                        source_row_number=3,
                    ),
                ]
            )
            session.commit()
            return {
                "loc_a_id": loc_a.public_id,
                "loc_b_id": loc_b.public_id,
                "prod_id": prod.public_id,
                "admin_batch_id": admin_batch.public_id,
                "online_order_id": online_order.public_id,
                "hist_order_id": hist_order.public_id,
            }
    finally:
        engine.dispose()


def test_sales_redesign_rbac_imports_storefront_origin_and_price_override(
    sales_pg_env: SalesPgTestContext,  # noqa: F811
) -> None:
    ids = _seed_scoped_sales_fixture(
        sales_pg_env.scoped_dsn,
        sales_pg_env.settings.sales_default_namespace,
    )

    with TestClient(app) as client:
        hdr_admin = _login_bearer(client, username="rd_admin", password="AdminPass#2026!")
        hdr_bm = _login_bearer(client, username="rd_branch_mgr", password="MgrPass#2026!")
        hdr_staff = _login_bearer(client, username="rd_branch_staff", password="StaffPass#2026!")

        # 1. GET /imports for scoped branch_manager MUST return 200 (not 500) and hide other users + commerce_sync
        res_bm_imp = client.get("/api/v1/sales/imports", headers=hdr_bm)
        assert res_bm_imp.status_code == 200, res_bm_imp.text
        assert res_bm_imp.json()["total"] == 0

        # Admin sees admin_history.csv but NEVER commerce_sync/*
        res_adm_imp = client.get("/api/v1/sales/imports", headers=hdr_admin)
        assert res_adm_imp.status_code == 200
        filenames = [b["filename"] for b in res_adm_imp.json()["items"]]
        assert "admin_history.csv" in filenames
        assert all(not fn.startswith("commerce_sync/") for fn in filenames)

        # 2. Scoped branch_manager MUST be blocked from retrying admin's batch (403)
        res_retry = client.post(
            f"/api/v1/sales/imports/{ids['admin_batch_id']}/retry",
            headers=hdr_bm,
            json={},
        )
        assert res_retry.status_code == 403, res_retry.text

        # 3. GET /orders distinguishes ONLINE_STOREFRONT vs HISTORICAL_IMPORT, never fabricates historical statuses,
        #    and supports searching by SP0099
        res_orders = client.get("/api/v1/sales/orders?q=SP0099", headers=hdr_admin)
        assert res_orders.status_code == 200, res_orders.text
        body = res_orders.json()
        assert body["total"] == 2
        by_ext = {item["external_order_id"]: item for item in body["items"]}
        assert by_ext["WEB-2026-001"]["order_origin"] == "ONLINE_STOREFRONT"
        assert by_ext["HIST-2026-001"]["order_origin"] == "HISTORICAL_IMPORT"
        assert by_ext["HIST-2026-001"]["order_status"] is None
        assert by_ext["HIST-2026-001"]["payment_status"] is None
        assert by_ext["HIST-2026-001"]["stock_issue_status"] is None
        assert len(body["available_locations"]) == 2

        # Filter origin=ONLINE_STOREFRONT returns only WEB-2026-001
        res_online = client.get(
            "/api/v1/sales/orders?origin=ONLINE_STOREFRONT",
            headers=hdr_admin,
        )
        assert res_online.status_code == 200
        assert [i["external_order_id"] for i in res_online.json()["items"]] == ["WEB-2026-001"]

        # Order detail includes product_code SP0099 and unit
        res_det = client.get(
            f"/api/v1/sales/orders/{ids['hist_order_id']}",
            headers=hdr_admin,
        )
        assert res_det.status_code == 200
        assert res_det.json()["items"][0]["product_code"] == "SP0099"
        assert res_det.json()["items"][0]["unit"] == "hộp"

        # 4. Operational workspace exposes can_override_price accurately
        ws_staff = client.get("/api/v1/sales/operational-workspace", headers=hdr_staff)
        assert ws_staff.status_code == 200
        assert ws_staff.json()["can_override_price"] is False
        ws_bm = client.get("/api/v1/sales/operational-workspace", headers=hdr_bm)
        assert ws_bm.status_code == 200
        assert ws_bm.json()["can_override_price"] is True

        # 5. branch_staff denied manual unit_price_override & >10% discount (403), allowed <=10%
        base_payload = {
            "location_id": ids["loc_a_id"],
            "sale_date": "2026-11-16",
            "lines": [
                {
                    "product_id": ids["prod_id"],
                    "quantity_sold": 1,
                    "unit_price_override": "1000",
                }
            ],
        }
        res_override_staff = client.post(
            "/api/v1/sales/operational-orders/quote",
            headers=hdr_staff,
            json=base_payload,
        )
        assert res_override_staff.status_code == 403, res_override_staff.text

        res_big_disc_staff = client.post(
            "/api/v1/sales/operational-orders/quote",
            headers=hdr_staff,
            json={
                "location_id": ids["loc_a_id"],
                "sale_date": "2026-11-16",
                "order_discount_type": "PERCENT",
                "order_discount_value": "25",
                "lines": [{"product_id": ids["prod_id"], "quantity_sold": 1}],
            },
        )
        assert res_big_disc_staff.status_code == 403, res_big_disc_staff.text

        # branch_manager allowed manual override
        res_override_bm = client.post(
            "/api/v1/sales/operational-orders/quote",
            headers=hdr_bm,
            json=base_payload,
        )
        assert res_override_bm.status_code == 200, res_override_bm.text

        # 6. Data Quality chain-scope RBAC & actionable issue aggregation
        assert client.get("/api/v1/quality/overview", headers=hdr_bm).status_code == 403
        assert client.get("/api/v1/quality/profiling", headers=hdr_bm).status_code == 403

        q_adm = client.get("/api/v1/quality/overview", headers=hdr_admin)
        assert q_adm.status_code == 200, q_adm.text
        q_body = q_adm.json()
        # With 0 snapshot rows, MUST NOT fabricate 100% score!
        assert q_body["score"]["status"] == "INSUFFICIENT_DATA"
        assert q_body["score"]["overall_score_pct"] is None
        issue_ids = {i["issue_id"] for i in q_body["issues"]}
        assert f"imp_{ids['admin_batch_id']}" in issue_ids
        assert "gap_missing_cost_price" in issue_ids
        assert "gap_missing_product_image" in issue_ids
