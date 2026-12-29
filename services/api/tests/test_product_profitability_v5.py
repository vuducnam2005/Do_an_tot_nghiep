from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import os
from pathlib import Path
import secrets
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Engine, create_engine, pool, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import dispose_cached_engines
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import bootstrap_admin_user
from app.modules.inventory.models import StockBalance
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product
from app.modules.products.profitability import (
    compute_product_profitability,
    format_signed_decimal_amount,
)
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    ValidatedTestTarget,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

_API_DIR = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 1. Pure Unit Tests — Single Source of Truth Profitability Math
# ---------------------------------------------------------------------------


def test_compute_product_profitability_all_margin_bands_and_boundaries() -> None:
    # LOSS: selling_price < cost_price
    loss = compute_product_profitability(Decimal("90000"), Decimal("100000"))
    assert loss.unit_profit == Decimal("-10000.00")
    assert loss.gross_margin_pct == Decimal("-11.11")
    assert loss.markup_pct == Decimal("-10.00")
    assert loss.margin_band == "LOSS"
    assert format_signed_decimal_amount(loss.unit_profit) == "-10000"

    # LOW_MARGIN: break-even (0%) and < 15%
    breakeven = compute_product_profitability(Decimal("100000"), Decimal("100000"))
    assert breakeven.unit_profit == Decimal("0.00")
    assert breakeven.gross_margin_pct == Decimal("0.00")
    assert breakeven.markup_pct == Decimal("0.00")
    assert breakeven.margin_band == "LOW_MARGIN"

    thin = compute_product_profitability(Decimal("100000"), Decimal("85010"))
    assert thin.unit_profit == Decimal("14990.00")
    assert thin.gross_margin_pct == Decimal("14.99")
    assert thin.margin_band == "LOW_MARGIN"

    # HEALTHY_MARGIN: exact 15.00% boundary and < 30%
    healthy_low = compute_product_profitability(Decimal("100000"), Decimal("85000"))
    assert healthy_low.unit_profit == Decimal("15000.00")
    assert healthy_low.gross_margin_pct == Decimal("15.00")
    assert healthy_low.margin_band == "HEALTHY_MARGIN"

    healthy_high = compute_product_profitability(Decimal("100000"), Decimal("70010"))
    assert healthy_high.gross_margin_pct == Decimal("29.99")
    assert healthy_high.margin_band == "HEALTHY_MARGIN"

    # HIGH_MARGIN: exact 30.00% boundary and above
    high_edge = compute_product_profitability(Decimal("100000"), Decimal("70000"))
    assert high_edge.unit_profit == Decimal("30000.00")
    assert high_edge.gross_margin_pct == Decimal("30.00")
    assert high_edge.markup_pct == Decimal("42.86")
    assert high_edge.margin_band == "HIGH_MARGIN"


def test_compute_product_profitability_null_and_zero_edge_cases() -> None:
    # NULL cost or selling price must NEVER coerce to 0
    missing_cost = compute_product_profitability(Decimal("120000"), None)
    assert missing_cost.unit_profit is None
    assert missing_cost.gross_margin_pct is None
    assert missing_cost.markup_pct is None
    assert missing_cost.margin_band == "MISSING_COST"

    missing_sell = compute_product_profitability(None, Decimal("80000"))
    assert missing_sell.unit_profit is None
    assert missing_sell.gross_margin_pct is None
    assert missing_sell.markup_pct is None
    assert missing_sell.margin_band == "MISSING_COST"

    # Zero selling price with positive cost -> LOSS, gross_margin_pct is None (no div-by-zero)
    free_promo = compute_product_profitability(Decimal("0"), Decimal("25000"))
    assert free_promo.unit_profit == Decimal("-25000.00")
    assert free_promo.gross_margin_pct is None
    assert free_promo.markup_pct == Decimal("-100.00")
    assert free_promo.margin_band == "LOSS"

    # Zero cost with positive selling price -> 100% gross margin, markup None
    zero_cost = compute_product_profitability(Decimal("50000"), Decimal("0"))
    assert zero_cost.unit_profit == Decimal("50000.00")
    assert zero_cost.gross_margin_pct == Decimal("100.00")
    assert zero_cost.markup_pct is None
    assert zero_cost.margin_band == "HIGH_MARGIN"

    # Both zero -> unit_profit 0, percentages None, LOW_MARGIN
    both_zero = compute_product_profitability(Decimal("0"), Decimal("0"))
    assert both_zero.unit_profit == Decimal("0.00")
    assert both_zero.gross_margin_pct is None
    assert both_zero.markup_pct is None
    assert both_zero.margin_band == "LOW_MARGIN"


