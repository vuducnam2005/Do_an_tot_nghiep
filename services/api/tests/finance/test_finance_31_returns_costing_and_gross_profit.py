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
from app.core.errors import FinanceConflictError
from app.db.session import session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.finance.schemas import (
    CreateCustomerReturnRequest,
    CustomerReturnLineInput,
    UpdateCustomerRefundRequest,
)
from app.modules.finance.service import create_customer_return
from app.modules.inventory.models import StockBalance, StockLedgerEntry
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
    ProductVariant,
)
from app.modules.products.profitability import COST_FIELDS
from app.modules.sales.worker import SalesImportWorker
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration

_LOC_UNK = "loc_31aa000000000000"
_LOC_Q1 = "loc_31aa000000000001"
_LOC_Q7 = "loc_31aa000000000002"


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


def test_finance_31_schemas_reject_float_bool_duplicate_line_condition_and_blank_reason() -> None:
    with pytest.raises(ValidationError):
        CreateCustomerReturnRequest.model_validate(
            {
                "sale_id": "opso_0123456789abcdef0123",
                "return_reason": "Khách trả lại",
                "refund_amount": 50000.0,
                "lines": [
                    {
                        "sale_line_id": "opsl_0123456789abcdef0123",
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    }
                ],
            }
        )

    with pytest.raises(ValidationError):
        CreateCustomerReturnRequest.model_validate(
            {
                "sale_id": "opso_0123456789abcdef0123",
                "return_reason": "Khách trả lại",
                "lines": [
                    {
                        "sale_line_id": "opsl_0123456789abcdef0123",
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": True,
                    }
                ],
            }
        )

    with pytest.raises(ValidationError):
        CreateCustomerReturnRequest.model_validate(
            {
                "sale_id": "opso_0123456789abcdef0123",
                "return_reason": "   ",
                "lines": [
                    {
                        "sale_line_id": "opsl_0123456789abcdef0123",
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    }
                ],
            }
        )

    # Duplicate (sale_line_id, item_condition) in same payload rejected; distinct condition allowed!
    with pytest.raises(ValidationError):
        CreateCustomerReturnRequest.model_validate(
            {
                "sale_id": "opso_0123456789abcdef0123",
                "return_reason": "Trùng dòng cùng tình trạng",
                "lines": [
                    {
                        "sale_line_id": "opsl_0123456789abcdef0123",
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    },
                    {
                        "sale_line_id": "opsl_0123456789abcdef0123",
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    },
                ],
            }
        )

    valid = CreateCustomerReturnRequest.model_validate(
        {
            "sale_id": "opso_0123456789abcdef0123",
            "return_reason_category": "PACKAGING_DAMAGE",
            "return_reason": "1 nguyên vẹn đổi ý, 1 móp hộp",
            "lines": [
                {
                    "sale_line_id": "opsl_0123456789abcdef0123",
                    "item_condition": "RESTOCKABLE",
                    "return_quantity_sold": 1,
                },
                {
                    "sale_line_id": "opsl_0123456789abcdef0123",
                    "item_condition": "DAMAGED",
                    "return_quantity_sold": 1,
                },
            ],
        }
    )
    assert len(valid.lines) == 2

    with pytest.raises(ValidationError):
        UpdateCustomerRefundRequest.model_validate(
            {"refund_status": "REFUNDED_MANUAL", "refund_amount": 12000.5}
        )


def test_alembic_0029_upgrade_downgrade_roundtrip(
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    expected_tables = {
        "sale_line_cost_snapshots",
        "sales_customer_returns",
        "sales_customer_return_lines",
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
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_up)

            command.downgrade(cfg, "20261126_0028")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.isdisjoint(tables_down)

            command.upgrade(cfg, "head")
            conn.commit()
            tables_head = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_head)
    finally:
        engine.dispose()


