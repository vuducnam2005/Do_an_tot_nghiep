from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterator

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text

from app.core.business_time import vietnam_date
from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.inventory.models import StockBalance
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
from app.modules.purchasing.cost_sync import (
    compute_logical_cost_price,
    ensure_logical_product_costs,
)
from app.modules.purchasing.models import Supplier, SupplierPaymentDisbursement
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration

_LOC_UNK = "loc_77aa000000000000"
_LOC_WH = "loc_77aa000000000001"
_LOC_Q1 = "loc_77aa000000000002"
_LOC_Q7 = "loc_77aa000000000003"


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


def test_alembic_0077_upgrade_downgrade_roundtrip(
    sales_pg_env: SalesPgTestContext,
) -> None:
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
            insp_up = inspect(conn)
            assert "supplier_payment_disbursements" in set(
                insp_up.get_table_names(schema=sales_pg_env.schema_name)
            )
            grn_cols = {
                c["name"]
                for c in insp_up.get_columns("goods_receipts", schema=sales_pg_env.schema_name)
            }
            assert {
                "paid_amount_vnd",
                "returned_credit_amount_vnd",
                "payment_due_date",
            }.issubset(grn_cols)

            command.downgrade(cfg, "20270118_0076")
            conn.commit()
            insp_down = inspect(conn)
            assert "supplier_payment_disbursements" not in set(
                insp_down.get_table_names(schema=sales_pg_env.schema_name)
            )
            grn_cols_down = {
                c["name"]
                for c in insp_down.get_columns("goods_receipts", schema=sales_pg_env.schema_name)
            }
            assert "paid_amount_vnd" not in grn_cols_down

            command.upgrade(cfg, "head")
            conn.commit()
            assert "supplier_payment_disbursements" in set(
                inspect(conn).get_table_names(schema=sales_pg_env.schema_name)
            )
    finally:
        engine.dispose()


def test_compute_logical_cost_price_respects_category_bands_and_bounds() -> None:
    # Staples / Dairy / Beverages: 75% - 82% of selling price
    c_milk = compute_logical_cost_price(
        Decimal("32000"), category_name="Sữa và sản phẩm sữa", product_key="ns:MILK-1"
    )
    assert Decimal("23900") <= c_milk <= Decimal("26500")
    assert Decimal("0") < c_milk < Decimal("32000")

    # Fresh / Frozen / Confectionery: 70% - 77%
    c_cake = compute_logical_cost_price(
        Decimal("50000"), category_name="Bánh kẹo", product_key="ns:CAKE-1"
    )
    assert Decimal("34500") <= c_cake <= Decimal("39000")
    assert Decimal("0") < c_cake < Decimal("50000")

    # Personal Care / Home Cleaning / Baby: 64% - 73%
    c_soap = compute_logical_cost_price(
        Decimal("100000"), category_name="Chăm sóc cá nhân", product_key="ns:SOAP-1"
    )
    assert Decimal("63500") <= c_soap <= Decimal("73500")
    assert Decimal("0") < c_soap < Decimal("100000")

    # Deterministic idempotency
    assert c_soap == compute_logical_cost_price(
        Decimal("100000"), category_name="Chăm sóc cá nhân", product_key="ns:SOAP-1"
    )