# ---------------------------------------------------------------------------
# 2. PostgreSQL Integration Tests — Profitability, RBAC & Branch Scope
# ---------------------------------------------------------------------------


class _PgCtx:
    def __init__(self, scoped_dsn: str, schema_name: str) -> None:
        self.scoped_dsn = scoped_dsn
        self.schema_name = schema_name


@pytest.fixture
def profit_pg_schema() -> Iterator[_PgCtx]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for PostgreSQL profitability tests.")

    target: ValidatedTestTarget = validate_test_database_url(
        raw_test_url,
        raw_app_url=os.getenv("DATABASE_URL", ""),
    )
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine: Engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    previous_overrides = app.dependency_overrides.copy()

    try:
        with admin_engine.connect() as setup_conn:
            schema_name = create_owned_test_schema(
                setup_conn,
                target=target,
                registry=registry,
                run_id=run_id,
            )

        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        schema_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with schema_engine.connect() as mig_conn:
                mig_conn.execute(text(f'SET search_path TO "{schema_name}"'))
                mig_conn.commit()
                cfg = Config(str(_API_DIR / "alembic.ini"))
                cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
                cfg.attributes["skip_logging_config"] = True
                cfg.attributes["connection"] = mig_conn
                cfg.attributes["target_schema"] = schema_name
                cfg.attributes["database_url"] = scoped_dsn
                command.upgrade(cfg, "head")
        finally:
            schema_engine.dispose()

        app.dependency_overrides[get_settings] = lambda: Settings(
            api_env="development",
            database_url=scoped_dsn,
            sales_worker_enabled=False,
        )
        yield _PgCtx(scoped_dsn=scoped_dsn, schema_name=schema_name)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        dispose_cached_engines()
        if schema_name is not None and registry.is_owned(run_id, target, schema_name):
            with admin_engine.connect() as cleanup_conn:
                drop_owned_test_schema(
                    cleanup_conn,
                    target=target,
                    registry=registry,
                    run_id=run_id,
                    schema_name=schema_name,
                )
        admin_engine.dispose()


def _bootstrap_admin_token(client: TestClient, scoped_dsn: str) -> str:
    eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(eng) as session:
            user, _ = bootstrap_admin_user(
                session,
                username="admin_v5p2",
                password="AdminV5P2!Password123",
                display_name="Quản trị V5P2",
            )
            user.must_change_password = False
            session.commit()
    finally:
        eng.dispose()
    res = client.post(
        "/api/v1/auth/login",
        json={"username": "admin_v5p2", "password": "AdminV5P2!Password123"},
    )
    assert res.status_code == 200, res.text
    return str(res.json()["access_token"])


def _create_user_and_login(
    client: TestClient,
    admin_token: str,
    *,
    scoped_dsn: str,
    username: str,
    password: str,
    role: str,
) -> tuple[int, str]:
    create_res = client.post(
        "/api/v1/auth/users",
        headers={"Authorization": f"Bearer {admin_token}"},
        json={
            "username": username,
            "temporary_password": password,
            "display_name": f"User {username}",
            "role": role,
            # Head-office accounts are named as such: without this a new account sees no store at all
            "location_access_mode": "ALL_LOCATIONS",
        },
    )
    assert create_res.status_code == 201, create_res.text
    user_id = int(create_res.json()["id"])
    eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(eng) as session:
            user = session.get(AuthUser, user_id)
            assert user is not None
            user.must_change_password = False
            session.commit()
    finally:
        eng.dispose()
    login_res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert login_res.status_code == 200, login_res.text
    return user_id, str(login_res.json()["access_token"])