def test_returns_original_cost_reversal_past_profit_immutability_missing_cost_never_zero_concurrency_and_integrations(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    ns = "ns_finance31_e2e"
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
            username="f31_mgr_all",
            display_name="Quản lý Toàn Chuỗi",
            password_hash=hash_password("Fin31Mgr!12345"),
            role="manager",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        mgr_q1 = AuthUser(
            username="f31_mgr_q1",
            display_name="Cửa hàng trưởng Quận 1",
            password_hash=hash_password("Fin31Q1!12345"),
            role="manager",
            is_admin=False,
            is_active=True,
            location_access_mode="SCOPED",
            must_change_password=False,
        )
        analyst_u = AuthUser(
            username="f31_analyst",
            display_name="Chuyên viên Phân tích",
            password_hash=hash_password("Fin31Ana!12345"),
            role="analyst",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        viewer_u = AuthUser(
            username="f31_viewer",
            display_name="Người xem Báo cáo",
            password_hash=hash_password("Fin31View!12345"),
            role="viewer",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        session.add_all([mgr_all, mgr_q1, analyst_u, viewer_u])
        session.flush()
        mgr_all_id = int(mgr_all.id)

        loc_unk = OrgLocation(
            public_id=_LOC_UNK,
            source_namespace=ns,
            location_code="UNKNOWN",
            location_name="Chưa xác định chi nhánh",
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
            legacy_inventory_location="Cửa hàng Quận 1",
        )
        loc_q7 = OrgLocation(
            public_id=_LOC_Q7,
            source_namespace=ns,
            location_code="CN-Q7",
            location_name="Cửa hàng Quận 7",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Cửa hàng Quận 7",
        )
        session.add_all([loc_unk, loc_q1, loc_q7])
        session.flush()
        loc_q1_pk = int(loc_q1.id)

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
                    public_id="map_31aa000000000001",
                    source_namespace=ns,
                    legacy_channel="Cửa hàng Q1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_ADMIN_MAPPING",
                ),
                OrgChannelLocationMapping(
                    public_id="map_31aa000000000002",
                    source_namespace=ns,
                    legacy_channel="Cửa hàng Q7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_ADMIN_MAPPING",
                ),
            ]
        )

        cat_coffee = ProductCategory(
            public_id="cat_31aa000000000001",
            source_namespace=ns,
            name="Cà phê",
            normalized_name="cà phê",
        )
        cat_bakery = ProductCategory(
            public_id="cat_31aa000000000002",
            source_namespace=ns,
            name="Bánh ngọt",
            normalized_name="bánh ngọt",
        )
        session.add_all([cat_coffee, cat_bakery])
        session.flush()

        # Sentinel catalog cost_price (99,000 & 88,000) proves finance service NEVER substitutes catalog cost as COGS!
        p_ver = Product(
            public_id="prd_31aa000000000001",
            source_namespace=ns,
            external_product_id="SP-VER",
            product_name="Cà phê hạt Arabica 250g",
            category_id=cat_coffee.id,
            status="ACTIVE",
            unit="Gói",
            cost_price=Decimal("99000.00"),
            selling_price=Decimal("50000.00"),
            currency="VND",
            reorder_point=5,
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=mgr_all.id,
            updated_by_user_id=mgr_all.id,
        )
        p_open = Product(
            public_id="prd_31aa000000000002",
            source_namespace=ns,
            external_product_id="SP-OPEN",
            product_name="Bánh quy bơ hộp thiếc",
            category_id=cat_bakery.id,
            status="ACTIVE",
            unit="Hộp",
            cost_price=Decimal("88000.00"),
            selling_price=Decimal("60000.00"),
            currency="VND",
            reorder_point=5,
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=mgr_all.id,
            updated_by_user_id=mgr_all.id,
        )
        session.add_all([p_ver, p_open])
        session.flush()
        p_ver_pk = int(p_ver.id)

        session.add(
            ProductVariant(
                public_id="var_31aa000000000001",
                product_id=p_ver.id,
                source_namespace=ns,
                variant_sku="SP-VER-LOC3",
                variant_name="Lốc 3 gói",
                selling_unit="Lốc 3",
                unit_conversion_factor=Decimal("3"),
                selling_price=Decimal("140000.00"),
                status="ACTIVE",
            )
        )

        # SP-VER starts with 0 opening stock so 100% of its stock comes from verified PO receipts!
        # SP-OPEN starts with 20 opening stock (Q1) + 5 (Q7) with NO PO receipts -> UNVERIFIED_OPENING_ONLY!
        session.add_all(
            [
                InventoryItem(
                    source_namespace=ns,
                    product_id=p_ver.id,
                    on_hand_quantity=0,
                ),
                InventoryItem(
                    source_namespace=ns,
                    product_id=p_open.id,
                    on_hand_quantity=25,
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p_open.id,
                    location="Cửa hàng Quận 1",
                    snapshot_date=date(2026, 4, 1),
                    quantity_on_hand=20,
                    reorder_level=5,
                    unit="Hộp",
                    currency="VND",
                ),
                InventoryLocationStock(
                    source_namespace=ns,
                    product_id=p_open.id,
                    location="Cửa hàng Quận 7",
                    snapshot_date=date(2026, 4, 1),
                    quantity_on_hand=5,
                    reorder_level=3,
                    unit="Hộp",
                    currency="VND",
                ),
            ]
        )
        session.commit()

    with _override_settings(settings), TestClient(app) as client:
        h_mgr_all = _login_headers(client, "f31_mgr_all", "Fin31Mgr!12345")
        h_mgr_q1 = _login_headers(client, "f31_mgr_q1", "Fin31Q1!12345")
        h_analyst = _login_headers(client, "f31_analyst", "Fin31Ana!12345")
        h_viewer = _login_headers(client, "f31_viewer", "Fin31View!12345")

        # 1. Stage & apply Opening Stock Cutover
        stg = client.post(
            "/api/v1/inventory/cutover/stage",
            headers=h_mgr_all,
            json={"notes": "Mở sổ đầu kỳ FINANCE-31"},
        )
        assert stg.status_code == 201, stg.text
        cut_id = stg.json()["cutover"]["cutover_id"]
        app_cut = client.post(f"/api/v1/inventory/cutover/{cut_id}/apply", headers=h_mgr_all)
        assert app_cut.status_code == 200, app_cut.text

        # Before any sales, profitability reports NO_SALES_ACTIVITY & RETURN_SPIKE_ALERT is AWAITING_SOURCE_MODULE
        prof_empty = client.get("/api/v1/finance/profitability", headers=h_viewer).json()
        assert prof_empty["cost_coverage_status"] == "NO_SALES_ACTIVITY"
        assert prof_empty["total_gross_profit_vnd"] is None
        assert prof_empty["is_net_profit"] is False
        assert prof_empty["is_enterprise_approved_accounting_standard"] is False

        al_before = client.get("/api/v1/alerts/workspace", headers=h_mgr_all).json()
        ret_rule_before = next(r for r in al_before["rules"] if r["rule_code"] == "RETURN_SPIKE_ALERT")
        assert ret_rule_before["capability_status"] == "AWAITING_SOURCE_MODULE"

        # 2. Receive PO #1 at Q1: 30 Gói of SP-VER at 30,000 VND/Gói (total = 900,000 VND)
        sup_res = client.post(
            "/api/v1/purchasing/suppliers",
            headers=h_mgr_all,
            json={"supplier_code": "NCC-CP-01", "supplier_name": "Nông Trại Cầu Đất"},
        )
        assert sup_res.status_code == 201, sup_res.text
        sup_id = sup_res.json()["supplier_id"]

        term_res = client.post(
            "/api/v1/purchasing/terms",
            headers=h_mgr_all,
            json={
                "supplier_id": sup_id,
                "product_id": "SP-VER",
                "purchase_unit": "Gói",
                "unit_conversion_factor": 1,
                "contract_unit_price": "30000",
                "lead_time_days": 2,
                "moq_purchase_units": 1,
                "is_preferred": True,
            },
        )
        assert term_res.status_code == 201, term_res.text

        po1_res = client.post(
            "/api/v1/purchasing/orders",
            headers=h_mgr_q1,
            json={
                "supplier_id": sup_id,
                "destination_location_id": _LOC_Q1,
                "order_date": "2026-04-05",
                "expected_delivery_date": "2026-04-06",
                "lines": [{"product_id": "SP-VER", "ordered_purchase_qty": 30}],
            },
        )
        assert po1_res.status_code == 201, po1_res.text
        po1 = po1_res.json()
        assert client.post(f"/api/v1/purchasing/orders/{po1['purchase_order_id']}/submit", headers=h_mgr_q1, json={}).status_code == 200
        assert client.post(f"/api/v1/purchasing/orders/{po1['purchase_order_id']}/approve", headers=h_mgr_q1, json={}).status_code == 200
        grn1 = client.post(
            f"/api/v1/purchasing/orders/{po1['purchase_order_id']}/receipts",
            headers=h_mgr_q1,
            json={"lines": [{"product_id": "SP-VER", "accepted_base_qty": 30}]},
        )
        assert grn1.status_code == 201, grn1.text

        # 3. Reject returns on DRAFT & CANCELLED operational sales (409 SALE_NOT_RETURNABLE)
        draft_sale = client.post(
            "/api/v1/sales/operational-orders",
            headers=h_mgr_q1,
            json={
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "lines": [{"product_id": "SP-VER", "quantity_sold": 1}],
            },
        ).json()
        draft_ret = client.post(
            "/api/v1/finance/returns",
            headers=h_mgr_q1,
            json={
                "sale_id": draft_sale["sale_id"],
                "return_reason": "Thử trả đơn nháp",
                "lines": [
                    {
                        "sale_line_id": draft_sale["lines"][0]["line_id"],
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    }
                ],
            },
        )
        assert draft_ret.status_code == 409
        assert draft_ret.json()["error_code"] == "SALE_NOT_RETURNABLE"

        assert (
            client.post(
                f"/api/v1/sales/operational-orders/{draft_sale['sale_id']}/cancel",
                headers=h_mgr_q1,
                json={"reason": "Hủy đơn nháp thử nghiệm"},
            ).status_code
            == 200
        )
        canc_ret = client.post(
            "/api/v1/finance/returns",
            headers=h_mgr_q1,
            json={
                "sale_id": draft_sale["sale_id"],
                "return_reason": "Thử trả đơn đã hủy",
                "lines": [
                    {
                        "sale_line_id": draft_sale["lines"][0]["line_id"],
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    }
                ],
            },
        )
        assert canc_ret.status_code == 409
        assert canc_ret.json()["error_code"] == "SALE_NOT_RETURNABLE"

        # 4. Create & Confirm Sale #1 (2026-04-10, Q1):
        # 3 Lốc 3 (= 9 Gói) @ 140,000 = 420,000; order discount = 10,000 -> net = 410,000; VAT 10% = 41,000 -> grand = 451,000!
        # Cost-at-issue = 9 Gói * 30,000 = 270,000 -> Gross Profit = 410,000 - 270,000 = 140,000!
        sale1_draft = client.post(
            "/api/v1/sales/operational-orders",
            headers=h_mgr_q1,
            json={
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-10",
                "customer_mode": "EXTERNAL_REF",
                "external_customer_ref": "KH-F31-01",
                "order_discount_type": "FIXED_AMOUNT",
                "order_discount_value": "10000",
                "tax_mode": "VAT_EXCLUSIVE",
                "tax_rate_pct": "10",
                "payment_method": "BANK_TRANSFER_MANUAL",
                "payment_status": "PAID_MANUAL",
                "lines": [
                    {
                        "product_id": "SP-VER",
                        "variant_id": "var_31aa000000000001",
                        "quantity_sold": 3,
                    }
                ],
            },
        )
        assert sale1_draft.status_code == 201, sale1_draft.text
        sale1_id = sale1_draft.json()["sale_id"]
        sale1_line_id = sale1_draft.json()["lines"][0]["line_id"]

        sale1_conf = client.post(
            f"/api/v1/sales/operational-orders/{sale1_id}/confirm",
            headers=h_mgr_q1,
            json={"idempotency_key": "conf-s1", "backdate_reason": "Nhập bù đơn cũ"},
        )
        assert sale1_conf.status_code == 200, sale1_conf.text
        assert sale1_conf.json()["net_revenue_amount"] == "410000"
        assert sale1_conf.json()["tax_amount"] == "41000"
        assert sale1_conf.json()["grand_total_amount"] == "451000"

        prof_day1 = client.get(
            f"/api/v1/finance/profitability?start_date=2026-04-10&end_date=2026-04-10&location_id={_LOC_Q1}",
            headers=h_analyst,
        ).json()
        assert prof_day1["cost_coverage_status"] == "FULL_VERIFIED"
        assert prof_day1["cost_coverage_revenue_pct"] == 100.0
        assert prof_day1["net_revenue_after_returns_vnd"] == "410000"
        assert prof_day1["total_net_cogs_vnd"] == "270000"
        assert prof_day1["total_gross_profit_vnd"] == "140000"

        # 5. Day 2 (2026-04-11): Receive PO #2 of 42 Gói @ 45,000 VND/Gói!
        # Remaining 21 Gói (630k) + 42 Gói (1,890k) = 63 Gói (2,520k) -> Current weighted avg jumps to 40,000 VND/Gói!
        po2_res = client.post(
            "/api/v1/purchasing/orders",
            headers=h_mgr_q1,
            json={
                "supplier_id": sup_id,
                "destination_location_id": _LOC_Q1,
                "order_date": "2026-04-11",
                "expected_delivery_date": "2026-04-11",
                "lines": [{"product_id": "SP-VER", "ordered_purchase_qty": 42}],
            },
        )
        assert po2_res.status_code == 201, po2_res.text
        po2 = po2_res.json()
        assert client.post(f"/api/v1/purchasing/orders/{po2['purchase_order_id']}/submit", headers=h_mgr_q1, json={}).status_code == 200
        assert client.post(f"/api/v1/purchasing/orders/{po2['purchase_order_id']}/approve", headers=h_mgr_q1, json={}).status_code == 200
        assert (
            client.post(
                f"/api/v1/purchasing/orders/{po2['purchase_order_id']}/receipts",
                headers=h_mgr_q1,
                json={
                    "lines": [
                        {
                            "product_id": "SP-VER",
                            "accepted_base_qty": 42,
                            "actual_unit_price_purchase": "45000",
                        }
                    ]
                },
            ).status_code
            == 201
        )

        # CRITICAL INVARIANT: Current cost (40,000) MUST NOT rewrite Day 1 historical COGS (270,000) or profit (140,000)!
        prof_day1_after_po2 = client.get(
            f"/api/v1/finance/profitability?start_date=2026-04-10&end_date=2026-04-10&location_id={_LOC_Q1}",
            headers=h_analyst,
        ).json()
        assert prof_day1_after_po2["total_net_cogs_vnd"] == "270000"
        assert prof_day1_after_po2["total_gross_profit_vnd"] == "140000"

        cov_after_po2 = client.get(
            f"/api/v1/finance/cost-coverage?location_id={_LOC_Q1}&q=SP-VER",
            headers=h_analyst,
        ).json()
        assert cov_after_po2["items"][0]["weighted_avg_verified_unit_cost"] == "40000"
        assert cov_after_po2["items"][0]["verified_pool_value_vnd"] == "2520000"

        # 6. Day 3 (2026-04-12): Quote & Post Return #1 with 1 Lốc 3 RESTOCKABLE + 1 Lốc 3 DAMAGED!
        q_res = client.post(
            "/api/v1/finance/returns/quote",
            headers=h_analyst,
            json={
                "sale_id": sale1_id,
                "return_date": "2026-04-12",
                "lines": [
                    {
                        "sale_line_id": sale1_line_id,
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    },
                    {
                        "sale_line_id": sale1_line_id,
                        "item_condition": "DAMAGED",
                        "return_quantity_sold": 1,
                    },
                ],
            },
        )
        assert q_res.status_code == 200, q_res.text
        quote = q_res.json()
        assert quote["reversed_net_revenue_amount"] == "273333"
        assert quote["reversed_tax_amount"] == "27333"
        assert quote["max_refundable_amount"] == "300666"
        assert quote["verified_restocked_cogs_reversed_amount"] == "90000"  # 3 Gói * 30,000 original cost!
        assert quote["verified_damaged_cost_amount"] == "90000"  # 3 Gói * 30,000 original cost!

        # Over-refund blocked (300,667 > 300,666)
        over_ref = client.post(
            "/api/v1/finance/returns",
            headers=h_mgr_q1,
            json={
                "sale_id": sale1_id,
                "return_date": "2026-04-12",
                "return_reason": "Thử chi hoàn vượt trần",
                "refund_amount": "300667",
                "lines": [
                    {
                        "sale_line_id": sale1_line_id,
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    },
                    {
                        "sale_line_id": sale1_line_id,
                        "item_condition": "DAMAGED",
                        "return_quantity_sold": 1,
                    },
                ],
            },
        )
        assert over_ref.status_code == 409
        assert over_ref.json()["error_code"] == "OVER_REFUND_BLOCKED"

        # Post Return #1 with PENDING_MANUAL refund
        ret1_payload = {
            "sale_id": sale1_id,
            "return_date": "2026-04-12",
            "return_reason_category": "PACKAGING_DAMAGE",
            "return_reason": "1 lốc nguyên seal đổi ý, 1 lốc rách túi khi mở thùng",
            "refund_method": "BANK_TRANSFER_MANUAL",
            "refund_status": "PENDING_MANUAL",
            "refund_amount": "300666",
            "idempotency_key": "cret-f31-01",
            "lines": [
                {
                    "sale_line_id": sale1_line_id,
                    "item_condition": "RESTOCKABLE",
                    "return_quantity_sold": 1,
                },
                {
                    "sale_line_id": sale1_line_id,
                    "item_condition": "DAMAGED",
                    "return_quantity_sold": 1,
                },
            ],
        }
        ret1_res = client.post("/api/v1/finance/returns", headers=h_mgr_q1, json=ret1_payload)
        assert ret1_res.status_code == 201, ret1_res.text
        ret1 = ret1_res.json()
        ret1_id = ret1["return_id"]
        assert ret1["refund_execution_mode"] == "MANUAL_RECORD_ONLY_NO_LIVE_BANK"
        assert ret1["refund_status"] == "PENDING_MANUAL"
        assert ret1["total_restocked_base_qty"] == 3
        assert ret1["total_damaged_base_qty"] == 3
        assert ret1["verified_restocked_cogs_reversed_amount"] == "90000"
        assert ret1["verified_damaged_cost_amount"] == "90000"

        # Idempotent replay returns 200 OK without double restocking or double refunding!
        ret1_replay = client.post("/api/v1/finance/returns", headers=h_mgr_q1, json=ret1_payload)
        assert ret1_replay.status_code == 200, ret1_replay.text
        assert ret1_replay.json()["idempotent_replay"] is True
        assert ret1_replay.json()["return_id"] == ret1_id

        # Reusing idempotency_key with changed payload -> 409 IDEMPOTENCY_KEY_CONFLICT
        ret1_conflict = client.post(
            "/api/v1/finance/returns",
            headers=h_mgr_q1,
            json={
                **ret1_payload,
                "lines": [
                    {
                        "sale_line_id": sale1_line_id,
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    }
                ],
            },
        )
        assert ret1_conflict.status_code == 409
        assert ret1_conflict.json()["error_code"] == "IDEMPOTENCY_KEY_CONFLICT"

        # Verify StockBalance & Ledger:
        # Before Return #1: on_hand = 63, pool = 2,520,000.
        # RESTOCKABLE (+3 @ original 30,000 = +90,000, NOT +120,000 @ 40,000!) -> on_hand = 66, pool = 2,610,000!
        # DAMAGED (+3 in, -3 writeoff) -> net 0 on_hand, 0 pool added!
        bal_sp_ver = client.get(f"/api/v1/inventory/balances/{_LOC_Q1}/SP-VER", headers=h_mgr_q1).json()
        assert bal_sp_ver["balance"]["on_hand_quantity"] == 66
        assert bal_sp_ver["balance"]["verified_costed_quantity"] == 66
        cov_sp_ver = client.get(
            f"/api/v1/finance/cost-coverage?location_id={_LOC_Q1}&q=SP-VER",
            headers=h_analyst,
        ).json()["items"][0]
        assert cov_sp_ver["verified_pool_value_vnd"] == "2610000"
        mov_types = [m["movement_type"] for m in bal_sp_ver["movements"][:3]]
        assert set(mov_types) == {
            "CUSTOMER_RETURN_RESTOCK",
            "CUSTOMER_RETURN_DAMAGED_IN",
            "CUSTOMER_RETURN_DAMAGE_WRITEOFF",
        }

        # Settle manual refund on Return #1 -> REFUNDED_MANUAL, replay -> 200, second settlement -> 409 REFUND_ALREADY_SETTLED
        settle_res = client.patch(
            f"/api/v1/finance/returns/{ret1_id}/refund",
            headers=h_mgr_q1,
            json={
                "refund_status": "REFUNDED_MANUAL",
                "manual_refund_ref": "UNC-HOAN-001",
                "idempotency_key": "settle-ret1",
            },
        )
        assert settle_res.status_code == 200, settle_res.text
        assert settle_res.json()["refund_status"] == "REFUNDED_MANUAL"
        assert settle_res.json()["manual_refund_ref"] == "UNC-HOAN-001"

        settle_replay = client.patch(
            f"/api/v1/finance/returns/{ret1_id}/refund",
            headers=h_mgr_q1,
            json={
                "refund_status": "REFUNDED_MANUAL",
                "manual_refund_ref": "UNC-HOAN-001",
                "idempotency_key": "settle-ret1",
            },
        )
        assert settle_replay.status_code == 200
        assert settle_replay.json()["idempotent_replay"] is True

        settle_twice = client.patch(
            f"/api/v1/finance/returns/{ret1_id}/refund",
            headers=h_mgr_q1,
            json={
                "refund_status": "REFUNDED_MANUAL",
                "idempotency_key": "settle-ret1-duplicate",
            },
        )
        assert settle_twice.status_code == 409
        assert settle_twice.json()["error_code"] == "REFUND_ALREADY_SETTLED"

    # 7. Concurrent Over-Return Race on remaining 1 Lốc 3 of Sale #1:
    # Two threads race to return 1 Lốc 3 each -> strictly 1 succeeds, 1 fails RETURN_EXCEEDS_SOLD_QUANTITY!
    actor_mgr = AuthUserPublic(
        id=mgr_all_id,
        username="f31_mgr_all",
        display_name="Quản lý Toàn Chuỗi",
        role="manager",
        is_admin=False,
        is_active=True,
        location_access_mode="ALL_LOCATIONS",
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS["manager"]),
    )

    def _race_return(idx: int) -> str:
        with session_scope(settings) as t_sess:
            try:
                detail, _ = create_customer_return(
                    t_sess,
                    settings=settings,
                    current_user=actor_mgr,
                    payload=CreateCustomerReturnRequest(
                        sale_id=sale1_id,
                        return_date="2026-04-12",
                        return_reason=f"Đua đồng thời trả nốt lốc cuối #{idx}",
                        idempotency_key=f"race-cret-{idx}",
                        lines=[
                            CustomerReturnLineInput(
                                sale_line_id=sale1_line_id,
                                item_condition="RESTOCKABLE",
                                return_quantity_sold=1,
                            )
                        ],
                    ),
                )
                assert detail.reversed_net_revenue_amount == "136667"
                assert detail.reversed_tax_amount == "13667"
                assert detail.max_refundable_amount == "150334"
                assert detail.refund_amount == "150334"
                return "OK"
            except FinanceConflictError as exc:
                return exc.error_code

    with ThreadPoolExecutor(max_workers=2) as pool_exec:
        race_outcomes = sorted(list(pool_exec.map(_race_return, [1, 2])))
    assert race_outcomes == ["OK", "RETURN_EXCEEDS_SOLD_QUANTITY"]

    with _override_settings(settings), TestClient(app) as client:
        h_mgr_all = _login_headers(client, "f31_mgr_all", "Fin31Mgr!12345")
        h_mgr_q1 = _login_headers(client, "f31_mgr_q1", "Fin31Q1!12345")
        h_analyst = _login_headers(client, "f31_analyst", "Fin31Ana!12345")
        h_viewer = _login_headers(client, "f31_viewer", "Fin31View!12345")

        # Verify exact 1 VND cumulative reconciliation after 100% of Sale #1 (3 Lốc 3) returned (6 Gói restocked + 3 Gói damaged):
        # Gross sales = 410,000; Returns = 273,333 + 136,667 = 410,000 -> Net revenue = 0!
        # Issued COGS = 270,000; Restocked COGS reversed = 90,000 + 90,000 = 180,000 -> Net COGS = 90,000 (the 3 damaged Gói)!
        # Gross profit = 0 - 90,000 = -90,000!
        prof_full_ret = client.get(
            f"/api/v1/finance/profitability?location_id={_LOC_Q1}",
            headers=h_analyst,
        ).json()
        assert prof_full_ret["cost_coverage_status"] == "FULL_VERIFIED"
        assert prof_full_ret["gross_sales_revenue_vnd"] == "410000"
        assert prof_full_ret["customer_returns_revenue_vnd"] == "410000"
        assert prof_full_ret["net_revenue_after_returns_vnd"] == "0"
        assert prof_full_ret["verified_gross_cogs_issued_vnd"] == "270000"
        assert prof_full_ret["verified_restock_cogs_reversed_vnd"] == "180000"
        assert prof_full_ret["verified_damaged_return_cost_vnd"] == "90000"
        assert prof_full_ret["total_net_cogs_vnd"] == "90000"
        assert prof_full_ret["total_gross_profit_vnd"] == "-90000"

        # Any further return on Sale #1 blocked 409 RETURN_EXCEEDS_SOLD_QUANTITY
        extra_ret = client.post(
            "/api/v1/finance/returns",
            headers=h_mgr_q1,
            json={
                "sale_id": sale1_id,
                "return_date": "2026-04-12",
                "return_reason": "Vượt quá số đã bán",
                "lines": [
                    {
                        "sale_line_id": sale1_line_id,
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    }
                ],
            },
        )
        assert extra_ret.status_code == 409
        assert extra_ret.json()["error_code"] == "RETURN_EXCEEDS_SOLD_QUANTITY"

        # 8. Unverified Opening Cost Sale #2 (UNPAID_MANUAL, SP-OPEN) + Historical CSV Import -> Missing Cost NEVER = 0!
        sale2_draft = client.post(
            "/api/v1/sales/operational-orders",
            headers=h_mgr_q1,
            json={
                "location_id": _LOC_Q1,
                "sale_date": "2026-04-12",
                "payment_method": "CASH_MANUAL",
                "payment_status": "UNPAID_MANUAL",
                "customer_display_label": "Anh Minh",
                "lines": [{"product_id": "SP-OPEN", "quantity_sold": 2}],  # 2 * 60,000 = 120,000
            },
        ).json()
        sale2_id = sale2_draft["sale_id"]
        sale2_line_id = sale2_draft["lines"][0]["line_id"]
        assert (
            client.post(
                f"/api/v1/sales/operational-orders/{sale2_id}/confirm",
                headers=h_mgr_q1,
                json={"backdate_reason": "Nhập bù đơn cũ"},
            ).status_code
            == 200
        )

        # UNPAID_MANUAL order MUST reject non-zero refund -> 409 OVER_REFUND_BLOCKED!
        unpaid_over_ref = client.post(
            "/api/v1/finance/returns",
            headers=h_mgr_q1,
            json={
                "sale_id": sale2_id,
                "return_date": "2026-04-12",
                "return_reason": "Thử hoàn tiền trên đơn chưa thu",
                "refund_amount": "1000",
                "lines": [
                    {
                        "sale_line_id": sale2_line_id,
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    }
                ],
            },
        )
        assert unpaid_over_ref.status_code == 409
        assert unpaid_over_ref.json()["error_code"] == "OVER_REFUND_BLOCKED"

        # Valid return of 1 Hộp on UNPAID_MANUAL SP-OPEN -> refund_amount="0", NO_REFUND_UNPAID_ORDER, cost=None (NEVER "0"!)
        ret_unver = client.post(
            "/api/v1/finance/returns",
            headers=h_mgr_q1,
            json={
                "sale_id": sale2_id,
                "return_date": "2026-04-12",
                "return_reason": "Khách trả 1 hộp bánh chưa thanh toán",
                "lines": [
                    {
                        "sale_line_id": sale2_line_id,
                        "item_condition": "RESTOCKABLE",
                        "return_quantity_sold": 1,
                    }
                ],
            },
        )
        assert ret_unver.status_code == 201, ret_unver.text
        ret_unver_body = ret_unver.json()
        assert ret_unver_body["refund_amount"] == "0"
        assert ret_unver_body["refund_status"] == "NO_REFUND_UNPAID_ORDER"
        assert ret_unver_body["refund_method"] == "NONE_UNPAID_ORDER"
        assert ret_unver_body["has_unverified_cost_lines"] is True
        assert ret_unver_body["verified_restocked_cogs_reversed_amount"] is None
        assert ret_unver_body["lines"][0]["original_unit_cost_base"] is None
        assert ret_unver_body["lines"][0]["original_line_cost_amount"] is None
        assert ret_unver_body["lines"][0]["restocked_cogs_reversed_amount"] is None

        # Import 1 historical CSV order (200,000 VND) so historical revenue is also included without fake COGS
        csv_text = (
            "order_id,order_date,channel,product_id,product_name,category,quantity,unit_price\n"
            "CSV-F31-01,2026-04-08,Cửa hàng Q1,SP-OPEN,Bánh quy bơ hộp thiếc,Bánh ngọt,4,50000\n"
        )
        prev = client.post(
            "/api/v1/sales/imports/preview",
            headers=h_mgr_all,
            json={"filename": "hist_f31.csv", "csv_text": csv_text},
        ).json()
        assert (
            client.post(
                f"/api/v1/sales/imports/{prev['import_id']}/commit",
                headers=h_mgr_all,
                json={},
            ).status_code
            == 202
        )
        worker = SalesImportWorker(lambda: settings)
        while worker.run_once(settings):
            pass

        # Mixed verified + unverified scope -> PARTIAL_VERIFIED: total_net_cogs_vnd & total_gross_profit_vnd MUST be None!
        prof_mixed = client.get(
            f"/api/v1/finance/profitability?location_id={_LOC_Q1}",
            headers=h_analyst,
        ).json()
        assert prof_mixed["cost_coverage_status"] == "PARTIAL_VERIFIED"
        assert prof_mixed["total_net_cogs_vnd"] is None
        assert prof_mixed["total_gross_profit_vnd"] is None
        assert prof_mixed["total_gross_margin_pct"] is None
        assert prof_mixed["verified_net_cogs_vnd"] == "90000"
        assert prof_mixed["verified_gross_profit_vnd"] == "-90000"
        # Net unverified = (120,000 - 60,000) operational + 200,000 CSV = 260,000!
        assert prof_mixed["unverified_scope_net_revenue_vnd"] == "260000"
        assert prof_mixed["net_revenue_after_returns_vnd"] == "260000"

        # Unverified-only category -> NO_VERIFIED_COST, 0.0% coverage, ALL cogs/profit fields None (NEVER "0"!)
        prof_bakery = client.get(
            f"/api/v1/finance/profitability?location_id={_LOC_Q1}&category=Bánh ngọt",
            headers=h_analyst,
        ).json()
        assert prof_bakery["cost_coverage_status"] == "NO_VERIFIED_COST"
        assert prof_bakery["cost_coverage_revenue_pct"] == 0.0
        assert prof_bakery["total_net_cogs_vnd"] is None
        assert prof_bakery["total_gross_profit_vnd"] is None
        assert prof_bakery["verified_net_cogs_vnd"] is None
        assert prof_bakery["verified_gross_profit_vnd"] is None

        # Opening valuation coverage explicitly marks opening stock valuation UNKNOWN (total_inventory_value_vnd = None)
        cov_all = client.get("/api/v1/finance/cost-coverage", headers=h_analyst).json()
        assert cov_all["opening_valuation_status"] == "UNVERIFIED_OPENING_COST_UNKNOWN"
        assert cov_all["unverified_opening_units"] > 0
        assert cov_all["total_inventory_value_vnd"] is None
        assert cov_all["verified_inventory_value_vnd"] == "2700000"  # 69 Gói SP-VER = 2,610,000 + 90,000!

        # 9. Cross-module: D18 /inventory/overview-summary, /inventory/reconcile, ALERTS-36 RETURN_SPIKE_ALERT, RBAC & Scope
        d18 = client.get(f"/api/v1/inventory/overview-summary?location_id={_LOC_Q1}", headers=h_analyst).json()
        assert d18["inventory_turnover_status"] == "PARTIAL_VERIFIED_LEDGER_COGS"
        assert d18["profit_overview"]["cost_coverage_status"] == "PARTIAL_VERIFIED"
        assert d18["profit_overview"]["verified_net_cogs_vnd"] == "90000"
        assert d18["profit_overview"]["total_gross_profit_vnd"] is None

        # A viewer may read revenue and coverage, but no figure that reveals cost, from the same three endpoints.
        seen = client.get(f"/api/v1/finance/profitability?location_id={_LOC_Q1}", headers=h_viewer).json()
        assert seen["net_revenue_after_returns_vnd"] == "260000"
        assert seen["cost_coverage_status"] == "PARTIAL_VERIFIED"
        seen_stock = client.get("/api/v1/finance/cost-coverage", headers=h_viewer).json()
        assert seen_stock["total_on_hand_units"] == cov_all["total_on_hand_units"]
        seen_d18 = client.get(f"/api/v1/inventory/overview-summary?location_id={_LOC_Q1}", headers=h_viewer).json()
        assert seen_d18["inventory_turnover_status"] == "PARTIAL_VERIFIED_LEDGER_COGS"
        for block in (seen, *seen["by_product"], *seen["by_category"], *seen["by_location"], *seen["daily_series"], seen_stock, *seen_stock["items"]):
            assert not {k: v for k, v in block.items() if k in COST_FIELDS and v is not None}
        assert not {k: v for k, v in seen_d18["profit_overview"].items() if k in COST_FIELDS and v is not None}

        reconcile = client.get("/api/v1/inventory/reconcile", headers=h_mgr_all).json()
        assert reconcile["equation_all_balanced"] is True
        assert reconcile["legacy_inventory_items_match"] is True

        # Operational sale detail records CUSTOMER_RETURN_POSTED events
        sale1_detail = client.get(f"/api/v1/sales/operational-orders/{sale1_id}", headers=h_mgr_q1).json()
        assert any(ev["event_type"] == "CUSTOMER_RETURN_POSTED" for ev in sale1_detail["events"])

        # ALERTS-36 unlocks RETURN_SPIKE_ALERT and emits return-spike signal linking to /finance?tab=returns
        al_after = client.get("/api/v1/alerts/workspace", headers=h_mgr_all).json()
        ret_rule_after = next(r for r in al_after["rules"] if r["rule_code"] == "RETURN_SPIKE_ALERT")
        assert ret_rule_after["capability_status"] == "AVAILABLE"
        assert ret_rule_after["is_enabled"] is True
        assert any(
            a["rule_code"] == "RETURN_SPIKE_ALERT" and "/finance?tab=returns" in a["source_link_path"]
            for a in al_after["alerts"]
        )

        # RBAC & ORG-45 Branch Isolation
        assert client.get("/api/v1/finance/returnable-sales", headers=h_viewer).status_code == 403
        assert client.get("/api/v1/finance/returns", headers=h_viewer).status_code == 403
        assert client.get("/api/v1/finance/returns", headers=h_analyst).status_code == 200
        assert (
            client.post(
                "/api/v1/finance/returns",
                headers=h_analyst,
                json={
                    "sale_id": sale2_id,
                    "return_reason": "Analyst không có quyền ghi sổ",
                    "lines": [
                        {
                            "sale_line_id": sale2_line_id,
                            "item_condition": "RESTOCKABLE",
                            "return_quantity_sold": 1,
                        }
                    ],
                },
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/finance/profitability?location_id={_LOC_Q7}",
                headers=h_mgr_q1,
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/finance/cost-coverage?location_id={_LOC_Q7}",
                headers=h_mgr_q1,
            ).status_code
            == 403
        )
        assert (
            client.get(
                f"/api/v1/finance/returns?location_id={_LOC_Q7}",
                headers=h_mgr_q1,
            ).status_code
            == 403
        )

    # Confirm catalog Product.cost_price remained 100% untouched!
    with session_scope(settings) as session:
        p_ver_reloaded = session.get(Product, p_ver_pk)
        assert p_ver_reloaded is not None
        assert p_ver_reloaded.cost_price == Decimal("99000.00")
        bal_q1 = session.scalar(
            select(StockBalance).where(
                StockBalance.location_id == loc_q1_pk,
                StockBalance.product_id == p_ver_pk,
            )
        )
        assert bal_q1 is not None
        assert bal_q1.on_hand_quantity == 69
        ledger_cnt = session.scalars(
            select(StockLedgerEntry).where(
                StockLedgerEntry.reference_doc_type == "CUSTOMER_RETURN",
                StockLedgerEntry.source_namespace == ns,
            )
        ).all()
        # Return #1: 1 restock + 2 damaged (in+out) = 3; Race winner Return #2: 1 restock; Sale #2 Return: 1 restock -> 5 entries!
        assert len(ledger_cnt) == 5
