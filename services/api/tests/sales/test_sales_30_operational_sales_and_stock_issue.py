from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Iterator

from alembic import command
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text

from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.inventory.models import StockBalance, StockCutoverRun, StockLedgerEntry
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    OrganizationProfile,
    UserLocationMembership,
)
from app.modules.products.models import (
    InventoryItem,
    InventoryLocationStock,
    Product,
    ProductCategory,
    ProductPriceList,
    ProductPriceListItem,
    ProductVariant,
)
from app.modules.sales.operational_schemas import CreateOperationalSaleRequest
from app.modules.sales.worker import SalesImportWorker
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration

_LOC_UNK = "loc_30aa000000000000"
_LOC_Q1 = "loc_30aa000000000001"
_LOC_Q7 = "loc_30aa000000000002"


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


def test_operational_sale_schemas_reject_float_invalid_discounts_and_enforce_manual_payment_mode() -> None:
    with pytest.raises(ValidationError):
        CreateOperationalSaleRequest.model_validate(
            {
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "lines": [{"product_id": "SP-1", "quantity_sold": 1.5}],
            }
        )

    with pytest.raises(ValidationError):
        CreateOperationalSaleRequest.model_validate(
            {
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "lines": [{"product_id": "SP-1", "quantity_sold": 1, "unit_price_override": 25000.0}],
            }
        )

    with pytest.raises(ValidationError):
        CreateOperationalSaleRequest.model_validate(
            {
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "customer_mode": "ANONYMOUS",
                "external_customer_ref": "CUST-01",
                "lines": [{"product_id": "SP-1", "quantity_sold": 1}],
            }
        )

    with pytest.raises(ValidationError):
        CreateOperationalSaleRequest.model_validate(
            {
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "customer_mode": "EXTERNAL_REF",
                "lines": [{"product_id": "SP-1", "quantity_sold": 1}],
            }
        )

    with pytest.raises(ValidationError):
        CreateOperationalSaleRequest.model_validate(
            {
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "tax_mode": "VAT_EXCLUSIVE",
                "tax_rate_pct": "25",
                "lines": [{"product_id": "SP-1", "quantity_sold": 1}],
            }
        )

    with pytest.raises(ValidationError):
        CreateOperationalSaleRequest.model_validate(
            {
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "payment_method": "BANK_TRANSFER_MANUAL",
                "cash_received_amount": "100000",
                "lines": [{"product_id": "SP-1", "quantity_sold": 1}],
            }
        )

    valid = CreateOperationalSaleRequest.model_validate(
        {
            "location_id": _LOC_Q1,
            "sale_date": "2026-04-10",
            "customer_mode": "EXTERNAL_REF",
            "external_customer_ref": "KH-0099",
            "external_campaign_code": "KM-HE-2026",
            "order_discount_type": "PERCENT",
            "order_discount_value": "5",
            "tax_mode": "VAT_EXCLUSIVE",
            "tax_rate_pct": "8",
            "payment_method": "CASH_MANUAL",
            "payment_status": "PAID_MANUAL",
            "cash_received_amount": "500000",
            "lines": [{"product_id": "SP-1", "quantity_sold": 2}],
        }
    )
    assert valid.customer_mode == "EXTERNAL_REF"
    assert valid.external_customer_ref == "KH-0099"
    assert valid.external_campaign_code == "KM-HE-2026"


