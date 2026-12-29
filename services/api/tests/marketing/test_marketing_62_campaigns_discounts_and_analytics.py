"""Comprehensive unit + PostgreSQL integration tests for MARKETING-62:
Campaigns, coupons, conflict/stacking resolution, non-negative discount math,
confirmed sale snapshot immutability, before-during-after observational analytics,
FINANCE-31 cost coverage, CUSTOMER-38 cohort repeat, research facts, and zero auto-delivery.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from decimal import Decimal
from pathlib import Path
import sys

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text

from app.ai.tools import AllowlistedToolExecutor, ToolExecutionBundle
from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole
from app.modules.auth.service import hash_password
from app.modules.customers.models import CustomerOrderLink, CustomerProfile
from app.modules.finance.models import SaleLineCostSnapshot
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.organization.access import UserLocationScope
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import (
    InventoryItem,
    Product,
    ProductCategory,
    ProductPriceAudit,
    ProductPriceList,
    ProductPriceListItem,
)
from app.modules.sales.models import OperationalSaleOrder
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from scripts.datasets.generate_marketing_research_pack import generate_marketing_pack  # noqa: E402


def _make_user(
    uid: int,
    username: str,
    role: UserRole,
    *,
    location_access_mode: str = "ALL_LOCATIONS",
) -> AuthUserPublic:
    return AuthUserPublic(
        id=uid,
        username=username,
        display_name=f"Nhân sự {username}",
        role=role,
        is_admin=(role == "admin"),
        is_active=True,
        must_change_password=False,
        location_access_mode=location_access_mode,  # type: ignore[arg-type]
        permissions=list(ROLE_PERMISSIONS[role]),
    )


@contextmanager
def _override_deps(overrides: dict[object, object]) -> Iterator[None]:
    prev = app.dependency_overrides.copy()
    app.dependency_overrides.update(overrides)  # type: ignore[arg-type]
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


def test_reproducible_marketing_pack_generator_seed_42_and_guards(tmp_path: Path) -> None:
    dir_a = tmp_path / "pack_a"
    dir_b = tmp_path / "pack_b"

    m1 = generate_marketing_pack(dir_a, seed=42, source_namespace="research_mkt_pack_1")
    m2 = generate_marketing_pack(dir_b, seed=42, source_namespace="research_mkt_pack_1")
    assert m1["sha256"] == m2["sha256"]
    assert m1["data_classification"] == "DEMO_SYNTHETIC_DATA"
    assert m1["is_causal_uplift"] is False
    assert m1["delivery_execution_mode"] == "NO_AUTO_CUSTOMER_DELIVERY"

    # Non-empty directory guard
    with pytest.raises(FileExistsError):
        generate_marketing_pack(dir_a, seed=42, source_namespace="research_mkt_pack_1")

    # Protected legacy namespace guard
    for protected_ns in ("student_retail_v2_1", "default_retail"):
        with pytest.raises(ValueError):
            generate_marketing_pack(tmp_path / f"bad_{protected_ns}", seed=42, source_namespace=protected_ns)


@pytest.mark.postgres_integration
def test_alembic_0032_upgrade_downgrade_roundtrip(sales_pg_env: SalesPgTestContext) -> None:
    eng = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    expected_tables = {
        "marketing_campaigns",
        "marketing_campaign_locations",
        "marketing_campaign_targets",
        "marketing_coupons",
        "marketing_order_attributions",
        "marketing_campaign_events",
    }
    try:
        with eng.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            command.upgrade(cfg, "head")
            conn.commit()
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_up)

            command.downgrade(cfg, "20261126_0031")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.isdisjoint(tables_down)
            # Existing ORM tables remain intact and queryable at 0031
            assert conn.execute(select(OperationalSaleOrder)).all() == []
            assert conn.execute(select(CustomerProfile)).all() == []

            command.upgrade(cfg, "head")
            conn.commit()
            tables_reup = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_reup)
    finally:
        eng.dispose()


def _bootstrap_marketing_pg_fixture(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> tuple[Settings, dict[str, AuthUserPublic], dict[str, str]]:
    ns = "mkt62_test_ns"
    eng = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with eng.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            command.upgrade(cfg, "head")
            conn.commit()
    finally:
        eng.dispose()

    lh_dir = tmp_path / "lakehouse"
    models_dir = tmp_path / "models"
    lh_dir.mkdir(parents=True, exist_ok=True)
    models_dir.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        database_url=sales_pg_env.scoped_dsn,
        sales_default_namespace=ns,
        lakehouse_dir=lh_dir,
        forecast_models_dir=models_dir,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )

    with session_scope(settings) as session:
        u_admin = AuthUser(
            username="admin_mkt62",
            display_name="Quản trị Tiếp thị",
            password_hash=hash_password("AdminPass#2026!"),
            role="admin",
            is_admin=True,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
        )
        u_mgr_q1 = AuthUser(
            username="mgr_q1_mkt62",
            display_name="Quản lý Quận 1",
            password_hash=hash_password("ManagerPass#2026!"),
            role="manager",
            is_admin=False,
            is_active=True,
            location_access_mode="SCOPED",
        )
        u_analyst = AuthUser(
            username="analyst_mkt62",
            display_name="Chuyên viên Phân tích",
            password_hash=hash_password("AnalystPass#2026!"),
            role="analyst",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
        )
        u_viewer = AuthUser(
            username="viewer_mkt62",
            display_name="Người xem",
            password_hash=hash_password("ViewerPass#2026!"),
            role="viewer",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add_all([u_admin, u_mgr_q1, u_analyst, u_viewer])
        session.flush()

        loc_q1 = OrgLocation(
            public_id="loc_mkt62_q1_0001",
            source_namespace=ns,
            location_code="CN-Q1",
            location_name="Cửa hàng Quận 1",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        loc_q7 = OrgLocation(
            public_id="loc_mkt62_q7_0002",
            source_namespace=ns,
            location_code="CN-Q7",
            location_name="Cửa hàng Quận 7",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        session.add_all([loc_q1, loc_q7])
        session.flush()

        session.add(
            UserLocationMembership(
                user_id=u_mgr_q1.id,
                location_id=loc_q1.id,
                source_namespace=ns,
            )
        )
        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_mkt62_q1",
                    source_namespace=ns,
                    legacy_channel="CH_Q1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL",
                ),
                OrgChannelLocationMapping(
                    public_id="map_mkt62_q7",
                    source_namespace=ns,
                    legacy_channel="CH_Q7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL",
                ),
            ]
        )

        cat_drink = ProductCategory(
            public_id="cat_mkt62_drink",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="đồ uống",
        )
        cat_snack = ProductCategory(
            public_id="cat_mkt62_snack",
            source_namespace=ns,
            name="Bánh kẹo",
            normalized_name="bánh kẹo",
        )
        session.add_all([cat_drink, cat_snack])
        session.flush()

        prod_coffee = Product(
            public_id="prd_mkt62_cf01",
            source_namespace=ns,
            external_product_id="MKT-CF-01",
            product_name="Cà phê hạt Arabica",
            category_id=cat_drink.id,
            unit="Gói",
            purchase_unit="Thùng",
            unit_conversion_factor=Decimal("1"),
            selling_price=Decimal("100000.00"),
            cost_price=Decimal("60000.00"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        prod_cake = Product(
            public_id="prd_mkt62_ck02",
            source_namespace=ns,
            external_product_id="MKT-CK-02",
            product_name="Bánh quy bơ Pháp",
            category_id=cat_snack.id,
            unit="Hộp",
            purchase_unit="Thùng",
            unit_conversion_factor=Decimal("1"),
            selling_price=Decimal("80000.00"),
            cost_price=Decimal("50000.00"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add_all([prod_coffee, prod_cake])
        session.flush()

        # Price list & Price audit for PRODUCT-57 integration
        pl_promo = ProductPriceList(
            public_id="pl_mkt62_vip",
            source_namespace=ns,
            price_list_code="PL-UU-DAI-CF",
            price_list_name="Bảng giá ưu đãi Cà phê",
            scope_type="GLOBAL",
            currency="VND",
            is_active=True,
        )
        session.add(pl_promo)
        session.flush()
        session.add(
            ProductPriceListItem(
                public_id="pli_mkt62_cf85",
                source_namespace=ns,
                price_list_id=pl_promo.id,
                product_id=prod_coffee.id,
                unit_price=Decimal("85000.00"),
                effective_from=date(2026, 4, 8),
                effective_to=date(2026, 4, 14),
            )
        )
        session.add(
            ProductPriceAudit(
                public_id="pa_mkt62_001",
                source_namespace=ns,
                product_id=prod_coffee.id,
                price_list_id=pl_promo.id,
                price_field="PRICE_LIST_UNIT_PRICE",
                old_price=Decimal("100000.00"),
                new_price=Decimal("85000.00"),
                effective_from=date(2026, 4, 8),
                reason="Áp dụng bảng giá chiến dịch tháng 4",
            )
        )

        # Stock ledger cutover + verified weighted average cost on Coffee, unverified opening on Cake
        session.add(
            StockCutoverRun(
                public_id="scut_mkt62_00010002",
                source_namespace=ns,
                cutover_code="CUT-MKT62-01",
                status="APPLIED",
                reconcile_status="RECONCILED_OK",
                snapshot_date=date(2026, 3, 25),
                locations_count=2,
                products_count=2,
                total_snapshot_qty=400,
                total_inventory_item_qty=400,
            )
        )
        for p_obj in (prod_coffee, prod_cake):
            session.add(
                InventoryItem(
                    product_id=p_obj.id,
                    source_namespace=ns,
                    on_hand_quantity=200,
                )
            )
            for l_obj in (loc_q1, loc_q7):
                is_ver_cf = p_obj.id == prod_coffee.id
                session.add(
                    StockBalance(
                        source_namespace=ns,
                        location_id=l_obj.id,
                        product_id=p_obj.id,
                        opening_quantity=0 if is_ver_cf else 100,
                        posted_movements_net=100 if is_ver_cf else 0,
                        on_hand_quantity=100,
                        reserved_quantity=0,
                        inbound_in_transit_quantity=0,
                        outbound_in_transit_quantity=0,
                        pending_po_inbound_quantity=0,
                        verified_costed_quantity=100 if is_ver_cf else 0,
                        verified_cost_pool_amount=Decimal("6000000") if is_ver_cf else Decimal("0"),
                        latest_verified_unit_cost=Decimal("60000") if is_ver_cf else None,
                    )
                )

        # Optional identified customer (CUSTOMER-38)
        cust_1 = CustomerProfile(
            public_id="cust_mkt62_01",
            source_namespace=ns,
            customer_code="KH-MKT-001",
            external_customer_ref="CUST-VIP-01",
            home_location_id=loc_q1.id,
            privacy_status="ACTIVE",
            consent_status="ANALYTICS_OPT_IN",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add(cust_1)
        session.commit()

        users = {
            "admin": _make_user(u_admin.id, u_admin.username, "admin"),
            "mgr_q1": _make_user(u_mgr_q1.id, u_mgr_q1.username, "manager", location_access_mode="SCOPED"),
            "analyst": _make_user(u_analyst.id, u_analyst.username, "analyst"),
            "viewer": _make_user(u_viewer.id, u_viewer.username, "viewer"),
        }
        refs = {
            "loc_q1": loc_q1.public_id,
            "loc_q7": loc_q7.public_id,
            "prod_coffee": prod_coffee.public_id,
            "prod_cake": prod_cake.public_id,
            "pl_promo": pl_promo.public_id,
        }
        return settings, users, refs


def _create_and_confirm_pos_sale(
    client: TestClient,
    *,
    location_id: str,
    sale_date: str,
    product_id: str,
    qty: int,
    campaign_code: str | None = None,
    order_discount_type: str = "NONE",
    order_discount_value: str = "0",
    customer_ref: str | None = None,
) -> dict[str, object]:
    body: dict[str, object] = {
        "location_id": location_id,
        "sale_date": sale_date,
        "customer_mode": "EXTERNAL_REF" if customer_ref else "ANONYMOUS",
        "external_customer_ref": customer_ref,
        "external_campaign_code": campaign_code,
        "order_discount_type": order_discount_type,
        "order_discount_value": order_discount_value,
        "payment_method": "BANK_TRANSFER_MANUAL",
        "payment_status": "PAID_MANUAL",
        "lines": [{"product_id": product_id, "quantity_sold": qty}],
    }
    draft_res = client.post("/api/v1/sales/operational-orders", json=body)
    assert draft_res.status_code == 201, draft_res.text
    sale_id = draft_res.json()["sale_id"]
    conf_res = client.post(f"/api/v1/sales/operational-orders/{sale_id}/confirm", json={"backdate_reason": "Nhập bù đơn cũ"})
    assert conf_res.status_code == 200, conf_res.text
    return conf_res.json()


@pytest.mark.postgres_integration
def test_discount_conflict_policies_non_negative_floor_and_outbound_safety(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    settings, users, refs = _bootstrap_marketing_pg_fixture(tmp_path, sales_pg_env)
    admin = users["admin"]

    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: admin}):
        with TestClient(app) as client:
            # 1. Attempting outbound customer messaging is strictly blocked with 409
            blocked_res = client.post(
                "/api/v1/marketing/campaigns",
                json={
                    "campaign_code": "KM-AUTO-SPAM",
                    "campaign_name": "Thử gửi tin tự động",
                    "start_date": "2026-04-08",
                    "end_date": "2026-04-14",
                    "discount_value": "10",
                    "dispatch_customer_notifications": True,
                },
            )
            assert blocked_res.status_code == 409
            assert blocked_res.json()["error_code"] == "OUTBOUND_CUSTOMER_MESSAGING_DISABLED"

            # 2. Create 3 overlapping campaigns:
            # C1: 20% stackable (cap 35%), priority 10
            c1 = client.post(
                "/api/v1/marketing/campaigns",
                json={
                    "campaign_code": "KM-STACK-20",
                    "campaign_name": "Ưu đãi gộp 20%",
                    "campaign_type": "PERCENT_DISCOUNT",
                    "status": "ACTIVE",
                    "start_date": "2026-04-08",
                    "end_date": "2026-04-14",
                    "discount_value": "20",
                    "conflict_policy": "STACKABLE_CAPPED",
                    "priority_rank": 10,
                    "max_stack_discount_pct": "35.00",
                },
            )
            assert c1.status_code == 201
            assert c1.json()["campaign"]["delivery_execution_mode"] == "NO_AUTO_CUSTOMER_DELIVERY"

            # C2: 25% stackable (cap 35%), priority 20
            c2 = client.post(
                "/api/v1/marketing/campaigns",
                json={
                    "campaign_code": "KM-STACK-25",
                    "campaign_name": "Ưu đãi gộp 25%",
                    "campaign_type": "PERCENT_DISCOUNT",
                    "status": "ACTIVE",
                    "start_date": "2026-04-08",
                    "end_date": "2026-04-14",
                    "discount_value": "25",
                    "conflict_policy": "STACKABLE_CAPPED",
                    "priority_rank": 20,
                    "max_stack_discount_pct": "35.00",
                },
            )
            assert c2.status_code == 201

            # C3: Massive fixed amount coupon 500,000 VND (EXCLUSIVE_NO_STACK) to prove non-negative floor!
            c3 = client.post(
                "/api/v1/marketing/campaigns",
                json={
                    "campaign_code": "KM-SIÊU-GIẢM-500K" if False else "KM-FIX-500K",
                    "campaign_name": "Phiếu giảm sâu 500.000 ₫",
                    "campaign_type": "FIXED_AMOUNT_DISCOUNT",
                    "status": "ACTIVE",
                    "start_date": "2026-04-08",
                    "end_date": "2026-04-14",
                    "discount_value": "500000",
                    "conflict_policy": "EXCLUSIVE_NO_STACK",
                    "priority_rank": 5,
                },
            )
            assert c3.status_code == 201
            c3_id = c3.json()["campaign"]["campaign_id"]
            cpn_res = client.post(
                f"/api/v1/marketing/campaigns/{c3_id}/coupons",
                json={"coupon_code": "GIAM500K", "max_redemptions": 2},
            )
            assert cpn_res.status_code == 201

            # Preview auto-stackable on 2x 85,000 VND (PRICE_LIST effective on 2026-04-10 -> 170,000 VND gross):
            # C1 wants 20% = 34,000; C2 wants 25% = 42,500; sum = 76,500 > 35% cap (59,500 VND)!
            prev_stack = client.post(
                "/api/v1/marketing/preview-discount",
                json={
                    "location_id": refs["loc_q1"],
                    "sale_date": "2026-04-10",
                    "include_auto_active_campaigns": True,
                    "lines": [{"product_id": refs["prod_coffee"], "quantity": 2}],
                },
            )
            assert prev_stack.status_code == 200
            ps_body = prev_stack.json()
            assert ps_body["gross_subtotal_vnd"] == "170000"
            assert ps_body["effective_conflict_policy"] == "STACKABLE_CAPPED"
            assert ps_body["total_discount_vnd"] == "59500"
            assert ps_body["net_subtotal_vnd"] == "110500"
            assert ps_body["discount_capped_by_cap_or_floor"] is True

            # Preview BEST_DISCOUNT_WINS override on same cart -> picks single 25% = 42,500 VND, marks 20% SUPERSEDED_CONFLICT
            prev_best = client.post(
                "/api/v1/marketing/preview-discount",
                json={
                    "location_id": refs["loc_q1"],
                    "sale_date": "2026-04-10",
                    "include_auto_active_campaigns": True,
                    "stacking_override_mode": "BEST_DISCOUNT_WINS",
                    "lines": [{"product_id": refs["prod_coffee"], "quantity": 2}],
                },
            )
            assert prev_best.status_code == 200
            pb_body = prev_best.json()
            assert pb_body["total_discount_vnd"] == "42500"
            assert pb_body["applied_campaign_codes"] == ["KM-STACK-25"]
            outcomes = {e["campaign_code"]: e["outcome"] for e in pb_body["evaluations"]}
            assert outcomes["KM-STACK-25"] == "APPLIED"
            assert outcomes["KM-STACK-20"] == "SUPERSEDED_CONFLICT"

            # Preview 500,000 VND coupon on 170,000 VND cart -> capped at 170,000 VND, net = 0 VND (NEVER negative!)
            prev_floor = client.post(
                "/api/v1/marketing/preview-discount",
                json={
                    "location_id": refs["loc_q1"],
                    "sale_date": "2026-04-10",
                    "promo_codes": ["GIAM500K"],
                    "include_auto_active_campaigns": True,
                    "lines": [{"product_id": refs["prod_coffee"], "quantity": 2}],
                },
            )
            assert prev_floor.status_code == 200
            pf_body = prev_floor.json()
            assert pf_body["effective_conflict_policy"] == "EXCLUSIVE_NO_STACK"
            assert pf_body["total_discount_vnd"] == "170000"
            assert pf_body["net_subtotal_vnd"] == "0"
            assert pf_body["lines"][0]["net_line_amount_vnd"] == "0"
            assert pf_body["non_negative_floor_enforced"] is True


@pytest.mark.postgres_integration
def test_pos_redemption_immutability_before_during_after_returns_margin_cohort_and_rbac(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    settings, users, refs = _bootstrap_marketing_pg_fixture(tmp_path, sales_pg_env)
    admin = users["admin"]
    mgr_q1 = users["mgr_q1"]
    analyst = users["analyst"]
    viewer = users["viewer"]

    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: admin}):
        with TestClient(app) as client:
            # Create Q1 Drink Campaign (During = Apr 8..Apr 14, 7 days; Before = Apr 1..7; After = Apr 15..21)
            camp_res = client.post(
                "/api/v1/marketing/campaigns",
                json={
                    "campaign_code": "KM-CF-THANG4",
                    "campaign_name": "Tuần lễ Cà phê Quận 1",
                    "campaign_type": "PERCENT_DISCOUNT",
                    "status": "ACTIVE",
                    "start_date": "2026-04-08",
                    "end_date": "2026-04-14",
                    "discount_value": "10",
                    "conflict_policy": "BEST_DISCOUNT_WINS",
                    "usage_limit_total": 3,
                    "per_customer_limit": 2,
                    "fixed_campaign_cost_vnd": "20000",
                    "variable_cost_per_order_vnd": "5000",
                    "location_scope_mode": "SELECTED_LOCATIONS",
                    "location_ids": [refs["loc_q1"]],
                    "target_scope_mode": "CATEGORY",
                    "targets": [{"target_type": "CATEGORY", "category_name": "Đồ uống", "min_quantity": 1}],
                },
            )
            assert camp_res.status_code == 201, camp_res.text
            camp_id = camp_res.json()["campaign"]["campaign_id"]

            cpn = client.post(
                f"/api/v1/marketing/campaigns/{camp_id}/coupons",
                json={"coupon_code": "CF10Q1", "max_redemptions": 1},
            )
            assert cpn.status_code == 201

            # Create Q7-only campaign to test ORG-45 branch isolation
            camp_q7 = client.post(
                "/api/v1/marketing/campaigns",
                json={
                    "campaign_code": "KM-RIENG-Q7",
                    "campaign_name": "Ưu đãi riêng Quận 7",
                    "campaign_type": "PERCENT_DISCOUNT",
                    "status": "ACTIVE",
                    "start_date": "2026-04-08",
                    "end_date": "2026-04-14",
                    "discount_value": "15",
                    "location_scope_mode": "SELECTED_LOCATIONS",
                    "location_ids": [refs["loc_q7"]],
                },
            )
            assert camp_q7.status_code == 201
            camp_q7_id = camp_q7.json()["campaign"]["campaign_id"]

            # Seed BEFORE window sale (2026-04-03, unattributed, 1 unit @ 100,000 VND)
            _create_and_confirm_pos_sale(
                client,
                location_id=refs["loc_q1"],
                sale_date="2026-04-03",
                product_id=refs["prod_coffee"],
                qty=1,
            )

            # Seed DURING window:
            # 1) Attributed order via coupon CF10Q1 by identified customer CUST-VIP-01 (4 units @ 85,000 = 340,000; 10% disc = 34,000 -> net 306,000)
            att_sale = _create_and_confirm_pos_sale(
                client,
                location_id=refs["loc_q1"],
                sale_date="2026-04-10",
                product_id=refs["prod_coffee"],
                qty=4,
                campaign_code="CF10Q1",
                order_discount_type="PERCENT",
                order_discount_value="10",
                customer_ref="CUST-VIP-01",
            )
            att_sale_id = str(att_sale["sale_id"])
            assert att_sale["subtotal_amount"] == "340000"
            assert att_sale["total_discount_amount"] == "34000"
            assert att_sale["net_revenue_amount"] == "306000"

            # Link CUST-VIP-01 in CustomerOrderLink for cohort verification
            with session_scope(settings) as session:
                prof = session.scalar(
                    select(CustomerProfile).where(CustomerProfile.external_customer_ref == "CUST-VIP-01")
                )
                op_row = session.scalar(
                    select(OperationalSaleOrder).where(OperationalSaleOrder.public_id == att_sale_id)
                )
                assert prof is not None and op_row is not None
                session.add(
                    CustomerOrderLink(
                        public_id="col_mkt62_01",
                        source_namespace=settings.sales_default_namespace,
                        customer_id=prof.id,
                        operational_sale_id=op_row.id,
                        sales_order_id=op_row.linked_sales_order_id,
                        location_id=op_row.location_id,
                        link_source="OPERATIONAL_POS_REF",
                        data_classification="DEMO_SYNTHETIC_DATA",
                    )
                )
                # Ensure SaleLineCostSnapshot exists for verified COGS check (4 units * 60,000 = 240,000 COGS)
                existing_snap = session.scalar(
                    select(SaleLineCostSnapshot).where(SaleLineCostSnapshot.operational_sale_id == op_row.id)
                )
                if existing_snap is None:
                    ln = op_row.lines[0]
                    session.add(
                        SaleLineCostSnapshot(
                            public_id="slcs_mkt62_01",
                            source_namespace=settings.sales_default_namespace,
                            operational_sale_id=op_row.id,
                            operational_sale_line_id=ln.id,
                            location_id=op_row.location_id,
                            product_id=ln.product_id,
                            cost_basis_status="VERIFIED_WEIGHTED_AVG",
                            quantity_sold_snapshot=4,
                            issued_base_qty=4,
                            unit_cost_base_at_issue=Decimal("60000.0000"),
                            cogs_amount_at_issue=Decimal("240000"),
                        )
                    )
                session.commit()

            # 2) Exhausted coupon CF10Q1 (max_redemptions=1) MUST block second redemption with 409!
            d2 = client.post(
                "/api/v1/sales/operational-orders",
                json={
                    "location_id": refs["loc_q1"],
                    "sale_date": "2026-04-11",
                    "external_campaign_code": "CF10Q1",
                    "lines": [{"product_id": refs["prod_coffee"], "quantity_sold": 1}],
                },
            )
            assert d2.status_code == 201
            c2_fail = client.post(
                f"/api/v1/sales/operational-orders/{d2.json()['sale_id']}/confirm",
                json={"backdate_reason": "Nhập bù đơn cũ"},
            )
            assert c2_fail.status_code == 409
            assert c2_fail.json()["error_code"] == "COUPON_USAGE_LIMIT_EXCEEDED"

            # 3) Organic unattributed order in DURING window (proves we don't infer campaign from 0 discount!)
            _create_and_confirm_pos_sale(
                client,
                location_id=refs["loc_q1"],
                sale_date="2026-04-12",
                product_id=refs["prod_coffee"],
                qty=2,
            )

            # 4) Post partial customer return of 1 unit on att_sale (reverses 76,500 VND net revenue & 60,000 VND COGS)
            att_line_id = att_sale["lines"][0]["line_id"]
            ret_res = client.post(
                "/api/v1/finance/returns",
                json={
                    "sale_id": att_sale_id,
                    "return_date": "2026-04-13",
                    "return_reason_category": "CUSTOMER_CHANGED_MIND",
                    "return_reason": "Khách đổi ý trả bớt 1 gói cà phê",
                    "refund_method": "BANK_TRANSFER_MANUAL",
                    "refund_status": "REFUNDED_MANUAL",
                    "lines": [
                        {
                            "sale_line_id": att_line_id,
                            "item_condition": "RESTOCKABLE",
                            "return_quantity_sold": 1,
                        }
                    ],
                },
            )
            assert ret_res.status_code == 201, ret_res.text

            # 5) AFTER window repeat order by CUST-VIP-01 on 2026-04-18 (within 30 days!)
            after_sale = _create_and_confirm_pos_sale(
                client,
                location_id=refs["loc_q1"],
                sale_date="2026-04-18",
                product_id=refs["prod_coffee"],
                qty=1,
                customer_ref="CUST-VIP-01",
            )
            assert after_sale["net_revenue_amount"] == "100000"

            # 6) IMMUTABILITY CHECK: Edit campaign discount_value to 40% and transition to ENDED -> confirmed sale stays 306,000!
            upd_res = client.patch(
                f"/api/v1/marketing/campaigns/{camp_id}",
                json={"discount_value": "40"},
            )
            assert upd_res.status_code == 200
            end_res = client.post(
                f"/api/v1/marketing/campaigns/{camp_id}/status",
                json={"target_status": "ENDED", "reason_note": "Hoàn tất tuần lễ cà phê"},
            )
            assert end_res.status_code == 200

            recheck_sale = client.get(f"/api/v1/sales/operational-orders/{att_sale_id}")
            assert recheck_sale.status_code == 200
            assert recheck_sale.json()["subtotal_amount"] == "340000"
            assert recheck_sale.json()["total_discount_amount"] == "34000"
            assert recheck_sale.json()["net_revenue_amount"] == "306000"

            # 7) Inspect Before-During-After, Margin, Return, Cohort & Non-Causal Analytics!
            det_res = client.get(
                f"/api/v1/marketing/campaigns/{camp_id}?as_of_date=2026-04-22"
            )
            assert det_res.status_code == 200
            det = det_res.json()
            assert det["campaign"]["attribution_mode"] == "OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY"
            assert det["campaign"]["is_causal_uplift"] is False

            win_by_code = {w["window_code"]: w for w in det["windows"]}
            assert win_by_code["BEFORE"]["window_days"] == 7
            assert win_by_code["DURING"]["window_days"] == 7
            assert win_by_code["AFTER"]["window_days"] == 7
            # DURING has 2 exposed orders (1 attributed + 1 organic), 1 attributed -> 50% redemption rate!
            assert win_by_code["DURING"]["exposed_scope_orders"] == 2
            assert win_by_code["DURING"]["attributed_orders"] == 1
            assert win_by_code["DURING"]["redemption_rate_pct"] == 50.0
            # Attributed net after return: 306,000 - 76,500 = 229,500 VND
            assert win_by_code["DURING"]["attributed_net_revenue_after_returns_vnd"] == "229500"

            prof_sum = det["profitability"]
            assert prof_sum["cost_coverage_status"] == "FULL_VERIFIED"
            assert prof_sum["returned_orders_count"] == 1
            # Verified COGS after restocking 1 unit: 240,000 - 60,000 = 180,000 -> Gross profit = 229,500 - 180,000 = 49,500
            assert prof_sum["verified_scope_cogs_after_returns_vnd"] == "180000"
            assert prof_sum["total_gross_profit_after_returns_vnd"] == "49500"
            # Campaign cost: 20,000 fixed + 5,000 * 1 order = 25,000 -> Net contribution = 49,500 - 25,000 = 24,500 VND!
            assert prof_sum["total_campaign_cost_vnd"] == "25000"
            assert prof_sum["net_campaign_contribution_vnd"] == "24500"

            # Cohort repeat: CUST-VIP-01 repeated on 2026-04-18 -> 100% repeat within 30d!
            assert det["cohort_repeat"]["status"] == "OBSERVED"
            assert det["cohort_repeat"]["identified_customers_acquired_or_engaged"] == 1
            assert det["cohort_repeat"]["repeat_within_30d_customers_count"] == 1
            assert det["cohort_repeat"]["repeat_within_30d_rate_pct"] == 100.0

            # Forecast readiness abstains honestly without scoped suite
            assert det["demand_forecast"]["readiness_status"] == "INSUFFICIENT_CAMPAIGN_HISTORY"
            assert det["demand_forecast"]["is_causal_campaign_uplift_forecast"] is False

            # 8) Unknown COGS preservation test on Cake (UNVERIFIED opening stock -> NEVER treated as 0 VND!)
            cake_camp = client.post(
                "/api/v1/marketing/campaigns",
                json={
                    "campaign_code": "KM-BANH-UNVER",
                    "campaign_name": "Ưu đãi bánh quy mở sổ",
                    "campaign_type": "PERCENT_DISCOUNT",
                    "status": "ACTIVE",
                    "start_date": "2026-04-08",
                    "end_date": "2026-04-14",
                    "discount_value": "5",
                },
            )
            assert cake_camp.status_code == 201
            cake_camp_id = cake_camp.json()["campaign"]["campaign_id"]
            _create_and_confirm_pos_sale(
                client,
                location_id=refs["loc_q1"],
                sale_date="2026-04-10",
                product_id=refs["prod_cake"],
                qty=1,
                campaign_code="KM-BANH-UNVER",
                order_discount_type="PERCENT",
                order_discount_value="5",
            )
            cake_det = client.get(f"/api/v1/marketing/campaigns/{cake_camp_id}").json()
            assert cake_det["profitability"]["cost_coverage_status"] == "NO_VERIFIED_COST"
            assert cake_det["profitability"]["total_gross_profit_after_returns_vnd"] is None
            assert cake_det["profitability"]["net_campaign_contribution_vnd"] is None

            # 9) Research Facts endpoint includes price audit event + attributed vs unattributed counts
            facts_res = client.get(
                "/api/v1/marketing/research-facts?start_date=2026-04-01&end_date=2026-04-20"
            )
            assert facts_res.status_code == 200
            facts = facts_res.json()
            assert facts["total_rows"] >= 4
            assert facts["price_audit_events_count"] >= 1
            apr10_cf = [
                r
                for r in facts["rows"]
                if r["fact_date"] == "2026-04-10" and r["external_product_id"] == "MKT-CF-01"
            ]
            assert len(apr10_cf) == 1
            assert apr10_cf[0]["effective_list_price_vnd"] == "85000"
            assert apr10_cf[0]["attributed_orders_count"] == 1
            assert apr10_cf[0]["returned_units_count"] == 1

    # 10) Protected namespace backfill guard (409 LEGACY_NAMESPACE_BACKFILL_FORBIDDEN)
    protected_settings = replace(settings, sales_default_namespace="student_retail_v2_1")
    with _override_deps({get_settings: lambda: protected_settings, get_current_user: lambda: admin}):
        with TestClient(app) as client:
            forb = client.post(
                "/api/v1/marketing/imports/attributions",
                json={
                    "csv_text": "order_id,campaign_code\nORD-1,KM-CF-THANG4\n",
                    "provenance_note": "Thử nạp vào dữ liệu gốc",
                },
            )
            assert forb.status_code == 409
            assert forb.json()["error_code"] == "LEGACY_NAMESPACE_BACKFILL_FORBIDDEN"

    # 11) RBAC & ORG-45 branch isolation
    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: viewer}):
        with TestClient(app) as client:
            assert client.get("/api/v1/marketing/workspace").status_code == 403

    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: analyst}):
        with TestClient(app) as client:
            assert client.get("/api/v1/marketing/workspace").status_code == 200
            assert (
                client.post(
                    "/api/v1/marketing/campaigns",
                    json={
                        "campaign_code": "KM-NO-PERM",
                        "campaign_name": "Không đủ quyền",
                        "start_date": "2026-04-08",
                        "end_date": "2026-04-14",
                        "discount_value": "10",
                    },
                ).status_code
                == 403
            )

    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: mgr_q1}):
        with TestClient(app) as client:
            ws_q1 = client.get("/api/v1/marketing/workspace")
            assert ws_q1.status_code == 200
            codes_q1 = {c["campaign_code"] for c in ws_q1.json()["campaigns"]}
            assert "KM-CF-THANG4" in codes_q1
            assert "KM-RIENG-Q7" not in codes_q1
            # Direct access to Q7 campaign returns 403 LOCATION_ACCESS_DENIED
            assert client.get(f"/api/v1/marketing/campaigns/{camp_q7_id}").status_code == 403

    # 12) Grounded AI read tool emits verified non-causal facts without PII
    executor = AllowlistedToolExecutor(settings=settings, current_user=admin)
    bundle = ToolExecutionBundle()
    audit = executor.execute_call(
        bundle,
        tool_name="query_marketing_campaigns_overview",
        raw_arguments={"as_of_date": "2026-04-22"},
    )
    assert audit.status == "SUCCEEDED"
    assert audit.facts_emitted_count >= 4
    assert bundle.facts_payloads[0]["is_causal_uplift"] is False
    assert "CUST-VIP-01" not in str(bundle.facts_payloads)