@pytest.mark.postgres_integration
def test_product_profitability_kpis_filters_sorts_rbac_and_branch_scope(
    profit_pg_schema: _PgCtx,
) -> None:
    client = TestClient(app)
    admin_token = _bootstrap_admin_token(client, profit_pg_schema.scoped_dsn)
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    _, manager_token = _create_user_and_login(
        client,
        admin_token,
        scoped_dsn=profit_pg_schema.scoped_dsn,
        username="manager_v5p2",
        password="ManagerV5P2!Password123",
        role="manager",
    )
    _, analyst_token = _create_user_and_login(
        client,
        admin_token,
        scoped_dsn=profit_pg_schema.scoped_dsn,
        username="analyst_v5p2",
        password="AnalystV5P2!Password123",
        role="analyst",
    )
    viewer_user_id, viewer_token = _create_user_and_login(
        client,
        admin_token,
        scoped_dsn=profit_pg_schema.scoped_dsn,
        username="viewer_v5p2",
        password="ViewerV5P2!Password123",
        role="viewer",
    )
    scoped_user_id, scoped_token = _create_user_and_login(
        client,
        admin_token,
        scoped_dsn=profit_pg_schema.scoped_dsn,
        username="branch_mgr_v5p2",
        password="BranchV5P2!Password123",
        role="manager",
    )

    # Verify permissions in /auth/me
    me_viewer = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {viewer_token}"})
    assert me_viewer.status_code == 200
    assert "finance:view_cost" not in me_viewer.json()["permissions"]

    for privileged_token in (admin_token, manager_token, analyst_token):
        me_priv = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {privileged_token}"})
        assert me_priv.status_code == 200
        assert "finance:view_cost" in me_priv.json()["permissions"]

    # Create 5 products spanning all 5 margin bands
    catalog_seed = [
        ("SP-LOSS", "Áo thun xả kho", "Thời trang", "90000", "100000", 10),
        ("SP-LOW", "Sữa tươi 1L", "Thực phẩm", "100000", "90000", 20),
        ("SP-HEALTHY", "Cà phê rang xay", "Đồ uống", "200000", "150000", 15),
        ("SP-HIGH", "Trà ô long thượng hạng", "Đồ uống", "300000", "180000", 5),
        ("SP-NOCOST", "Bình giữ nhiệt mới", "Gia dụng", "250000", None, 8),
    ]
    created_ids: dict[str, str] = {}
    active_namespace = ""
    for ext_id, name, cat, sell, cost, stock in catalog_seed:
        res = client.post(
            "/api/v1/products",
            headers=admin_headers,
            json={
                "external_product_id": ext_id,
                "product_name": name,
                "category": cat,
                "selling_price": sell,
                "cost_price": cost,
                "currency": "VND",
                "reorder_point": 3,
                "status": "ACTIVE",
                "initial_stock": stock,
            },
        )
        assert res.status_code == 201, res.text
        body = res.json()
        created_ids[ext_id] = body["product_id"]
        active_namespace = body["source_namespace"]

    # Add a variant with cost_price on SP-HEALTHY to test variant cost redaction for viewer
    var_res = client.post(
        f"/api/v1/products/{created_ids['SP-HEALTHY']}/variants",
        headers=admin_headers,
        json={
            "variant_sku": "SP-HEALTHY-500G",
            "variant_name": "Gói 500g",
            "selling_price": "220000",
            "cost_price": "160000",
            "status": "ACTIVE",
        },
    )
    assert var_res.status_code == 201, var_res.text

    # Seed 2 branches + branch sales + verified ledger WAC directly in Postgres
    eng = create_engine(profit_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(eng) as session:
            now = datetime.now(timezone.utc)
            loc_a = OrgLocation(
                public_id="loc_v5p2_branch_a",
                source_namespace=active_namespace,
                location_code="CN-A",
                location_name="Chi nhánh An Bình",
                location_type="STORE",
                status="ACTIVE",
                legacy_inventory_location="CN-A",
                created_at=now,
                updated_at=now,
            )
            loc_b = OrgLocation(
                public_id="loc_v5p2_branch_b",
                source_namespace=active_namespace,
                location_code="CN-B",
                location_name="Chi nhánh Bình Minh",
                location_type="STORE",
                status="ACTIVE",
                legacy_inventory_location="CN-B",
                created_at=now,
                updated_at=now,
            )
            session.add_all([loc_a, loc_b])
            session.flush()

            # Allow viewer across all locations to test finance:view_cost redaction independently
            viewer_user = session.get(AuthUser, viewer_user_id)
            assert viewer_user is not None
            viewer_user.location_access_mode = "ALL_LOCATIONS"

            # Scope branch_mgr_v5p2 strictly to loc_a
            scoped_user = session.get(AuthUser, scoped_user_id)
            assert scoped_user is not None
            scoped_user.location_access_mode = "SCOPED"
            session.add(
                UserLocationMembership(
                    user_id=scoped_user.id,
                    location_id=loc_a.id,
                    source_namespace=active_namespace,
                    is_active=True,
                )
            )

            # Seed StockBalance per branch with verified WAC on SP-HEALTHY
            prods_by_ext = {
                p.external_product_id: p
                for p in session.scalars(select(Product).where(Product.source_namespace == active_namespace))
            }
            session.add_all(
                [
                    StockBalance(
                        source_namespace=active_namespace,
                        location_id=loc_a.id,
                        product_id=prods_by_ext["SP-HEALTHY"].id,
                        opening_quantity=10,
                        posted_movements_net=0,
                        on_hand_quantity=10,
                        verified_costed_quantity=10,
                        verified_cost_pool_amount=Decimal("1520000.00"),
                        latest_verified_unit_cost=Decimal("152000.00"),
                    ),
                    StockBalance(
                        source_namespace=active_namespace,
                        location_id=loc_b.id,
                        product_id=prods_by_ext["SP-HEALTHY"].id,
                        opening_quantity=5,
                        posted_movements_net=0,
                        on_hand_quantity=5,
                        verified_costed_quantity=5,
                        verified_cost_pool_amount=Decimal("780000.00"),
                        latest_verified_unit_cost=Decimal("156000.00"),
                    ),
                    # The store ledger holds the whole stock: every other product sits at branch B, cost not verified
                    *(
                        StockBalance(
                            source_namespace=active_namespace,
                            location_id=loc_b.id,
                            product_id=prods_by_ext[ext_id].id,
                            opening_quantity=stock,
                            posted_movements_net=0,
                            on_hand_quantity=stock,
                        )
                        for ext_id, _name, _cat, _sell, _cost, stock in catalog_seed
                        if ext_id != "SP-HEALTHY"
                    ),
                ]
            )

            batch = SalesImportBatch(
                public_id="sib_v5p2_seed",
                source_namespace=active_namespace,
                source_profile="synthetic_v2",
                data_classification="DEMO_SYNTHETIC_DATA",
                provenance_confirmed_by="pytest",
                currency="VND",
                original_filename="seed.csv",
                file_checksum_sha256="a" * 64,
                file_size_bytes=100,
                raw_artifact_relpath="imports/v5p2_seed.csv",
                import_status="COMMITTED",
                total_rows=2,
                valid_rows=2,
                error_rows=0,
                created_by_user_id=scoped_user.id,
            )
            session.add(batch)
            session.flush()

            ord_a = SalesOrder(
                public_id="ord_v5p2_a01",
                source_namespace=active_namespace,
                external_order_id="ORD-A-01",
                order_date=date(2026, 12, 10),
                channel="POS_STORE",
                location_id=loc_a.id,
                branch_attribution_basis="EXPLICIT_ORDER",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=2,
                total_quantity=5,
                total_revenue=Decimal("1100000"),
                content_hash_sha256="b" * 64,
                import_batch_id=batch.id,
            )
            ord_b = SalesOrder(
                public_id="ord_v5p2_b01",
                source_namespace=active_namespace,
                external_order_id="ORD-B-01",
                order_date=date(2026, 12, 11),
                channel="POS_STORE",
                location_id=loc_b.id,
                branch_attribution_basis="EXPLICIT_ORDER",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=1,
                total_quantity=2,
                total_revenue=Decimal("180000"),
                content_hash_sha256="c" * 64,
                import_batch_id=batch.id,
            )
            session.add_all([ord_a, ord_b])
            session.flush()

            session.add_all(
                [
                    SalesOrderItem(
                        order_id=ord_a.id,
                        product_id="SP-HEALTHY",
                        product_name="Cà phê rang xay",
                        category="Đồ uống",
                        quantity=4,
                        unit_price=Decimal("200000"),
                        line_revenue=Decimal("800000"),
                        unit_cost_snapshot=Decimal("150000.00"),
                        line_cogs=Decimal("600000"),
                        line_gross_profit=Decimal("200000"),
                        cost_basis_source="CATALOG_REFERENCE_COST",
                        source_row_number=2,
                    ),
                    SalesOrderItem(
                        order_id=ord_a.id,
                        product_id="SP-HIGH",
                        product_name="Trà ô long thượng hạng",
                        category="Đồ uống",
                        quantity=1,
                        unit_price=Decimal("300000"),
                        line_revenue=Decimal("300000"),
                        unit_cost_snapshot=Decimal("180000.00"),
                        line_cogs=Decimal("180000"),
                        line_gross_profit=Decimal("120000"),
                        cost_basis_source="CATALOG_REFERENCE_COST",
                        source_row_number=3,
                    ),
                    SalesOrderItem(
                        order_id=ord_b.id,
                        product_id="SP-LOSS",
                        product_name="Áo thun xả kho",
                        category="Thời trang",
                        quantity=2,
                        unit_price=Decimal("90000"),
                        line_revenue=Decimal("180000"),
                        unit_cost_snapshot=Decimal("100000.00"),
                        line_cogs=Decimal("200000"),
                        line_gross_profit=Decimal("-20000"),
                        cost_basis_source="CATALOG_REFERENCE_COST",
                        source_row_number=4,
                    ),
                ]
            )
            session.commit()
    finally:
        eng.dispose()

    # ------------------------------------------------------------------
    # A. Admin view: exact summary metrics, all bands, WAC & period profit
    # ------------------------------------------------------------------
    list_res = client.get("/api/v1/products?page_size=20", headers=admin_headers)
    assert list_res.status_code == 200, list_res.text
    payload = list_res.json()
    summary = payload["summary"]

    assert summary["cost_visibility"] == "VISIBLE"
    assert summary["total_products"] == 5
    assert summary["products_with_full_pricing_count"] == 4
    assert summary["missing_cost_count"] == 1
    assert summary["loss_making_products_count"] == 1
    assert summary["low_margin_products_count"] == 1
    assert summary["healthy_margin_products_count"] == 1
    assert summary["high_margin_products_count"] == 1
    # Inventory retail value: 10*90k + 20*100k + 15*200k + 5*300k + 8*250k = 9,400,000
    assert summary["total_inventory_retail_value"] == "9400000"
    # Inventory cost value: 10*100k + 20*90k + 15*150k + 5*180k = 5,950,000
    assert summary["total_inventory_cost_value"] == "5950000"
    # Potential gross profit (costed stock): 10*(-10k) + 20*10k + 15*50k + 5*120k = 1,450,000
    assert summary["potential_inventory_gross_profit"] == "1450000"
    # Average margin across 4 costed items: (-11.11 + 10.00 + 25.00 + 40.00) / 4 = 15.97
    assert summary["average_gross_margin_pct"] == pytest.approx(15.97, abs=0.01)

    items_by_ext = {item["external_product_id"]: item for item in payload["items"]}
    assert items_by_ext["SP-LOSS"]["margin_band"] == "LOSS"
    assert items_by_ext["SP-LOSS"]["unit_profit"] == "-10000"
    assert "SELLING_BELOW_COST" in items_by_ext["SP-LOSS"]["attention_reasons"]
    assert items_by_ext["SP-LOSS"]["period_gross_profit"] == "-20000"

    assert items_by_ext["SP-LOW"]["margin_band"] == "LOW_MARGIN"
    assert "LOW_MARGIN_ALERT" in items_by_ext["SP-LOW"]["attention_reasons"]

    assert items_by_ext["SP-HEALTHY"]["margin_band"] == "HEALTHY_MARGIN"
    assert items_by_ext["SP-HEALTHY"]["period_units_sold"] == 4
    assert items_by_ext["SP-HEALTHY"]["period_revenue"] == "800000"
    assert items_by_ext["SP-HEALTHY"]["period_cogs"] == "600000"
    assert items_by_ext["SP-HEALTHY"]["period_gross_profit"] == "200000"
    # Weighted WAC across loc_a (10 * 152,000) + loc_b (5 * 156,000) = 2,300,000 / 15 = 153333.33
    assert items_by_ext["SP-HEALTHY"]["verified_ledger_wac"] == "153333.33"

    assert items_by_ext["SP-NOCOST"]["margin_band"] == "MISSING_COST"
    assert items_by_ext["SP-NOCOST"]["cost_price"] is None
    assert items_by_ext["SP-NOCOST"]["unit_profit"] is None

    # ------------------------------------------------------------------
    # B. Margin band filter & sorting (margin_desc, margin_asc, unit_profit_desc, period_profit_desc)
    # ------------------------------------------------------------------
    loss_only = client.get("/api/v1/products?margin_band=LOSS", headers=admin_headers)
    assert loss_only.status_code == 200
    assert [it["external_product_id"] for it in loss_only.json()["items"]] == ["SP-LOSS"]

    margin_desc = client.get("/api/v1/products?sort=margin_desc", headers=admin_headers)
    assert [it["external_product_id"] for it in margin_desc.json()["items"]] == [
        "SP-HIGH",
        "SP-HEALTHY",
        "SP-LOW",
        "SP-LOSS",
        "SP-NOCOST",
    ]

    margin_asc = client.get("/api/v1/products?sort=margin_asc", headers=admin_headers)
    assert [it["external_product_id"] for it in margin_asc.json()["items"]] == [
        "SP-LOSS",
        "SP-LOW",
        "SP-HEALTHY",
        "SP-HIGH",
        "SP-NOCOST",
    ]

    unit_profit_desc = client.get("/api/v1/products?sort=unit_profit_desc", headers=admin_headers)
    assert [it["external_product_id"] for it in unit_profit_desc.json()["items"]] == [
        "SP-HIGH",
        "SP-HEALTHY",
        "SP-LOW",
        "SP-LOSS",
        "SP-NOCOST",
    ]

    period_profit_desc = client.get("/api/v1/products?sort=period_profit_desc", headers=admin_headers)
    top3_period = [it["external_product_id"] for it in period_profit_desc.json()["items"][:3]]
    assert top3_period == ["SP-HEALTHY", "SP-HIGH", "SP-LOSS"]

    # ------------------------------------------------------------------
    # C. Viewer RBAC (no finance:view_cost) -> strict redaction & anti side-channel
    # ------------------------------------------------------------------
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
    v_list = client.get(
        "/api/v1/products?margin_band=LOSS&sort=margin_asc",
        headers=viewer_headers,
    )
    assert v_list.status_code == 200
    v_data = v_list.json()
    # margin_band=LOSS MUST be ignored for viewer -> returns all 5 products in name_asc order
    assert v_data["total"] == 5
    v_sum = v_data["summary"]
    assert v_sum["cost_visibility"] == "RESTRICTED"
    assert v_sum["total_inventory_cost_value"] is None
    assert v_sum["potential_inventory_gross_profit"] is None
    assert v_sum["average_gross_margin_pct"] is None
    assert v_sum["missing_cost_count"] == 0
    assert v_sum["loss_making_products_count"] == 0
    assert v_sum["low_margin_products_count"] == 0
    assert v_sum["healthy_margin_products_count"] == 0
    assert v_sum["high_margin_products_count"] == 0
    # Retail value remains visible!
    assert v_sum["total_inventory_retail_value"] == "9400000"

    for item in v_data["items"]:
        assert item["cost_visibility"] == "RESTRICTED"
        assert item["cost_price"] is None
        assert item["unit_profit"] is None
        assert item["gross_margin_pct"] is None
        assert item["markup_pct"] is None
        assert item["margin_band"] is None
        assert item["period_cogs"] is None
        assert item["period_gross_profit"] is None
        assert item["verified_ledger_wac"] is None
        assert "MISSING_COST_PRICE" not in item["attention_reasons"]
        assert "SELLING_BELOW_COST" not in item["attention_reasons"]
        assert "LOW_MARGIN_ALERT" not in item["attention_reasons"]

    # Viewer detail endpoint: strips variant cost_price and cost price_history rows
    v_detail = client.get(
        f"/api/v1/products/{created_ids['SP-HEALTHY']}",
        headers=viewer_headers,
    )
    assert v_detail.status_code == 200
    vd = v_detail.json()
    assert vd["product"]["cost_visibility"] == "RESTRICTED"
    assert vd["product"]["cost_price"] is None
    assert vd["product"]["verified_ledger_wac"] is None
    assert len(vd["variants"]) == 1
    assert vd["variants"][0]["cost_price"] is None
    assert vd["variants"][0]["selling_price"] == "220000"
    assert all(
        row["price_field"] not in ("BASE_COST_PRICE", "VARIANT_COST_PRICE")
        for row in vd["price_history"]
    )

    # CSV export: admin sees cost & profit columns; viewer gets ZERO cost/profit columns
    admin_csv = client.get("/api/v1/products/export.csv", headers=admin_headers)
    assert admin_csv.status_code == 200
    admin_header = admin_csv.content.decode("utf-8-sig").splitlines()[0]
    assert "cost_price" in admin_header
    assert "unit_profit" in admin_header
    assert "gross_margin_pct" in admin_header
    assert "margin_band" in admin_header

    viewer_csv = client.get("/api/v1/products/export.csv?margin_band=LOSS", headers=viewer_headers)
    assert viewer_csv.status_code == 200
    viewer_lines = viewer_csv.content.decode("utf-8-sig").splitlines()
    assert "cost_price" not in viewer_lines[0]
    assert "unit_profit" not in viewer_lines[0]
    assert "gross_margin_pct" not in viewer_lines[0]
    assert "margin_band" not in viewer_lines[0]
    # All 5 rows exported (margin_band=LOSS ignored for viewer)
    assert len(viewer_lines) == 6

    # ------------------------------------------------------------------
    # D. Branch filtering (location_id) & ORG-45 SCOPED 403 isolation
    # ------------------------------------------------------------------
    branch_a_res = client.get(
        "/api/v1/products?location_id=loc_v5p2_branch_a",
        headers=admin_headers,
    )
    assert branch_a_res.status_code == 200
    ba_items = {it["external_product_id"]: it for it in branch_a_res.json()["items"]}
    assert ba_items["SP-HEALTHY"]["on_hand_quantity"] == 10
    assert ba_items["SP-HEALTHY"]["verified_ledger_wac"] == "152000"
    assert ba_items["SP-HEALTHY"]["period_gross_profit"] == "200000"
    assert ba_items["SP-LOSS"]["period_units_sold"] == 0

    scoped_headers = {"Authorization": f"Bearer {scoped_token}"}
    scoped_ok = client.get("/api/v1/products?location_id=loc_v5p2_branch_a", headers=scoped_headers)
    assert scoped_ok.status_code == 200

    scoped_denied_list = client.get(
        "/api/v1/products?location_id=loc_v5p2_branch_b",
        headers=scoped_headers,
    )
    assert scoped_denied_list.status_code == 403

    scoped_denied_detail = client.get(
        f"/api/v1/products/{created_ids['SP-HEALTHY']}?location_id=loc_v5p2_branch_b",
        headers=scoped_headers,
    )
    assert scoped_denied_detail.status_code == 403

    scoped_denied_csv = client.get(
        "/api/v1/products/export.csv?location_id=loc_v5p2_branch_b",
        headers=scoped_headers,
    )
    assert scoped_denied_csv.status_code == 403