def test_alembic_0028_upgrade_downgrade_roundtrip(
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    expected_tables = {
        "operational_sale_orders",
        "operational_sale_lines",
        "operational_sale_events",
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

            command.downgrade(cfg, "20261126_0027")
            conn.commit()
            insp_down = inspect(conn)
            tables_down = set(insp_down.get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.isdisjoint(tables_down)

            command.upgrade(cfg, "head")
            conn.commit()
            tables_head = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_head)
    finally:
        engine.dispose()


def test_operational_sales_lifecycle_price_snapshots_discounts_vat_concurrency_immutability_csv_separation_receipt_and_overview_sync(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    ns = "ns_sales30_e2e"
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
        mgr_all = AuthUser(
            username="s30_mgr_all",
            display_name="Quản lý Toàn Chuỗi",
            password_hash=hash_password("Sales30Mgr!12345"),
            role="manager",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        mgr_q1 = AuthUser(
            username="s30_mgr_q1",
            display_name="Cửa hàng trưởng Quận 1",
            password_hash=hash_password("Sales30Q1!12345"),
            role="manager",
            is_admin=False,
            is_active=True,
            location_access_mode="SCOPED",
            must_change_password=False,
        )
        analyst_u = AuthUser(
            username="s30_analyst",
            display_name="Chuyên viên Phân tích",
            password_hash=hash_password("Sales30Ana!12345"),
            role="analyst",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        viewer_u = AuthUser(
            username="s30_viewer",
            display_name="Người xem Báo cáo",
            password_hash=hash_password("Sales30Vw!12345"),
            role="viewer",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        session.add_all([mgr_all, mgr_q1, analyst_u, viewer_u])
        session.flush()

        org_profile = OrganizationProfile(
            source_namespace=ns,
            business_name="Chuỗi Siêu Thị Minh Châu",
            default_currency="VND",
            default_timezone="Asia/Ho_Chi_Minh",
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
        loc_q1 = OrgLocation(
            public_id=_LOC_Q1,
            source_namespace=ns,
            location_code="CN-Q1",
            location_name="Cửa hàng Quận 1",
            location_type="STORE",
            status="ACTIVE",
            address="12 Nguyễn Huệ, Quận 1, TP.HCM",
            legacy_inventory_location="Cửa hàng Quận 1",
        )
        loc_q7 = OrgLocation(
            public_id=_LOC_Q7,
            source_namespace=ns,
            location_code="CN-Q7",
            location_name="Cửa hàng Quận 7",
            location_type="STORE",
            status="ACTIVE",
            address="88 Nguyễn Thị Thập, Quận 7, TP.HCM",
            legacy_inventory_location="Cửa hàng Quận 7",
        )
        session.add_all([org_profile, loc_unk, loc_q1, loc_q7])
        session.flush()

        session.add(
            UserLocationMembership(
                user_id=mgr_q1.id,
                location_id=loc_q1.id,
                source_namespace=ns,
                granted_by_user_id=mgr_all.id,
            )
        )
        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_3000000000000001",
                    source_namespace=ns,
                    legacy_channel="CH_Q1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_VERIFIED",
                    updated_by_user_id=mgr_all.id,
                ),
                OrgChannelLocationMapping(
                    public_id="map_3000000000000002",
                    source_namespace=ns,
                    legacy_channel="CH_Q7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_VERIFIED",
                    updated_by_user_id=mgr_all.id,
                ),
                OrgChannelLocationMapping(
                    public_id="map_3000000000000003",
                    source_namespace=ns,
                    legacy_channel="Sàn TMĐT Chưa Gán",
                    location_id=loc_unk.id,
                    mapping_status="UNMAPPED",
                    confidence_basis="AUTO_DISCOVERED",
                ),
            ]
        )

        cat_drink = ProductCategory(
            public_id="cat_30aa000000000001",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="do uong",
        )
        cat_food = ProductCategory(
            public_id="cat_30aa000000000002",
            source_namespace=ns,
            name="Bánh kẹo",
            normalized_name="banh keo",
        )
        session.add_all([cat_drink, cat_food])
        session.flush()

        p_coffee = Product(
            public_id="prd_30aa000000000001",
            source_namespace=ns,
            external_product_id="SP-COFFEE",
            product_name="Cà phê Rang Xay 250g",
            category_id=cat_drink.id,
            status="ACTIVE",
            unit="gói",
            selling_price=Decimal("80000.00"),
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_biscuit = Product(
            public_id="prd_30aa000000000002",
            source_namespace=ns,
            external_product_id="SP-BISCUIT",
            product_name="Bánh Quy Bơ Đan Mạch",
            category_id=cat_food.id,
            status="ACTIVE",
            unit="hộp",
            selling_price=Decimal("50000.00"),
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_tea = Product(
            public_id="prd_30aa000000000003",
            source_namespace=ns,
            external_product_id="SP-TEA",
            product_name="Trà Ô Long Thượng Hạng",
            category_id=cat_drink.id,
            status="ACTIVE",
            unit="hộp",
            selling_price=Decimal("60000.00"),
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add_all([p_coffee, p_biscuit, p_tea])
        session.flush()

        v_coffee_case = ProductVariant(
            public_id="var_30aa000000000001",
            source_namespace=ns,
            product_id=p_coffee.id,
            variant_sku="SP-COFFEE-CASE6",
            variant_name="Lốc 6 gói",
            selling_unit="lốc",
            unit_conversion_factor=Decimal("6"),
            selling_price=Decimal("460000.00"),
            status="ACTIVE",
        )
        session.add(v_coffee_case)
        session.flush()

        pl_q1 = ProductPriceList(
            public_id="prl_30aa000000000001",
            source_namespace=ns,
            price_list_code="PL-Q1-2026",
            price_list_name="Bảng giá ưu đãi Quận 1",
            scope_type="LOCATION",
            location_id=loc_q1.id,
            currency="VND",
            is_active=True,
            created_by_user_id=mgr_all.id,
        )
        session.add(pl_q1)
        session.flush()
        session.add(
            ProductPriceListItem(
                public_id="pli_30aa000000000001",
                source_namespace=ns,
                price_list_id=pl_q1.id,
                product_id=p_coffee.id,
                variant_id=v_coffee_case.id,
                unit_price=Decimal("450000.00"),
                effective_from=date(2026, 4, 1),
                effective_to=date(2026, 4, 30),
                created_by_user_id=mgr_all.id,
            )
        )

        session.add(
            StockCutoverRun(
                public_id="scut_30aa000000000001",
                source_namespace=ns,
                cutover_code="CUT-30-01",
                status="APPLIED",
                staged_by_user_id=mgr_all.id,
                applied_by_user_id=mgr_all.id,
            )
        )
        session.add_all(
            [
                StockBalance(
                    source_namespace=ns,
                    location_id=loc_q1.id,
                    product_id=p_coffee.id,
                    opening_quantity=30,
                    posted_movements_net=0,
                    on_hand_quantity=30,
                    reserved_quantity=0,
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=loc_q1.id,
                    product_id=p_biscuit.id,
                    opening_quantity=0,
                    posted_movements_net=20,
                    on_hand_quantity=20,
                    reserved_quantity=0,
                    verified_costed_quantity=20,
                    verified_cost_pool_amount=Decimal("600000.00"),
                    latest_verified_unit_cost=Decimal("30000.00"),
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=loc_q1.id,
                    product_id=p_tea.id,
                    opening_quantity=5,
                    posted_movements_net=0,
                    on_hand_quantity=5,
                    reserved_quantity=0,
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=loc_q7.id,
                    product_id=p_coffee.id,
                    opening_quantity=15,
                    posted_movements_net=0,
                    on_hand_quantity=15,
                    reserved_quantity=0,
                ),
            ]
        )
        session.add_all(
            [
                InventoryItem(
                    source_namespace=ns,
                    product_id=p_coffee.id,
                    on_hand_quantity=45,
                ),
                InventoryItem(
                    source_namespace=ns,
                    product_id=p_biscuit.id,
                    on_hand_quantity=20,
                ),
                InventoryItem(
                    source_namespace=ns,
                    product_id=p_tea.id,
                    on_hand_quantity=5,
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p_coffee.id,
                    location="Cửa hàng Quận 1",
                    snapshot_date=date(2026, 4, 1),
                    quantity_on_hand=30,
                    reorder_level=5,
                    unit="gói",
                    currency="VND",
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p_coffee.id,
                    location="Cửa hàng Quận 7",
                    snapshot_date=date(2026, 4, 1),
                    quantity_on_hand=15,
                    reorder_level=5,
                    unit="gói",
                    currency="VND",
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p_biscuit.id,
                    location="Cửa hàng Quận 1",
                    snapshot_date=date(2026, 4, 1),
                    quantity_on_hand=20,
                    reorder_level=5,
                    unit="hộp",
                    currency="VND",
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p_tea.id,
                    location="Cửa hàng Quận 1",
                    snapshot_date=date(2026, 4, 1),
                    quantity_on_hand=5,
                    reorder_level=2,
                    unit="hộp",
                    currency="VND",
                ),
            ]
        )
        session.commit()

    with _override_settings(settings), TestClient(app) as client:
        h_mgr_all = _login_headers(client, "s30_mgr_all", "Sales30Mgr!12345")
        h_mgr_q1 = _login_headers(client, "s30_mgr_q1", "Sales30Q1!12345")
        h_analyst = _login_headers(client, "s30_analyst", "Sales30Ana!12345")
        h_viewer = _login_headers(client, "s30_viewer", "Sales30Vw!12345")

        # 1. Seed initial historical CSV import (2026-04-09 & 2026-04-10) -> StockBalance MUST stay unchanged!
        hist_csv = "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency",
                "OD-HIST-01,2026-04-09,SP-COFFEE,Cà phê Rang Xay 250g,Đồ uống,5,80000,CH_Q1,VND",
                "OD-HIST-02,2026-04-10,SP-COFFEE,Cà phê Rang Xay 250g,Đồ uống,4,80000,CH_Q1,VND",
                "OD-HIST-03,2026-04-10,SP-COFFEE,Cà phê Rang Xay 250g,Đồ uống,2,80000,CH_Q7,VND",
            ]
        ) + "\n"
        prev_res = client.post(
            "/api/v1/sales/imports/preview",
            headers=h_mgr_all,
            json={"filename": "lich_su_thang4.csv", "csv_text": hist_csv},
        )
        assert prev_res.status_code == 200, prev_res.text
        hist_imp_id = prev_res.json()["import_id"]
        commit_res = client.post(
            f"/api/v1/sales/imports/{hist_imp_id}/commit",
            headers=h_mgr_all,
            json={},
        )
        assert commit_res.status_code == 202, commit_res.text

        worker = SalesImportWorker(lambda: settings)
        assert worker.run_once(settings) is True

        with session_scope(settings) as session:
            q1_coffee_bal = session.scalar(
                select(StockBalance)
                .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
                .join(Product, Product.id == StockBalance.product_id)
                .where(
                    StockBalance.source_namespace == ns,
                    OrgLocation.public_id == _LOC_Q1,
                    Product.external_product_id == "SP-COFFEE",
                )
            )
            assert q1_coffee_bal is not None
            assert q1_coffee_bal.on_hand_quantity == 30

        dash_before = client.get("/api/v1/dashboard/summary", headers=h_mgr_all)
        assert dash_before.status_code == 200, dash_before.text
        assert dash_before.json()["total_revenue"] == 880_000
        assert dash_before.json()["total_orders"] == 3
        assert dash_before.json()["total_units_sold"] == 11

        # 2. Operational Workspace
        ws_res = client.get("/api/v1/sales/operational-workspace", headers=h_mgr_all)
        assert ws_res.status_code == 200, ws_res.text
        ws = ws_res.json()
        assert ws["ledger_active"] is True
        assert ws["payment_execution_mode"] == "MANUAL_RECORD_ONLY_NO_LIVE_BANK"
        assert ws["historical_import_stock_deduction"] is False
        assert ws["rounding_policy"] == "VND_INTEGER_HALF_UP"
        store_ids = [s["location_id"] for s in ws["stores"]]
        assert _LOC_Q1 in store_ids and _LOC_Q7 in store_ids
        assert _LOC_UNK not in store_ids

        # 3. Quote calculation: PriceList snapshot + Variant conversion + Line Discount + Proportional Order Discount + VAT 8% + Cash Change
        quote_payload = {
            "location_id": _LOC_Q1,
            "sale_date": "2026-04-10",
            "customer_mode": "ANONYMOUS",
            "external_campaign_code": "UU-DAI-Q1",
            "order_discount_type": "FIXED_AMOUNT",
            "order_discount_value": "7000",
            "tax_mode": "VAT_EXCLUSIVE",
            "tax_rate_pct": "8",
            "payment_method": "CASH_MANUAL",
            "payment_status": "PAID_MANUAL",
            "cash_received_amount": "1200000",
            "lines": [
                {
                    "product_id": "prd_30aa000000000001",
                    "variant_id": "var_30aa000000000001",
                    "quantity_sold": 2,
                    "line_discount_type": "PERCENT",
                    "line_discount_value": "5",
                },
                {
                    "product_id": "prd_30aa000000000002",
                    "quantity_sold": 3,
                },
                {
                    "product_id": "prd_30aa000000000003",
                    "quantity_sold": 1,
                },
            ],
        }
        q_res = client.post(
            "/api/v1/sales/operational-orders/quote",
            headers=h_mgr_q1,
            json=quote_payload,
        )
        assert q_res.status_code == 200, q_res.text
        q_body = q_res.json()
        assert q_body["sales_channel_snapshot"] == "CH_Q1"
        assert q_body["total_quantity_sold"] == 6
        assert q_body["total_issued_base_qty"] == 16  # 12 + 3 + 1
        assert q_body["subtotal_amount"] == "1110000"
        assert q_body["line_discount_total_amount"] == "45000"
        assert q_body["order_discount_amount"] == "7000"
        assert q_body["total_discount_amount"] == "52000"
        assert q_body["net_revenue_amount"] == "1058000"
        assert q_body["tax_amount"] == "84640"
        assert q_body["grand_total_amount"] == "1142640"
        assert q_body["change_due_amount"] == "57360"
        assert q_body["all_stock_sufficient"] is True
        assert q_body["lines"][0]["price_source_snapshot"] == "LOCATION_PRICE_LIST"
        assert q_body["lines"][0]["applied_price_list_name_snapshot"] == "Bảng giá ưu đãi Quận 1"
        assert q_body["lines"][0]["unit_price_snapshot"] == "450000"
        assert sum(int(l["allocated_order_discount_amount"]) for l in q_body["lines"]) == 7_000
        assert sum(int(l["line_net_revenue_amount"]) for l in q_body["lines"]) == 1_058_000
        assert sum(int(l["line_tax_amount"]) for l in q_body["lines"]) == 84_640

        underpaid_res = client.post(
            "/api/v1/sales/operational-orders/quote",
            headers=h_mgr_q1,
            json={**quote_payload, "cash_received_amount": "1000000"},
        )
        assert underpaid_res.status_code == 422
        assert underpaid_res.json()["error_code"] == "INVALID_OPERATIONAL_SALE"

        # 4. Create DRAFT + idempotent replay + mismatch check + PATCH update (zero stock deducted!)
        create_payload = {**quote_payload, "idempotency_key": "draft-q1-001", "note": "Khách mua tại quầy số 1"}
        c1 = client.post("/api/v1/sales/operational-orders", headers=h_mgr_q1, json=create_payload)
        assert c1.status_code == 201, c1.text
        sale_detail = c1.json()
        sale_id = sale_detail["sale_id"]
        assert sale_detail["status"] == "DRAFT"
        assert sale_detail["customer_display_label"] == "Khách lẻ tại quầy"
        assert sale_detail["is_immutable"] is False
        assert sale_detail["idempotent_replay"] is False

        c1_replay = client.post("/api/v1/sales/operational-orders", headers=h_mgr_q1, json=create_payload)
        assert c1_replay.status_code == 201, c1_replay.text
        assert c1_replay.json()["sale_id"] == sale_id
        assert c1_replay.json()["idempotent_replay"] is True

        c1_mismatch = client.post(
            "/api/v1/sales/operational-orders",
            headers=h_mgr_q1,
            json={**create_payload, "note": "Nội dung khác"},
        )
        assert c1_mismatch.status_code == 409
        assert c1_mismatch.json()["error_code"] == "IDEMPOTENCY_PAYLOAD_MISMATCH"

        patch_payload = {**quote_payload, "note": "Khách lấy thêm túi giấy"}
        p_res = client.patch(
            f"/api/v1/sales/operational-orders/{sale_id}",
            headers=h_mgr_q1,
            json=patch_payload,
        )
        assert p_res.status_code == 200, p_res.text
        assert p_res.json()["note"] == "Khách lấy thêm túi giấy"

        with session_scope(settings) as session:
            ledger_cnt = len(
                session.scalars(
                    select(StockLedgerEntry).where(
                        StockLedgerEntry.source_namespace == ns,
                        StockLedgerEntry.movement_type == "SALE_ISSUE",
                    )
                ).all()
            )
            assert ledger_cnt == 0

        rcpt_draft = client.get(
            f"/api/v1/sales/operational-orders/{sale_id}/receipt",
            headers=h_mgr_q1,
        )
        assert rcpt_draft.status_code == 200
        assert rcpt_draft.json()["is_official_confirmed_receipt"] is False

        c_cancel_draft = client.post(
            "/api/v1/sales/operational-orders",
            headers=h_mgr_q1,
            json={
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "customer_mode": "EXTERNAL_REF",
                "external_customer_ref": "KH-VIP-02",
                "payment_method": "BANK_TRANSFER_MANUAL",
                "payment_status": "UNPAID_MANUAL",
                "lines": [{"product_id": "prd_30aa000000000002", "quantity_sold": 2}],
            },
        )
        assert c_cancel_draft.status_code == 201, c_cancel_draft.text
        cancel_sale_id = c_cancel_draft.json()["sale_id"]
        canc_res = client.post(
            f"/api/v1/sales/operational-orders/{cancel_sale_id}/cancel",
            headers=h_mgr_q1,
            json={"reason": "Khách để quên ví, hẹn quay lại sau"},
        )
        assert canc_res.status_code == 200, canc_res.text
        assert canc_res.json()["status"] == "CANCELLED"
        conf_after_cancel = client.post(
            f"/api/v1/sales/operational-orders/{cancel_sale_id}/confirm",
            headers=h_mgr_q1,
            json={"idempotency_key": "try-confirm-cancelled"},
        )
        assert conf_after_cancel.status_code == 409
        assert conf_after_cancel.json()["error_code"] == "OPERATIONAL_SALE_CANCELLED"

        # 5. Confirm sale_id -> Atomic stock issue, verified vs unverified cost basis, SalesOrder creation
        conf_res = client.post(
            f"/api/v1/sales/operational-orders/{sale_id}/confirm",
            headers=h_mgr_q1,
            json={"idempotency_key": "confirm-q1-001", "backdate_reason": "Nhập bù đơn cũ", "manual_payment_ref": "THU-QUAY-01"},
        )
        assert conf_res.status_code == 200, conf_res.text
        confirmed = conf_res.json()
        assert confirmed["status"] == "CONFIRMED"
        assert confirmed["is_immutable"] is True
        assert confirmed["publish_status"] == "PENDING"
        assert confirmed["linked_sales_order_id"] is not None
        assert confirmed["payment_execution_mode"] == "MANUAL_RECORD_ONLY_NO_LIVE_BANK"

        lines_by_sku = {l["external_product_id_snapshot"]: l for l in confirmed["lines"]}
        assert lines_by_sku["SP-COFFEE"]["issued_base_qty"] == 12
        assert lines_by_sku["SP-COFFEE"]["cost_basis_status_at_issue"] == "UNVERIFIED_OPENING_ONLY"
        assert lines_by_sku["SP-COFFEE"]["verified_unit_cost_at_issue"] is None
        assert lines_by_sku["SP-BISCUIT"]["issued_base_qty"] == 3
        assert lines_by_sku["SP-BISCUIT"]["cost_basis_status_at_issue"] == "VERIFIED_WEIGHTED_AVG"
        assert lines_by_sku["SP-BISCUIT"]["verified_unit_cost_at_issue"] == "30000"
        assert lines_by_sku["SP-TEA"]["issued_base_qty"] == 1
        assert lines_by_sku["SP-TEA"]["cost_basis_status_at_issue"] == "UNVERIFIED_OPENING_ONLY"

        # Retry confirm with SAME idempotency_key -> idempotent_replay=True, NO double stock issue!
        conf_replay = client.post(
            f"/api/v1/sales/operational-orders/{sale_id}/confirm",
            headers=h_mgr_q1,
            json={"idempotency_key": "confirm-q1-001"},
        )
        assert conf_replay.status_code == 200, conf_replay.text
        assert conf_replay.json()["idempotent_replay"] is True

        # Immutability guards: confirm with different key, PATCH, or CANCEL -> 409 OPERATIONAL_SALE_IMMUTABLE
        conf_dup = client.post(
            f"/api/v1/sales/operational-orders/{sale_id}/confirm",
            headers=h_mgr_q1,
            json={"idempotency_key": "confirm-q1-different"},
        )
        assert conf_dup.status_code == 409
        assert conf_dup.json()["error_code"] == "OPERATIONAL_SALE_IMMUTABLE"

        patch_imm = client.patch(
            f"/api/v1/sales/operational-orders/{sale_id}",
            headers=h_mgr_q1,
            json=patch_payload,
        )
        assert patch_imm.status_code == 409
        assert patch_imm.json()["error_code"] == "OPERATIONAL_SALE_IMMUTABLE"

        canc_imm = client.post(
            f"/api/v1/sales/operational-orders/{sale_id}/cancel",
            headers=h_mgr_q1,
            json={"reason": "Thử hủy đơn đã chốt"},
        )
        assert canc_imm.status_code == 409
        assert canc_imm.json()["error_code"] == "OPERATIONAL_SALE_IMMUTABLE"

        with session_scope(settings) as session:
            bals = {
                (loc.public_id, prd.external_product_id): bal
                for bal, loc, prd in session.execute(
                    select(StockBalance, OrgLocation, Product)
                    .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
                    .join(Product, Product.id == StockBalance.product_id)
                    .where(StockBalance.source_namespace == ns)
                ).all()
            }
            assert bals[(_LOC_Q1, "SP-COFFEE")].on_hand_quantity == 18
            assert bals[(_LOC_Q1, "SP-BISCUIT")].on_hand_quantity == 17
            assert bals[(_LOC_Q1, "SP-BISCUIT")].verified_costed_quantity == 17
            assert bals[(_LOC_Q1, "SP-BISCUIT")].verified_cost_pool_amount == Decimal("510000.00")
            assert bals[(_LOC_Q1, "SP-TEA")].on_hand_quantity == 4

            inv_items = {
                prd.external_product_id: inv.on_hand_quantity
                for inv, prd in session.execute(
                    select(InventoryItem, Product)
                    .join(Product, Product.id == InventoryItem.product_id)
                    .where(InventoryItem.source_namespace == ns)
                ).all()
            }
            assert inv_items == {"SP-COFFEE": 33, "SP-BISCUIT": 17, "SP-TEA": 4}

            sale_ledger = session.scalars(
                select(StockLedgerEntry).where(
                    StockLedgerEntry.source_namespace == ns,
                    StockLedgerEntry.movement_type == "SALE_ISSUE",
                    StockLedgerEntry.reference_doc_type == "OPERATIONAL_SALE",
                    StockLedgerEntry.reference_doc_id == sale_id,
                )
            ).all()
            assert len(sale_ledger) == 3

            unmapped_row = session.scalar(
                select(OrgChannelLocationMapping).where(
                    OrgChannelLocationMapping.source_namespace == ns,
                    OrgChannelLocationMapping.legacy_channel == "Sàn TMĐT Chưa Gán",
                )
            )
            assert unmapped_row is not None and unmapped_row.mapping_status == "UNMAPPED"

        # 6. Official Receipt Contract
        rcpt_res = client.get(
            f"/api/v1/sales/operational-orders/{sale_id}/receipt",
            headers=h_analyst,
        )
        assert rcpt_res.status_code == 200, rcpt_res.text
        rcpt = rcpt_res.json()
        assert rcpt["is_official_confirmed_receipt"] is True
        assert rcpt["document_title_vi"] == "HÓA ĐƠN BÁN LẺ & PHIẾU XUẤT KHO"
        assert rcpt["business_name"] == "Chuỗi Siêu Thị Minh Châu"
        assert rcpt["grand_total_amount"] == "1142640"
        assert rcpt["payment_execution_mode"] == "MANUAL_RECORD_ONLY_NO_LIVE_BANK"

        # 7. Concurrent Confirm Race on Remaining Stock (SP-TEA has 4 left; two drafts each ask for 3!)
        d_race_a = client.post(
            "/api/v1/sales/operational-orders",
            headers=h_mgr_q1,
            json={
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "payment_method": "EWALLET_MANUAL",
                "payment_status": "PAID_MANUAL",
                "lines": [{"product_id": "prd_30aa000000000003", "quantity_sold": 3}],
            },
        ).json()["sale_id"]
        d_race_b = client.post(
            "/api/v1/sales/operational-orders",
            headers=h_mgr_q1,
            json={
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "payment_method": "CARD_POS_MANUAL",
                "payment_status": "PAID_MANUAL",
                "lines": [{"product_id": "prd_30aa000000000003", "quantity_sold": 3}],
            },
        ).json()["sale_id"]

        def _confirm_in_thread(target_sale_id: str) -> tuple[int, str]:
            with TestClient(app) as th_client:
                res = th_client.post(
                    f"/api/v1/sales/operational-orders/{target_sale_id}/confirm",
                    headers=h_mgr_q1,
                    json={"idempotency_key": f"race-{target_sale_id}", "backdate_reason": "Nhập bù đơn cũ"},
                )
                err = res.json().get("error_code", "")
                return res.status_code, err

        with ThreadPoolExecutor(max_workers=2) as pool_exec:
            f_a = pool_exec.submit(_confirm_in_thread, d_race_a)
            f_b = pool_exec.submit(_confirm_in_thread, d_race_b)
            race_results = [f_a.result(), f_b.result()]

        statuses = sorted(code for code, _ in race_results)
        assert statuses == [200, 409], race_results
        err_codes = [err for code, err in race_results if code == 409]
        assert err_codes == ["INSUFFICIENT_STOCK"]

        with session_scope(settings) as session:
            tea_bal = session.scalar(
                select(StockBalance)
                .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
                .join(Product, Product.id == StockBalance.product_id)
                .where(
                    StockBalance.source_namespace == ns,
                    OrgLocation.public_id == _LOC_Q1,
                    Product.external_product_id == "SP-TEA",
                )
            )
            tea_inv = session.scalar(
                select(InventoryItem)
                .join(Product, Product.id == InventoryItem.product_id)
                .where(
                    InventoryItem.source_namespace == ns,
                    Product.external_product_id == "SP-TEA",
                )
            )
            assert tea_bal is not None and tea_bal.on_hand_quantity == 1
            assert tea_inv is not None and tea_inv.on_hand_quantity == 1

        # 8. Historical Import List & Order Origin Separation
        imports_list = client.get("/api/v1/sales/imports", headers=h_mgr_all)
        assert imports_list.status_code == 200
        assert imports_list.json()["total"] == 1
        assert imports_list.json()["items"][0]["import_id"] == hist_imp_id

        orders_pos = client.get(
            "/api/v1/sales/orders?origin=OPERATIONAL_POS", headers=h_mgr_all
        )
        assert orders_pos.status_code == 200
        assert orders_pos.json()["total"] == 2
        assert all(it["order_origin"] == "OPERATIONAL_POS" for it in orders_pos.json()["items"])
        assert any(it["operational_sale_id"] == sale_id for it in orders_pos.json()["items"])

        orders_hist = client.get(
            "/api/v1/sales/orders?origin=HISTORICAL_IMPORT", headers=h_mgr_all
        )
        assert orders_hist.status_code == 200
        assert orders_hist.json()["total"] == 3
        assert all(it["order_origin"] == "HISTORICAL_IMPORT" for it in orders_hist.json()["items"])

        # 9. Run SalesImportWorker to publish Gold snapshot -> Verify Overview & Scoped Growth!
        while worker.run_once(settings):
            pass

        refreshed_sale = client.get(
            f"/api/v1/sales/operational-orders/{sale_id}",
            headers=h_mgr_q1,
        ).json()
        assert refreshed_sale["publish_status"] == "PUBLISHED"
        assert refreshed_sale["published_snapshot_id"] is not None

        pub_noop = client.post(
            f"/api/v1/sales/operational-orders/{sale_id}/publish",
            headers=h_mgr_q1,
            json={},
        )
        assert pub_noop.status_code == 200
        assert pub_noop.json()["idempotent_replay"] is True

        dash_after = client.get("/api/v1/dashboard/summary", headers=h_mgr_all)
        assert dash_after.status_code == 200, dash_after.text
        assert dash_after.json()["total_revenue"] == 2_118_000
        assert dash_after.json()["total_orders"] == 5
        assert dash_after.json()["total_units_sold"] == 30

        # Store-scoped analytics + METRIC-41 previous_period growth WITHOUT scope drift:
        # Current Q1 (2026-04-10) = 1,558,000; Previous Q1 (2026-04-09) = 400,000 -> +289.5%
        ov_q1 = client.get(
            f"/api/v1/analytics/overview?start_date=2026-04-10&end_date=2026-04-10&location_id={_LOC_Q1}",
            headers=h_mgr_q1,
        )
        assert ov_q1.status_code == 200, ov_q1.text
        assert ov_q1.json()["total_revenue"] == 1_558_000
        assert ov_q1.json()["total_orders"] == 3
        assert ov_q1.json()["total_units_sold"] == 23

        mq_q1 = client.post(
            "/api/v1/metrics/query",
            headers=h_mgr_q1,
            json={
                "metric_ids": ["gross_revenue", "distinct_orders", "units_sold"],
                "grain": "day",
                "compare_mode": "previous_period",
                "filters": {
                    "start_date": "2026-04-10",
                    "end_date": "2026-04-10",
                    "location_id": _LOC_Q1,
                },
            },
        )
        assert mq_q1.status_code == 200, mq_q1.text
        mq_gross = mq_q1.json()["metrics"]["gross_revenue"]
        assert mq_gross["value"] == 1_558_000
        assert mq_gross["comparison"]["previous_value"] == 400_000
        assert abs(mq_gross["comparison"]["pct_change"] - 289.5) < 0.01

        branch_perf = client.get(
            "/api/v1/org/branch-performance?start_date=2026-04-09&end_date=2026-04-10",
            headers=h_mgr_all,
        )
        assert branch_perf.status_code == 200, branch_perf.text
        by_code = {b["location_code"]: b for b in branch_perf.json()["branches"]}
        assert by_code["CN-Q1"]["revenue"] == 1_958_000
        assert by_code["CN-Q7"]["revenue"] == 160_000

        # 10. RBAC & ORG-45 Branch Isolation
        assert (
            client.get("/api/v1/sales/operational-workspace", headers=h_viewer).status_code == 403
        )
        assert (
            client.get("/api/v1/sales/operational-workspace", headers=h_analyst).status_code == 200
        )
        assert (
            client.post(
                "/api/v1/sales/operational-orders",
                headers=h_analyst,
                json={
                    "location_id": _LOC_Q1,
                    "sale_date": "2026-04-10",
                    "lines": [{"product_id": "prd_30aa000000000001", "quantity_sold": 1}],
                },
            ).status_code
            == 403
        )

        q7_sale = client.post(
            "/api/v1/sales/operational-orders",
            headers=h_mgr_all,
            json={
                "location_id": _LOC_Q7,
                "sale_date": "2026-04-10",
                "lines": [{"product_id": "prd_30aa000000000001", "quantity_sold": 2}],
            },
        )
        assert q7_sale.status_code == 201, q7_sale.text
        q7_sale_id = q7_sale.json()["sale_id"]

        assert (
            client.post(
                "/api/v1/sales/operational-orders",
                headers=h_mgr_q1,
                json={
                    "location_id": _LOC_Q7,
                    "sale_date": "2026-04-10",
                    "lines": [{"product_id": "prd_30aa000000000001", "quantity_sold": 1}],
                },
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/sales/operational-orders/{q7_sale_id}",
                headers=h_mgr_q1,
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/sales/operational-orders/{q7_sale_id}/receipt",
                headers=h_mgr_q1,
            ).status_code
            == 403
        )
        q1_list = client.get("/api/v1/sales/operational-orders", headers=h_mgr_q1).json()
        assert all(it["location_id"] == _LOC_Q1 for it in q1_list["items"])