def test_cost_sync_quick_receipt_cashflow_debt_and_rbac_end_to_end(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    ns = "ns_cashflow_e2e"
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

    with session_scope(settings) as session:
        admin_u = AuthUser(
            username="cf_admin",
            display_name="Chủ Doanh Nghiệp",
            password_hash=hash_password("CashflowAdm!1234"),
            role="admin",
            is_admin=True,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        bm_q1 = AuthUser(
            username="cf_bm_q1",
            display_name="Quản lý Cơ sở Q1",
            password_hash=hash_password("CashflowBm1!1234"),
            role="branch_manager",
            is_admin=False,
            is_active=True,
            location_access_mode="SCOPED",
            must_change_password=False,
        )
        staff_q1 = AuthUser(
            username="cf_staff_q1",
            display_name="Nhân viên Q1",
            password_hash=hash_password("CashflowStf!1234"),
            role="branch_staff",
            is_admin=False,
            is_active=True,
            location_access_mode="SCOPED",
            must_change_password=False,
        )
        viewer_u = AuthUser(
            username="cf_viewer",
            display_name="Người xem",
            password_hash=hash_password("CashflowVw!12345"),
            role="viewer",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        session.add_all([admin_u, bm_q1, staff_q1, viewer_u])
        session.flush()

        loc_unk = OrgLocation(
            public_id=_LOC_UNK,
            source_namespace=ns,
            location_code="UNKNOWN",
            location_name="Chưa xác định",
            location_type="UNKNOWN",
            status="ACTIVE",
            is_system_unknown=True,
        )
        loc_wh = OrgLocation(
            public_id=_LOC_WH,
            source_namespace=ns,
            location_code="KHO-TONG",
            location_name="Kho trung tâm",
            location_type="WAREHOUSE",
            status="ACTIVE",
            legacy_inventory_location="Kho trung tâm",
        )
        loc_q1 = OrgLocation(
            public_id=_LOC_Q1,
            source_namespace=ns,
            location_code="HN01",
            location_name="Cơ sở Quận 1",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Cơ sở Quận 1",
        )
        loc_q7 = OrgLocation(
            public_id=_LOC_Q7,
            source_namespace=ns,
            location_code="HN02",
            location_name="Cơ sở Quận 7",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Cơ sở Quận 7",
        )
        session.add_all([loc_unk, loc_wh, loc_q1, loc_q7])
        session.flush()

        session.add_all(
            [
                UserLocationMembership(
                    user_id=bm_q1.id, location_id=loc_q1.id, source_namespace=ns, is_active=True
                ),
                UserLocationMembership(
                    user_id=staff_q1.id, location_id=loc_q1.id, source_namespace=ns, is_active=True
                ),
                OrgChannelLocationMapping(
                    public_id="map_77aa000000000001",
                    source_namespace=ns,
                    legacy_channel="Cơ sở Quận 1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_ADMIN_MAPPING",
                ),
                OrgChannelLocationMapping(
                    public_id="map_77aa000000000002",
                    source_namespace=ns,
                    legacy_channel="Cơ sở Quận 7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_ADMIN_MAPPING",
                ),
            ]
        )

        sup = Supplier(
            public_id="sup_77aa00000000000001",
            source_namespace=ns,
            supplier_code="NCC-CHINH",
            supplier_name="Công ty Phân phối Hàng Tiêu Dùng Hà Nội",
            default_lead_time_days=2,
            payment_terms_days=15,
            status="ACTIVE",
            created_by_user_id=admin_u.id,
            updated_by_user_id=admin_u.id,
        )
        session.add(sup)
        session.flush()
        sup_pub_id = sup.public_id

        cat_milk = ProductCategory(
            public_id="cat_77aa000000000001",
            source_namespace=ns,
            name="Sữa và sản phẩm sữa",
            normalized_name="sua va san pham sua",
        )
        cat_care = ProductCategory(
            public_id="cat_77aa000000000002",
            source_namespace=ns,
            name="Chăm sóc cá nhân",
            normalized_name="cham soc ca nhan",
        )
        session.add_all([cat_milk, cat_care])
        session.flush()

        # p_missing: NULL cost_price; p_illogical: cost >= selling; p_ok: already valid cost
        p_missing = Product(
            public_id="prd_77aa000000000001",
            source_namespace=ns,
            external_product_id="SKU-MILK-1",
            product_name="Sữa tươi tiệt trùng 1L",
            category_id=cat_milk.id,
            unit="Hộp",
            selling_price=Decimal("36000"),
            cost_price=None,
            currency="VND",
            reorder_point=20,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=admin_u.id,
            updated_by_user_id=admin_u.id,
        )
        p_illogical = Product(
            public_id="prd_77aa000000000002",
            source_namespace=ns,
            external_product_id="SKU-CARE-1",
            product_name="Dầu gội dưỡng tóc 650ml",
            category_id=cat_care.id,
            unit="Chai",
            selling_price=Decimal("150000"),
            cost_price=Decimal("160000"),  # Illogical: cost > selling!
            currency="VND",
            reorder_point=10,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=admin_u.id,
            updated_by_user_id=admin_u.id,
        )
        p_ok = Product(
            public_id="prd_77aa000000000003",
            source_namespace=ns,
            external_product_id="SKU-RICE-1",
            product_name="Gạo ST25 túi 5kg",
            category_id=cat_milk.id,
            unit="Túi",
            selling_price=Decimal("140000"),
            cost_price=Decimal("100000"),
            currency="VND",
            reorder_point=10,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=admin_u.id,
            updated_by_user_id=admin_u.id,
        )
        session.add_all([p_missing, p_illogical, p_ok])
        session.flush()

        # Opening stock for cutover
        session.add_all(
            [
                InventoryItem(product_id=p_missing.id, source_namespace=ns, on_hand_quantity=20),
                InventoryItem(product_id=p_illogical.id, source_namespace=ns, on_hand_quantity=10),
                InventoryItem(product_id=p_ok.id, source_namespace=ns, on_hand_quantity=50),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p_missing.id,
                    location="Cơ sở Quận 1",
                    snapshot_date=date(2026, 12, 20),
                    quantity_on_hand=20,
                    reorder_level=20,
                    unit="Hộp",
                    currency="VND",
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p_illogical.id,
                    location="Cơ sở Quận 1",
                    snapshot_date=date(2026, 12, 20),
                    quantity_on_hand=10,
                    reorder_level=10,
                    unit="Chai",
                    currency="VND",
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p_ok.id,
                    location="Cơ sở Quận 1",
                    snapshot_date=date(2026, 12, 20),
                    quantity_on_hand=50,
                    reorder_level=10,
                    unit="Túi",
                    currency="VND",
                ),
            ]
        )
        session.commit()

    with _override_settings(settings):
        with TestClient(app) as client:
            adm_h = _login_headers(client, "cf_admin", "CashflowAdm!1234")
            bm1_h = _login_headers(client, "cf_bm_q1", "CashflowBm1!1234")
            stf_h = _login_headers(client, "cf_staff_q1", "CashflowStf!1234")
            vw_h = _login_headers(client, "cf_viewer", "CashflowVw!12345")

            # Apply stock cutover first
            st_cut = client.post("/api/v1/inventory/cutover/stage", headers=adm_h, json={"notes": "Cutover CF"})
            assert st_cut.status_code == 201, st_cut.text
            cut_id = st_cut.json()["cutover"]["cutover_id"]
            assert client.post(f"/api/v1/inventory/cutover/{cut_id}/apply", headers=adm_h).status_code == 200

            # 1. Run idempotent logical cost synchronization
            with session_scope(settings) as sync_sess:
                rep1 = ensure_logical_product_costs(sync_sess, source_namespace=ns, declare_uncosted_stock=True)
                assert rep1.products_checked == 3
                assert rep1.products_cost_updated == 2  # p_missing + p_illogical fixed; p_ok untouched!
                assert rep1.terms_created == 3
                assert rep1.declarations_created == 3
                assert rep1.balances_costed == 3

                # Second run must be strictly idempotent (zero changes)
                rep2 = ensure_logical_product_costs(sync_sess, source_namespace=ns, declare_uncosted_stock=True)
                assert rep2.products_cost_updated == 0
                assert rep2.terms_created == 0
                assert rep2.terms_updated == 0
                assert rep2.declarations_created == 0

            # Verify 100% logical cost_price < selling_price for Admin & Branch Manager, hidden for Staff & Viewer
            adm_prods = client.get("/api/v1/products", headers=adm_h).json()
            assert adm_prods["summary"]["cost_visibility"] == "VISIBLE"
            for item in adm_prods["items"]:
                assert item["cost_price"] is not None
                assert Decimal(item["cost_price"]) > 0
                assert Decimal(item["cost_price"]) < Decimal(item["selling_price"])
                assert item["unit_profit"] is not None and Decimal(item["unit_profit"]) > 0
                assert item["gross_margin_pct"] is not None and float(item["gross_margin_pct"]) > 0

            bm1_prods = client.get("/api/v1/products", headers=bm1_h).json()
            assert bm1_prods["summary"]["cost_visibility"] == "VISIBLE"
            assert all(item["cost_price"] is not None for item in bm1_prods["items"])

            stf_prods = client.get("/api/v1/products", headers=stf_h).json()
            assert stf_prods["summary"]["cost_visibility"] == "RESTRICTED"
            assert all(item["cost_price"] is None and item["unit_profit"] is None for item in stf_prods["items"])

            vw_prods = client.get("/api/v1/products", headers=vw_h).json()
            assert vw_prods["summary"]["cost_visibility"] == "RESTRICTED"
            assert all(item["cost_price"] is None for item in vw_prods["items"])

            # 2. Record 1 confirmed PAID counter sale at Q1 today: 5 x SKU-RICE-1 @ 140,000 = 700,000 VND (COGS = 500,000, Gross Profit = 200,000)
            today_iso = vietnam_date(datetime.now(timezone.utc)).isoformat()
            draft_sale = client.post(
                "/api/v1/sales/operational-orders",
                headers=bm1_h,
                json={
                    "location_id": _LOC_Q1,
                    "sale_date": today_iso,
                    "payment_method": "CASH_MANUAL",
                    "payment_status": "PAID_MANUAL",
                    "lines": [{"product_id": "SKU-RICE-1", "quantity_sold": 5}],
                },
            )
            assert draft_sale.status_code == 201, draft_sale.text
            sale_id = draft_sale.json()["sale_id"]
            confirm_sale = client.post(
                f"/api/v1/sales/operational-orders/{sale_id}/confirm",
                headers=bm1_h,
                json={"payment_method": "CASH_MANUAL", "payment_status": "PAID_MANUAL"},
            )
            assert confirm_sale.status_code == 200, confirm_sale.text

            # Baseline gross profit & cashflow BEFORE purchasing
            prof_before = client.get(
                f"/api/v1/finance/profitability?start_date={today_iso}&end_date={today_iso}",
                headers=adm_h,
            ).json()
            live_before = client.get("/api/v1/dashboard/live-today", headers=adm_h).json()
            cf_before = client.get("/api/v1/purchasing/cashflow-summary?preset=today", headers=adm_h).json()

            assert cf_before["sales_cash_in_vnd"] == "700000"
            assert cf_before["purchase_cash_out_vnd"] == "0"
            assert cf_before["net_operating_cashflow_vnd"] == "700000"
            assert cf_before["outstanding_payable_vnd"] == "0"
            assert prof_before["net_revenue_after_returns_vnd"] == "700000"
            assert prof_before["verified_gross_profit_vnd"] == "200000"

            # 3. Guardrails: unit_cost <= 0 -> 422; unit_cost >= selling_price -> 422 COST_ABOVE_SELLING_PRICE
            bad_zero = client.post(
                "/api/v1/purchasing/quick-receipts",
                headers=adm_h,
                json={
                    "destination_location_id": _LOC_Q1,
                    "supplier_id": sup_pub_id,
                    "settlement_mode": "PAY_FULL",
                    "lines": [{"product_id": "SKU-RICE-1", "quantity": 10, "unit_cost_vnd": "0"}],
                },
            )
            assert bad_zero.status_code == 422

            bad_above = client.post(
                "/api/v1/purchasing/quick-receipts",
                headers=adm_h,
                json={
                    "destination_location_id": _LOC_Q1,
                    "supplier_id": sup_pub_id,
                    "settlement_mode": "PAY_FULL",
                    "lines": [{"product_id": "SKU-RICE-1", "quantity": 10, "unit_cost_vnd": "140000"}],
                },
            )
            assert bad_above.status_code == 422
            assert bad_above.json()["error_code"] == "COST_ABOVE_SELLING_PRICE"

            # Branch manager cannot change chain selling_price -> 403
            bm_sell_block = client.post(
                "/api/v1/purchasing/quick-receipts",
                headers=bm1_h,
                json={
                    "destination_location_id": _LOC_Q1,
                    "settlement_mode": "PAY_FULL",
                    "lines": [
                        {
                            "product_id": "SKU-RICE-1",
                            "quantity": 10,
                            "unit_cost_vnd": "105000",
                            "new_selling_price_vnd": "155000",
                        }
                    ],
                },
            )
            assert bm_sell_block.status_code == 403

            # 4. Scenario A — PAY_FULL (100 units SKU-RICE-1 @ 100,000 = 10,000,000 VND) by Branch Manager Q1
            # Stock before at Q1: 50 - 5 sold = 45 @ 100,000 -> after: 145 @ 100,000 (WAC = 100,000)
            qr_full = client.post(
                "/api/v1/purchasing/quick-receipts",
                headers=bm1_h,
                json={
                    "destination_location_id": _LOC_Q1,
                    "supplier_id": sup_pub_id,
                    "settlement_mode": "PAY_FULL",
                    "payment_method": "BANK_TRANSFER",
                    "note": "Nhập gạo đợt 1 trả đủ ngay",
                    "idempotency_key": "qr-full-1",
                    "lines": [
                        {"product_id": "SKU-RICE-1", "quantity": 100, "unit_cost_vnd": "100000"}
                    ],
                },
            )
            assert qr_full.status_code == 201, qr_full.text
            qr_full_data = qr_full.json()
            assert qr_full_data["receipt"]["payment_settlement_status"] == "PAID"
            assert qr_full_data["receipt"]["total_actual_cost_amount"] == "10000000"
            assert qr_full_data["receipt"]["paid_amount_vnd"] == "10000000"
            assert qr_full_data["receipt"]["remaining_payable_vnd"] == "0"
            assert qr_full_data["disbursement"] is not None
            assert qr_full_data["disbursement"]["amount_vnd"] == "10000000"
            assert qr_full_data["disbursement"]["disbursement_code"].startswith("PC-")

            # Idempotent replay does NOT double-add stock or cash outflow!
            qr_replay = client.post(
                "/api/v1/purchasing/quick-receipts",
                headers=bm1_h,
                json={
                    "destination_location_id": _LOC_Q1,
                    "supplier_id": sup_pub_id,
                    "settlement_mode": "PAY_FULL",
                    "payment_method": "BANK_TRANSFER",
                    "note": "Nhập gạo đợt 1 trả đủ ngay",
                    "idempotency_key": "qr-full-1",
                    "lines": [
                        {"product_id": "SKU-RICE-1", "quantity": 100, "unit_cost_vnd": "100000"}
                    ],
                },
            )
            assert qr_replay.status_code == 201
            assert qr_replay.json()["idempotent_replay"] is True

            # Verify Stock increased 45 -> 145
            bal_q1 = client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SKU-RICE-1", headers=bm1_h).json()["balance"]
            assert bal_q1["on_hand_quantity"] == 145

            # Verify Cashflow deducted -10,000,000 while Revenue & Gross Profit are 100% UNCHANGED!
            cf_after_full = client.get("/api/v1/purchasing/cashflow-summary?preset=today", headers=adm_h).json()
            assert cf_after_full["sales_cash_in_vnd"] == "700000"
            assert cf_after_full["purchase_cash_out_vnd"] == "10000000"
            assert cf_after_full["net_operating_cashflow_vnd"] == "-9300000"
            assert cf_after_full["outstanding_payable_vnd"] == "0"

            prof_after_full = client.get(
                f"/api/v1/finance/profitability?start_date={today_iso}&end_date={today_iso}",
                headers=adm_h,
            ).json()
            live_after_full = client.get("/api/v1/dashboard/live-today", headers=adm_h).json()
            assert prof_after_full["net_revenue_after_returns_vnd"] == prof_before["net_revenue_after_returns_vnd"]
            assert prof_after_full["verified_gross_profit_vnd"] == prof_before["verified_gross_profit_vnd"]
            assert live_after_full["totals"]["net_revenue"] == live_before["totals"]["net_revenue"]
            assert live_after_full["totals"]["gross_profit"] == live_before["totals"]["gross_profit"]

            # 5. Scenario B — PAY_PARTIAL (100 units @ 100,000 = 10,000,000; upfront 4,000,000 -> debt 6,000,000)
            # Also test WAC shift: buy 55 units @ 120,000 -> total 145*100k + 55*120k = 21,100,000 / 200 = 105,500 WAC!
            # And for clean 10M partial math, buy 100 units SKU-CARE-1 @ 100,000 = 10,000,000 (selling = 150,000)
            qr_partial = client.post(
                "/api/v1/purchasing/quick-receipts",
                headers=bm1_h,
                json={
                    "destination_location_id": _LOC_Q1,
                    "supplier_id": sup_pub_id,
                    "settlement_mode": "PAY_PARTIAL",
                    "payment_method": "CASH",
                    "upfront_paid_vnd": "4000000",
                    "payment_due_date": "2027-01-15",
                    "note": "Trả trước 4 triệu, nợ 6 triệu",
                    "lines": [
                        {"product_id": "SKU-CARE-1", "quantity": 100, "unit_cost_vnd": "100000"}
                    ],
                },
            )
            assert qr_partial.status_code == 201, qr_partial.text
            partial_grn_id = qr_partial.json()["receipt"]["receipt_id"]
            assert qr_partial.json()["receipt"]["payment_settlement_status"] == "PARTIALLY_PAID"
            assert qr_partial.json()["receipt"]["paid_amount_vnd"] == "4000000"
            assert qr_partial.json()["receipt"]["remaining_payable_vnd"] == "6000000"

            cf_after_part = client.get("/api/v1/purchasing/cashflow-summary?preset=today", headers=adm_h).json()
            assert cf_after_part["purchase_cash_out_vnd"] == "14000000"
            assert cf_after_part["net_operating_cashflow_vnd"] == "-13300000"
            assert cf_after_part["outstanding_payable_vnd"] == "6000000"
            assert cf_after_part["unpaid_receipts_count"] == 1

            # Overpayment blocked (6,000,001 > 6,000,000) -> 409 PAYMENT_EXCEEDS_REMAINING_PAYABLE
            overpay = client.post(
                f"/api/v1/purchasing/receipts/{partial_grn_id}/payments",
                headers=bm1_h,
                json={"amount_vnd": "6000001", "payment_method": "BANK_TRANSFER"},
            )
            assert overpay.status_code == 409
            assert overpay.json()["error_code"] == "PAYMENT_EXCEEDS_REMAINING_PAYABLE"

            # Pay exact remaining 6,000,000 -> PAID, debt = 0, cash_out = 20,000,000!
            pay_rest = client.post(
                f"/api/v1/purchasing/receipts/{partial_grn_id}/payments",
                headers=bm1_h,
                json={
                    "amount_vnd": "6000000",
                    "payment_method": "BANK_TRANSFER",
                    "reference_note": "Tất toán phần còn lại",
                    "idempotency_key": "pay-rest-1",
                },
            )
            assert pay_rest.status_code == 201, pay_rest.text
            assert pay_rest.json()["receipt"]["payment_settlement_status"] == "PAID"
            assert pay_rest.json()["receipt"]["remaining_payable_vnd"] == "0"

            # Paying again after PAID -> 409 RECEIPT_ALREADY_FULLY_PAID
            pay_again = client.post(
                f"/api/v1/purchasing/receipts/{partial_grn_id}/payments",
                headers=bm1_h,
                json={"amount_vnd": "10000", "payment_method": "CASH"},
            )
            assert pay_again.status_code == 409
            assert pay_again.json()["error_code"] == "RECEIPT_ALREADY_FULLY_PAID"

            cf_after_settle = client.get("/api/v1/purchasing/cashflow-summary?preset=today", headers=adm_h).json()
            assert cf_after_settle["purchase_cash_out_vnd"] == "20000000"
            assert cf_after_settle["outstanding_payable_vnd"] == "0"
            assert cf_after_settle["unpaid_receipts_count"] == 0

            # 6. Scenario C — CREDIT_PAY_LATER at Q7 by Admin + Admin updates selling_price + WAC verification
            # First test WAC on SKU-RICE-1: currently 145 @ 100,000 at Q1. Receive 55 @ 120,000 at Q7 -> chain WAC = 21,100,000 / 200 = 105,500!
            qr_credit = client.post(
                "/api/v1/purchasing/quick-receipts",
                headers=adm_h,
                json={
                    "destination_location_id": _LOC_Q7,
                    "supplier_id": sup_pub_id,
                    "settlement_mode": "CREDIT_PAY_LATER",
                    "payment_due_date": "2027-01-30",
                    "lines": [
                        {
                            "product_id": "SKU-RICE-1",
                            "quantity": 55,
                            "unit_cost_vnd": "120000",
                            "new_selling_price_vnd": "148000",
                        }
                    ],
                },
            )
            assert qr_credit.status_code == 201, qr_credit.text
            q7_grn_id = qr_credit.json()["receipt"]["receipt_id"]
            assert qr_credit.json()["receipt"]["payment_settlement_status"] == "UNPAID"
            assert qr_credit.json()["disbursement"] is None
            assert qr_credit.json()["receipt"]["remaining_payable_vnd"] == "6600000"

            # Verify Product.cost_price updated to exact WAC 105,500 and selling_price to 148,000!
            rice_detail = client.get("/api/v1/products/SKU-RICE-1", headers=adm_h).json()["product"]
            assert rice_detail["cost_price"] == "105500"
            assert rice_detail["selling_price"] == "148000"

            # 7. Strict RBAC cross-branch & non-cost checks!
            # BM Q1 cannot quick-receipt into Q7, cannot pay Q7 receipt, cannot view Q7 cashflow or disbursements
            assert (
                client.post(
                    "/api/v1/purchasing/quick-receipts",
                    headers=bm1_h,
                    json={
                        "destination_location_id": _LOC_Q7,
                        "settlement_mode": "PAY_FULL",
                        "lines": [{"product_id": "SKU-RICE-1", "quantity": 1, "unit_cost_vnd": "100000"}],
                    },
                ).status_code
                == 403
            )
            assert (
                client.post(
                    f"/api/v1/purchasing/receipts/{q7_grn_id}/payments",
                    headers=bm1_h,
                    json={"amount_vnd": "100000", "payment_method": "CASH"},
                ).status_code
                == 403
            )
            assert (
                client.get(f"/api/v1/purchasing/cashflow-summary?location_id={_LOC_Q7}", headers=bm1_h).status_code
                == 403
            )
            assert (
                client.get(f"/api/v1/purchasing/disbursements?location_id={_LOC_Q7}", headers=bm1_h).status_code
                == 403
            )

            # BM Q1 default cashflow sees ONLY Q1 (0 payable since Q7 payable is excluded!)
            bm1_cf = client.get("/api/v1/purchasing/cashflow-summary?preset=today", headers=bm1_h).json()
            assert bm1_cf["purchase_cash_out_vnd"] == "20000000"
            assert bm1_cf["outstanding_payable_vnd"] == "0"
            assert len(bm1_cf["by_location"]) == 1
            assert bm1_cf["by_location"][0]["location_id"] == _LOC_Q1

            # Admin sees whole chain including Q7's 6,600,000 payable
            adm_cf = client.get("/api/v1/purchasing/cashflow-summary?preset=today", headers=adm_h).json()
            assert adm_cf["purchase_cash_out_vnd"] == "20000000"
            assert adm_cf["outstanding_payable_vnd"] == "6600000"
            assert adm_cf["unpaid_receipts_count"] == 1

            # Staff & Viewer strictly blocked 403 on cashflow, disbursements, quick-receipts, payments
            for low_h in (stf_h, vw_h):
                assert client.get("/api/v1/purchasing/cashflow-summary", headers=low_h).status_code == 403
                assert client.get("/api/v1/purchasing/disbursements", headers=low_h).status_code == 403
                assert (
                    client.post(
                        "/api/v1/purchasing/quick-receipts",
                        headers=low_h,
                        json={
                            "destination_location_id": _LOC_Q1,
                            "settlement_mode": "PAY_FULL",
                            "lines": [{"product_id": "SKU-RICE-1", "quantity": 1, "unit_cost_vnd": "100000"}],
                        },
                    ).status_code
                    == 403
                )
                assert (
                    client.post(
                        f"/api/v1/purchasing/receipts/{q7_grn_id}/payments",
                        headers=low_h,
                        json={"amount_vnd": "100000", "payment_method": "CASH"},
                    ).status_code
                    == 403
                )
                # Receipts list strips all cost & payable fields!
                rec_list = client.get("/api/v1/purchasing/receipts", headers=low_h)
                assert rec_list.status_code == 200
                for rec in rec_list.json()["items"]:
                    assert rec["total_actual_cost_amount"] is None
                    assert rec["paid_amount_vnd"] is None
                    assert rec["remaining_payable_vnd"] is None

            # Inventory reconciliation invariant remains 100% balanced!
            recon = client.get("/api/v1/inventory/reconcile", headers=adm_h)
            assert recon.status_code == 200
            assert recon.json()["equation_all_balanced"] is True
            assert recon.json()["legacy_inventory_items_match"] is True

            # Public Storefront catalog NEVER exposes cost_price or margin
            sf_res = client.get("/api/v1/storefront/catalog")
            assert sf_res.status_code == 200, sf_res.text
            raw_text = sf_res.text
            assert "cost_price" not in raw_text
            assert "unit_profit" not in raw_text
            assert "gross_margin_pct" not in raw_text
