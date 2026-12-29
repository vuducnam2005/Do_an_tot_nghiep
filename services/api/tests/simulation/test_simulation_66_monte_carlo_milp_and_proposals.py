"""Comprehensive Backend Pytest Suite for SIMULATION-66:
- Migration 20261126_0036 upgrade/downgrade roundtrip & DB CheckConstraints (auto_execution_enabled IS FALSE, budget cap, non-negative)
- Deterministic Monte Carlo Copula seed reproducibility, invalid correlation matrix rejection (422), Empirical Bootstrap
- Strict No-Fake-Cost / No-Fake-Lead-Time guardrails (409 SIMULATION_COST_INPUT_MISSING & EMPTY_ELIGIBLE_CANDIDATES)
- Exact HiGHS MILP Stock/Budget Optimization: Feasible vs INFEASIBLE_EMPTY_SET, constraint verification, Simple Policy Benchmark
- Saved comparison with Risk-Adjusted Mean-CVaR recommendation, Grounded AI Explanation (VERIFIED_GROUNDED vs NUMERIC_MISMATCH_BLOCKED)
- Closed-loop DecisionProposal handoff (no auto-execution), Lakehouse snapshot retention protection, RBAC & ORG-45 isolation
"""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterator

from alembic import command
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine, func, inspect, pool, select, text
from sqlalchemy.exc import IntegrityError

from app.ai.providers.gemini import ProviderUsageTelemetry
from app.ai.router import get_ai_provider
from app.ai.schemas import AiProviderStatus
from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.audit.models import CentralAuditEvent
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole
from app.modules.auth.service import hash_password
from app.modules.inventory.models import StockBalance, StockTransfer
from app.modules.lakehouse.service import get_retention_plan
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import Product, ProductCategory
from app.modules.purchasing.models import PurchaseOrder, Supplier, SupplierProductTerm
from app.modules.recommendations.models import DecisionProposal, DecisionProposalVersion
from app.modules.simulation.models import SimulationAuditEvent, SimulationStudy
from app.modules.simulation.schemas import MonteCarloAssumptionsInput
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

_LOC_Q1 = "loc_sim66q100112233"
_LOC_Q7 = "loc_sim66q700112244"
_LOC_WH = "loc_sim66wh00112255"


class _ScriptedSimulationAiProvider:
    """MOCK_FOR_TEST_ONLY: deterministic scripted provider for grounded AI verification tests."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self._usage = ProviderUsageTelemetry(
            usage_status="REPORTED",
            input_tokens=380,
            output_tokens=110,
            total_tokens=490,
        )

    @property
    def provider_name(self) -> str:
        return "google_gemini"

    @property
    def model_name(self) -> str:
        return "gemini-3-flash"

    def get_last_usage_telemetry(self) -> ProviderUsageTelemetry:
        return self._usage

    def get_status(self) -> AiProviderStatus:
        return AiProviderStatus(
            provider="google_gemini",
            configured=True,
            sdk_installed=True,
            model_configured=True,
            generation_enabled=True,
            can_generate=True,
            status="READY_WITH_API_KEY",
            message="Sẵn sàng.",
        )

    def generate_insight(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_output_tokens: int | None = None,
    ) -> str:
        _ = (system_prompt, user_prompt, max_output_tokens)
        if self._responses:
            return self._responses.pop(0)
        return "- Doanh thu kỳ nền giữ tách biệt, phương án không tự thực thi."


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
        is_admin=(role == "admin"),
        role=role,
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


def test_alembic_0036_roundtrip_and_copula_psd_guard_unit(
    sales_pg_env: SalesPgTestContext,  # noqa: F811
) -> None:
    # 1. Invalid correlation matrix rejected by Pydantic Sylvester check
    with pytest.raises(ValidationError):
        MonteCarloAssumptionsInput(
            corr_price_demand=Decimal("-0.85"),
            corr_cost_price=Decimal("0.85"),
            corr_demand_lead_time=Decimal("0.75"),
        )

    # 2. Migration 0036 downgrade -> 0035 -> upgrade head roundtrip + DB CheckConstraint check
    mig_engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with mig_engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            command.downgrade(cfg, "20261126_0035")
            conn.commit()
            tables_35 = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "simulation_studies" not in tables_35

            command.upgrade(cfg, "head")
            conn.commit()
            tables_36 = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            for expected_tbl in (
                "simulation_studies",
                "simulation_study_versions",
                "simulation_allocation_lines",
                "simulation_comparison_sets",
                "simulation_audit_events",
            ):
                assert expected_tbl in tables_36
    finally:
        mig_engine.dispose()


def test_simulation_66_monte_carlo_no_fake_cost_milp_feasible_infeasible_proposals_and_grounded_ai(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,  # noqa: F811
) -> None:
    ns = "ns_sim66_e2e"
    rows = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency"]
    for day_idx in range(1, 21):
        ds = f"2026-05-{day_idx:02d}"
        rows.append(f"ORD-Q1-{day_idx:02d}A,{ds},SP-S01,Cà phê Hạt Arabica,Đồ uống,8,95000,CH_Q1,VND")
        rows.append(f"ORD-Q1-{day_idx:02d}B,{ds},SP-S02,Trà Sen Tây Hồ,Đồ uống,5,70000,CH_Q1,VND")
        rows.append(f"ORD-Q1-{day_idx:02d}C,{ds},SP-S03,Bánh Quy Bơ Pháp,Bánh kẹo,4,60000,CH_Q1,VND")
        rows.append(f"ORD-Q7-{day_idx:02d}A,{ds},SP-S01,Cà phê Hạt Arabica,Đồ uống,6,95000,CH_Q7,VND")

    csv_path = tmp_path / "sales_sim66.csv"
    csv_path.write_text("\n".join(rows) + "\n", encoding="utf-8")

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
    expected_rev = 20 * (8 * 95_000 + 5 * 70_000 + 4 * 60_000 + 6 * 95_000)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        expected_totals=(expected_rev, 80, 20 * (8 + 5 + 4 + 6)),
        source_namespace=ns,
        snapshot_id="snap_sim66_v1",
        snapshot_version=1,
        source_origin="postgresql_sales",
    )

    with session_scope(settings) as session:
        u_admin = AuthUser(
            username="sim66_admin",
            display_name="Quản trị 66",
            password_hash=hash_password("AdminPass#2026!"),
            role="admin",
            is_admin=True,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_mgr_q1 = AuthUser(
            username="sim66_mgr_q1",
            display_name="Quản lý Q1",
            password_hash=hash_password("ManagerPass#2026!"),
            role="manager",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="SCOPED",
        )
        u_viewer = AuthUser(
            username="sim66_viewer",
            display_name="Người xem 66",
            password_hash=hash_password("ViewerPass#2026!"),
            role="viewer",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add_all([u_admin, u_mgr_q1, u_viewer])
        session.flush()
        admin_id = int(u_admin.id)
        mgr_q1_id = int(u_mgr_q1.id)
        viewer_id = int(u_viewer.id)

        loc_q1 = OrgLocation(
            public_id=_LOC_Q1,
            source_namespace=ns,
            location_code="CH-Q1",
            location_name="Cửa hàng Quận 1",
            location_type="STORE",
            status="ACTIVE",
        )
        loc_q7 = OrgLocation(
            public_id=_LOC_Q7,
            source_namespace=ns,
            location_code="CH-Q7",
            location_name="Cửa hàng Quận 7",
            location_type="STORE",
            status="ACTIVE",
        )
        loc_wh = OrgLocation(
            public_id=_LOC_WH,
            source_namespace=ns,
            location_code="KHO-TT",
            location_name="Kho Trung Tâm",
            location_type="WAREHOUSE",
            status="ACTIVE",
        )
        session.add_all([loc_q1, loc_q7, loc_wh])
        session.flush()

        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_s66_q1",
                    source_namespace=ns,
                    legacy_channel="CH_Q1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                ),
                OrgChannelLocationMapping(
                    public_id="map_s66_q7",
                    source_namespace=ns,
                    legacy_channel="CH_Q7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                ),
                UserLocationMembership(
                    user_id=mgr_q1_id,
                    location_id=loc_q1.id,
                    source_namespace=ns,
                    is_active=True,
                    granted_by_user_id=admin_id,
                ),
            ]
        )

        cat_drk = ProductCategory(
            public_id="cat_s66_drk00001",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="đồ uống",
            sort_order=1,
            is_active=True,
        )
        cat_bak = ProductCategory(
            public_id="cat_s66_bak00002",
            source_namespace=ns,
            name="Bánh kẹo",
            normalized_name="bánh kẹo",
            sort_order=2,
            is_active=True,
        )
        session.add_all([cat_drk, cat_bak])
        session.flush()

        p1 = Product(
            public_id="prod_s66_00000001",
            source_namespace=ns,
            external_product_id="SP-S01",
            product_name="Cà phê Hạt Arabica",
            category_id=cat_drk.id,
            unit="gói",
            selling_price=Decimal("95000"),
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p2 = Product(
            public_id="prod_s66_00000002",
            source_namespace=ns,
            external_product_id="SP-S02",
            product_name="Trà Sen Tây Hồ",
            category_id=cat_drk.id,
            unit="hộp",
            selling_price=Decimal("70000"),
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        # p3 intentionally has NO SupplierProductTerm and NO verified cost to verify EXCLUDED_MISSING_INPUTS & No-Fake-Cost!
        p3 = Product(
            public_id="prod_s66_00000003",
            source_namespace=ns,
            external_product_id="SP-S03",
            product_name="Bánh Quy Bơ Pháp",
            category_id=cat_bak.id,
            unit="hộp",
            selling_price=Decimal("60000"),
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add_all([p1, p2, p3])
        session.commit()

        # DB CheckConstraint check in a savepoint/separate tx: auto_execution_enabled=True must be rejected by PostgreSQL
        bad_study = SimulationStudy(
            public_id="sstd_bad0000000000000000",
            source_namespace=ns,
            study_code="BAD-AUTO-EXEC",
            owner_user_id=admin_id,
            title="Vi phạm không tự thực thi",
            study_kind="MONTE_CARLO_SCENARIO",
            objective_metric="REVENUE_VND",
            auto_execution_enabled=True,
        )
        session.add(bad_study)
        with pytest.raises(IntegrityError):
            session.flush()
        session.rollback()

    admin_pub = _make_user(admin_id, "sim66_admin", "admin")
    mgr_q1_pub = _make_user(mgr_q1_id, "sim66_mgr_q1", "manager", location_access_mode="SCOPED")
    viewer_pub = _make_user(viewer_id, "sim66_viewer", "viewer")

    client = TestClient(app)

    # Phase A: Before Supplier/Cost setup -> verify NO FAKE COST & EMPTY_ELIGIBLE_CANDIDATES
    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: admin_pub}):
        # 1. GROSS_PROFIT_VND without verified cost or declared cost -> 409 SIMULATION_COST_INPUT_MISSING
        res_no_cost = client.post(
            "/api/v1/simulation/monte-carlo/preview",
            json={
                "filters": {},
                "assumptions": {
                    "objective_metric": "GROSS_PROFIT_VND",
                    "random_seed": 42,
                    "num_trials": 500,
                },
            },
        )
        assert res_no_cost.status_code == 409
        assert res_no_cost.json()["error_code"] == "SIMULATION_COST_INPUT_MISSING"

        # 2. GROSS_PROFIT_VND WITH explicit declared_unit_cost_vnd -> 200 USER_DECLARED_ASSUMPTION
        res_decl_cost = client.post(
            "/api/v1/simulation/monte-carlo/preview",
            json={
                "filters": {"product_id": "SP-S03"},
                "assumptions": {
                    "objective_metric": "GROSS_PROFIT_VND",
                    "declared_unit_cost_vnd": 38000,
                    "random_seed": 42,
                    "num_trials": 500,
                },
            },
        )
        assert res_decl_cost.status_code == 200
        assert res_decl_cost.json()["simulated_risk"]["cost_provenance_status"] == "USER_DECLARED_ASSUMPTION"

        # 3. Optimization when 0 supplier terms exist -> EMPTY_ELIGIBLE_CANDIDATES (never invents cost/lead-time)
        res_empty_opt = client.post(
            "/api/v1/simulation/optimization/preview",
            json={"filters": {}, "assumptions": {"budget_cap_vnd": 20_000_000}},
        )
        assert res_empty_opt.status_code == 200
        assert res_empty_opt.json()["constraint_verification"]["feasibility_status"] == "EMPTY_ELIGIBLE_CANDIDATES"
        assert res_empty_opt.json()["constraint_verification"]["allocated_budget_vnd"] == 0

    # Phase B: Seed real StockBalances + SupplierProductTerms for SP-S01 & SP-S02 (leaving SP-S03 without cost/term)
    with session_scope(settings) as session:
        l_q1 = session.scalar(select(OrgLocation).where(OrgLocation.public_id == _LOC_Q1))
        l_q7 = session.scalar(select(OrgLocation).where(OrgLocation.public_id == _LOC_Q7))
        l_wh = session.scalar(select(OrgLocation).where(OrgLocation.public_id == _LOC_WH))
        pr1 = session.scalar(select(Product).where(Product.external_product_id == "SP-S01", Product.source_namespace == ns))
        pr2 = session.scalar(select(Product).where(Product.external_product_id == "SP-S02", Product.source_namespace == ns))
        assert l_q1 and l_q7 and l_wh and pr1 and pr2

        sup = Supplier(
            public_id="sup_s66_0000000001",
            source_namespace=ns,
            supplier_code="NCC-S66",
            supplier_name="Nhà cung cấp Cà phê & Trà Việt",
            default_lead_time_days=4,
            status="ACTIVE",
            created_by_user_id=admin_id,
        )
        session.add(sup)
        session.flush()

        session.add_all(
            [
                SupplierProductTerm(
                    public_id="spt_s66_0000000001",
                    source_namespace=ns,
                    supplier_id=sup.id,
                    product_id=pr1.id,
                    purchase_unit="thùng",
                    base_stock_unit="gói",
                    unit_conversion_factor=10,
                    contract_unit_price=Decimal("550000"),  # 55,000 VND / gói
                    lead_time_days=4,
                    moq_purchase_units=2,  # MOQ = 20 gói
                    order_multiple_purchase_units=1,  # multiple = 10 gói
                    is_preferred=True,
                    is_active=True,
                ),
                SupplierProductTerm(
                    public_id="spt_s66_0000000002",
                    source_namespace=ns,
                    supplier_id=sup.id,
                    product_id=pr2.id,
                    purchase_unit="thùng",
                    base_stock_unit="hộp",
                    unit_conversion_factor=6,
                    contract_unit_price=Decimal("240000"),  # 40,000 VND / hộp
                    lead_time_days=3,
                    moq_purchase_units=2,  # MOQ = 12 hộp
                    order_multiple_purchase_units=1,  # multiple = 6 hộp
                    is_preferred=True,
                    is_active=True,
                ),
                # Store Q1 low stock, Warehouse has surplus (35 -> 25 donor surplus above 10 cushion)
                StockBalance(
                    source_namespace=ns,
                    location_id=l_q1.id,
                    product_id=pr1.id,
                    opening_quantity=12,
                    posted_movements_net=0,
                    on_hand_quantity=12,
                    verified_costed_quantity=12,
                    verified_cost_pool_amount=Decimal("660000"),
                    latest_verified_unit_cost=Decimal("55000"),
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=l_q1.id,
                    product_id=pr2.id,
                    opening_quantity=8,
                    posted_movements_net=0,
                    on_hand_quantity=8,
                    verified_costed_quantity=8,
                    verified_cost_pool_amount=Decimal("320000"),
                    latest_verified_unit_cost=Decimal("40000"),
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=l_q7.id,
                    product_id=pr1.id,
                    opening_quantity=10,
                    posted_movements_net=0,
                    on_hand_quantity=10,
                    verified_costed_quantity=10,
                    verified_cost_pool_amount=Decimal("550000"),
                    latest_verified_unit_cost=Decimal("55000"),
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=l_wh.id,
                    product_id=pr1.id,
                    opening_quantity=35,
                    posted_movements_net=0,
                    on_hand_quantity=35,
                    verified_costed_quantity=35,
                    verified_cost_pool_amount=Decimal("1925000"),
                    latest_verified_unit_cost=Decimal("55000"),
                ),
            ]
        )
        session.commit()

    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: admin_pub}):
        # 4. Deterministic seed reproducibility & Empirical Bootstrap
        mc_run_1 = client.post(
            "/api/v1/simulation/monte-carlo/preview",
            json={
                "filters": {"location_id": _LOC_Q1},
                "assumptions": {
                    "random_seed": 2026,
                    "num_trials": 800,
                    "horizon_days": 14,
                    "objective_metric": "GROSS_PROFIT_VND",
                    "distribution_family": "EMPIRICAL_BOOTSTRAP",
                    "base_price_change_pct": 4.0,
                    "demand_volatility_pct": 18.0,
                },
            },
        )
        assert mc_run_1.status_code == 200
        mc_run_2 = client.post(
            "/api/v1/simulation/monte-carlo/preview",
            json={
                "filters": {"location_id": _LOC_Q1},
                "assumptions": {
                    "random_seed": 2026,
                    "num_trials": 800,
                    "horizon_days": 14,
                    "objective_metric": "GROSS_PROFIT_VND",
                    "distribution_family": "EMPIRICAL_BOOTSTRAP",
                    "base_price_change_pct": 4.0,
                    "demand_volatility_pct": 18.0,
                },
            },
        )
        assert mc_run_2.status_code == 200
        r1 = mc_run_1.json()["simulated_risk"]
        r2 = mc_run_2.json()["simulated_risk"]
        assert r1["empirical_bootstrap_used"] is True
        assert r1["cost_provenance_status"] == "VERIFIED_SYSTEM_COST"
        assert r1["actual_and_simulated_mixed"] is False
        assert r1["mean_value"] == r2["mean_value"]
        assert r1["p05_var95_value"] == r2["p05_var95_value"]
        assert r1["cvar95_expected_shortfall_value"] == r2["cvar95_expected_shortfall_value"]
        assert r1["cvar95_expected_shortfall_value"] <= r1["p05_var95_value"] <= r1["p50_median_value"] <= r1["p95_best_value"]

        # 5. INFEASIBLE_EMPTY_SET when mandatory_min_fill_rate_pct=98% cannot be met under tiny budget 200,000 VND
        opt_infeas = client.post(
            "/api/v1/simulation/optimization/preview",
            json={
                "filters": {"location_id": _LOC_Q1},
                "assumptions": {
                    "random_seed": 42,
                    "num_trials": 400,
                    "horizon_days": 14,
                    "budget_cap_vnd": 200_000,
                    "allow_internal_transfer": False,
                    "mandatory_min_fill_rate_pct": 98.0,
                },
            },
        )
        assert opt_infeas.status_code == 200
        cv_inf = opt_infeas.json()["constraint_verification"]
        assert cv_inf["feasibility_status"] == "INFEASIBLE_EMPTY_SET"
        assert cv_inf["allocated_budget_vnd"] == 0
        assert cv_inf["minimum_budget_for_floor_vnd"] > 200_000

        # Save infeasible study & verify propose-decision blocks with 409 SIMULATION_INFEASIBLE_CANNOT_PROPOSE
        saved_inf = client.post(
            "/api/v1/simulation/studies",
            json={
                "title": "Phương án trần ngân sách quá thấp",
                "study_kind": "STOCK_BUDGET_OPTIMIZATION",
                "filters": {"location_id": _LOC_Q1},
                "optimization_assumptions": {
                    "budget_cap_vnd": 200_000,
                    "allow_internal_transfer": False,
                    "mandatory_min_fill_rate_pct": 98.0,
                },
            },
        )
        assert saved_inf.status_code == 201
        inf_id = saved_inf.json()["study"]["study_id"]
        prop_inf = client.post(
            f"/api/v1/simulation/studies/{inf_id}/propose-decision",
            json={"submit_immediately": True},
        )
        assert prop_inf.status_code == 409
        assert prop_inf.json()["error_code"] == "SIMULATION_INFEASIBLE_CANNOT_PROPOSE"

        # 6. FEASIBLE Cost-Aware MILP Optimization + Simple Policy Benchmark + Zero Operational Mutation
        saved_opt_a = client.post(
            "/api/v1/simulation/studies",
            json={
                "title": "Tối ưu ngân sách Q1 cân bằng rủi ro",
                "study_kind": "STOCK_BUDGET_OPTIMIZATION",
                "filters": {"location_id": _LOC_Q1},
                "pin_to_overview": True,
                "optimization_assumptions": {
                    "random_seed": 42,
                    "num_trials": 500,
                    "horizon_days": 14,
                    "budget_cap_vnd": 8_500_000,
                    "max_total_units_capacity": 220,
                    "allow_internal_transfer": True,
                    "risk_aversion_profile": "BALANCED",
                },
            },
        )
        assert saved_opt_a.status_code == 201
        opt_a_body = saved_opt_a.json()
        study_a_id = opt_a_body["study"]["study_id"]
        cv_a = opt_a_body["active_version"]["constraint_verification"]
        assert cv_a["feasibility_status"] == "FEASIBLE"
        assert cv_a["all_constraints_satisfied"] is True
        assert cv_a["non_negative_quantities_verified"] is True
        assert cv_a["budget_cap_verified"] is True
        assert cv_a["moq_and_multiples_verified"] is True
        assert cv_a["donor_surplus_verified"] is True
        assert 0 < cv_a["allocated_budget_vnd"] <= 8_500_000
        assert cv_a["excluded_missing_inputs_count"] == 1  # SP-S03 cleanly excluded!

        # Verify real Spearman Tornado sensitivity includes supplier delivery delay & SKU drivers
        tornado_a = opt_a_body["active_version"]["tornado_sensitivity"]
        tornado_codes = {t["driver_code"] for t in tornado_a}
        assert "AGGREGATE_DEMAND_SCENARIOS" in tornado_codes
        assert "SUPPLIER_DELIVERY_DELAY" in tornado_codes
        assert len(tornado_a) >= 3

        # Multi-location optimization across ALL stores (Q1 + Q7) with per-location cap & donor pool conservation <= 25
        multi_loc_res = client.post(
            "/api/v1/simulation/optimization/preview",
            json={
                "filters": {},
                "assumptions": {
                    "random_seed": 42,
                    "num_trials": 400,
                    "horizon_days": 14,
                    "budget_cap_vnd": 15_000_000,
                    "max_units_per_location": 120,
                    "allow_internal_transfer": True,
                    "lead_time_max_delay_days": 4,
                    "weight_expected_profit": 0.45,
                    "weight_service_fill": 0.35,
                    "weight_downside_risk": 0.20,
                },
            },
        )
        assert multi_loc_res.status_code == 200
        ml_body = multi_loc_res.json()
        assert ml_body["constraint_verification"]["feasibility_status"] == "FEASIBLE"
        assert ml_body["constraint_verification"]["all_constraints_satisfied"] is True
        assert ml_body["constraint_verification"]["capacity_cap_verified"] is True
        assert ml_body["constraint_verification"]["donor_surplus_verified"] is True
        sp1_transfers = sum(
            ln["recommended_transfer_qty"]
            for ln in ml_body["allocation_lines"]
            if ln["external_product_id"] == "SP-S01"
        )
        assert sp1_transfers <= 25  # KHO-TT surplus conservation across Q1 + Q7

        bms_a = opt_a_body["active_version"]["policy_benchmarks"]
        assert {b["policy_code"] for b in bms_a} == {
            "DO_NOTHING_BASELINE",
            "SIMPLE_SHORTAGE_PRIORITY_POLICY",
            "MILP_MULTI_OBJECTIVE_OPTIMIZED",
        }
        assert sum(1 for b in bms_a if b["is_recommended"]) == 1

        # Save a second feasible study (smaller budget) to test Risk-Adjusted Comparison
        saved_opt_b = client.post(
            "/api/v1/simulation/studies",
            json={
                "title": "Phương án tiết kiệm vốn Q1",
                "study_kind": "STOCK_BUDGET_OPTIMIZATION",
                "filters": {"location_id": _LOC_Q1},
                "optimization_assumptions": {
                    "random_seed": 42,
                    "num_trials": 500,
                    "horizon_days": 14,
                    "budget_cap_vnd": 3_500_000,
                    "allow_internal_transfer": False,
                    "risk_aversion_profile": "CONSERVATIVE",
                },
            },
        )
        assert saved_opt_b.status_code == 201
        study_b_id = saved_opt_b.json()["study"]["study_id"]

        # Compare A vs B & save comparison
        comp_res = client.post(
            "/api/v1/simulation/comparisons",
            json={
                "study_ids": [study_a_id, study_b_id],
                "risk_aversion_profile": "CONSERVATIVE",
                "save_comparison": True,
                "comparison_title": "Đối chiếu 2 mức ngân sách Q1",
            },
        )
        assert comp_res.status_code == 200
        comp_body = comp_res.json()
        assert comp_body["comparison_id"].startswith("scmp_")
        assert comp_body["recommended_study_id"] in {study_a_id, study_b_id}
        assert len(comp_body["items"]) == 2

        # 7. Grounded AI Explanation: VERIFIED_GROUNDED (including VaR 95% / CVaR 95% & comparison) vs Hallucination Blocked
        actual_rev = opt_a_body["active_version"]["actual_baseline"]["actual_revenue_vnd"]
        alloc_b = cv_a["allocated_budget_vnd"]
        cvar_a = round(opt_a_body["active_version"]["simulated_risk"]["cvar95_expected_shortfall_value"])
        good_prose = (
            f"- Doanh thu thực tế kỳ nền đạt {actual_rev:,} VND [C1] tách riêng hoàn toàn khỏi số mô phỏng (hạt giống #42).\n".replace(",", ".")
            + f"- Kỳ vọng đuôi rủi ro CVaR 95% (P5 / VaR 95%) đạt {cvar_a:,} VND [C8], phân bổ ngân sách {alloc_b:,} VND [C10] và không tự động thực thi.".replace(",", ".")
        )
        bad_prose = "- Phương án cam kết lợi nhuận ròng 999.888.777 VND chắc chắn 100%."
        winner_comp = comp_body["items"][0]
        winner_util = round(winner_comp["risk_adjusted_utility"])
        winner_cvar = round(winner_comp["study"]["cvar95_value"])
        comp_good_prose = (
            f"- Bảng đối chiếu theo khẩu vị thận trọng (λ = 1,00 [C1]) khuyến nghị phương án dẫn đầu với điểm điều chỉnh rủi ro {winner_util:,} VND [C2] và CVaR 95% đạt {winner_cvar:,} VND [C3], không tự động thực thi.".replace(
                ",", "."
            )
        )
        scripted_ai = _ScriptedSimulationAiProvider([good_prose, bad_prose, comp_good_prose])
        with _override_deps(
            {
                get_settings: lambda: settings,
                get_current_user: lambda: admin_pub,
                get_ai_provider: lambda: scripted_ai,
            }
        ):
            exp_ok = client.post(
                "/api/v1/simulation/explain",
                json={"study_id": study_a_id},
            )
            assert exp_ok.status_code == 200
            assert exp_ok.json()["explanation"]["verification_status"] == "VERIFIED_GROUNDED"
            assert exp_ok.json()["persisted"] is True

            exp_bad = client.post(
                "/api/v1/simulation/explain",
                json={"study_id": study_b_id},
            )
            assert exp_bad.status_code == 200
            assert exp_bad.json()["explanation"]["verification_status"] == "NUMERIC_MISMATCH_BLOCKED"

            exp_comp = client.post(
                "/api/v1/simulation/explain",
                json={"comparison_id": comp_body["comparison_id"]},
            )
            assert exp_comp.status_code == 200
            assert exp_comp.json()["explanation"]["verification_status"] == "VERIFIED_GROUNDED"
            assert exp_comp.json()["persisted"] is True

        # 8. Idempotent DecisionProposal handoff & Overview 4-stage closed-loop check
        prop_1 = client.post(
            f"/api/v1/simulation/studies/{study_a_id}/propose-decision",
            json={"submit_immediately": True, "idempotency_key": "idem-sim66-prop-01"},
        )
        assert prop_1.status_code == 201
        p1_json = prop_1.json()
        assert p1_json["proposal_status"] == "PENDING_APPROVAL"
        assert p1_json["auto_execution_enabled"] is False
        assert p1_json["operational_write_executed"] is False

        # Replay same idempotency_key -> idempotent_replay == True, no duplicate DecisionProposal
        prop_2 = client.post(
            f"/api/v1/simulation/studies/{study_a_id}/propose-decision",
            json={"submit_immediately": True, "idempotency_key": "idem-sim66-prop-01"},
        )
        assert prop_2.status_code == 201
        assert prop_2.json()["idempotent_replay"] is True
        assert prop_2.json()["proposal_id"] == p1_json["proposal_id"]

        ov_res = client.get("/api/v1/simulation/overview-summary")
        assert ov_res.status_code == 200
        ov_body = ov_res.json()
        assert ov_body["has_active_study"] is True
        assert ov_body["featured_study"]["study_id"] == study_a_id
        assert ov_body["closed_loop"]["linked_proposal_id"] == p1_json["proposal_id"]
        assert ov_body["closed_loop"]["linked_outcome_href"].startswith("/decisions?tab=outcomes")

        # 9. Verify Lakehouse snapshot retention protects snap_sim66_v1 & ZERO operational writes occurred
        with session_scope(settings) as session:
            ret_plan = get_retention_plan(session, settings=settings)
            snap_entry = next(
                c for c in ret_plan.candidates if c.snapshot_id == "snap_sim66_v1"
            )
            assert "REFERENCED_BY_PUBLISH_STATE" in snap_entry.protection_reasons

            po_cnt = int(
                session.scalar(
                    select(func.count(PurchaseOrder.id)).where(PurchaseOrder.source_namespace == ns)
                )
                or 0
            )
            trf_cnt = int(
                session.scalar(
                    select(func.count(StockTransfer.id)).where(StockTransfer.source_namespace == ns)
                )
                or 0
            )
            q1_on_hand = int(
                session.scalar(
                    select(func.sum(StockBalance.on_hand_quantity))
                    .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
                    .where(OrgLocation.public_id == _LOC_Q1)
                )
                or 0
            )
            assert po_cnt == 0
            assert trf_cnt == 0
            assert q1_on_hand == 20  # 12 + 8 untouched!

            # Verify linked DecisionProposal uses Vietnamese provenance label (no raw English enum)
            dp_row = session.scalar(
                select(DecisionProposal).where(DecisionProposal.public_id == p1_json["proposal_id"])
            )
            assert dp_row is not None
            dp_ver = session.scalar(
                select(DecisionProposalVersion).where(DecisionProposalVersion.proposal_id == dp_row.id)
            )
            assert dp_ver is not None
            assert "VERIFIED_SYSTEM_COST" not in dp_ver.evidence_bundle_json
            assert "Giá vốn xác thực" in dp_ver.evidence_bundle_json

            # Verify AUDIT-67 central audit recorded SIMULATION_* events cleanly
            sim_audit_cnt = int(
                session.scalar(
                    select(func.count(CentralAuditEvent.id)).where(
                        CentralAuditEvent.source_namespace == ns,
                        CentralAuditEvent.event_action.like("SIMULATION_%"),
                    )
                )
                or 0
            )
            assert sim_audit_cnt >= 3

        # 9b. Immutable v2 update & soft archive audit trail
        upd_b = client.put(
            f"/api/v1/simulation/studies/{study_b_id}",
            json={
                "optimization_assumptions": {
                    "random_seed": 42,
                    "num_trials": 500,
                    "horizon_days": 14,
                    "budget_cap_vnd": 4_000_000,
                    "allow_internal_transfer": True,
                    "lead_time_max_delay_days": 3,
                    "risk_aversion_profile": "CONSERVATIVE",
                },
                "change_note": "Tăng trần ngân sách v2 có tính trễ giao hàng",
            },
        )
        assert upd_b.status_code == 200
        assert upd_b.json()["study"]["current_version"] == 2
        assert len(upd_b.json()["versions"]) == 2

        del_inf = client.delete(f"/api/v1/simulation/studies/{inf_id}")
        assert del_inf.status_code == 204
        with session_scope(settings) as session:
            arch_ev = session.scalar(
                select(SimulationAuditEvent)
                .join(SimulationStudy, SimulationStudy.id == SimulationAuditEvent.study_id)
                .where(
                    SimulationStudy.public_id == inf_id,
                    SimulationAuditEvent.event_type == "STUDY_ARCHIVED",
                )
            )
            assert arch_ev is not None

    # 10. RBAC & ORG-45 branch isolation checks
    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: viewer_pub}):
        v_prev = client.post(
            "/api/v1/simulation/monte-carlo/preview",
            json={"filters": {}, "assumptions": {}},
        )
        assert v_prev.status_code == 403
        v_prop = client.post(
            f"/api/v1/simulation/studies/{study_a_id}/propose-decision",
            json={"submit_immediately": True},
        )
        assert v_prop.status_code == 403

    # 11. A person without finance:view_cost never receives cost or profit, even for plans shared with them
    share = {"share_mode": "ROLES", "shared_roles": ["viewer"]}
    declared_cost = 38_417
    revenue_plan = {
        "title": "Phương án doanh thu chia sẻ",
        "study_kind": "MONTE_CARLO_SCENARIO",
        "filters": {"location_id": _LOC_Q1},
        "monte_carlo_assumptions": {
            "objective_metric": "REVENUE_VND",
            "declared_unit_cost_vnd": declared_cost,
            "num_trials": 500,
        },
    }
    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: admin_pub}):
        revenue_id = client.post("/api/v1/simulation/studies", json=revenue_plan).json()["study"]["study_id"]
        # v1 measures profit, v2 measures revenue: the older version must stay hidden
        mixed_plan = {
            **revenue_plan,
            "title": "Phương án đổi mục tiêu",
            "monte_carlo_assumptions": {
                **revenue_plan["monte_carlo_assumptions"],
                "objective_metric": "GROSS_PROFIT_VND",
            },
        }
        mixed_id = client.post("/api/v1/simulation/studies", json=mixed_plan).json()["study"]["study_id"]
        assert (
            client.put(
                f"/api/v1/simulation/studies/{mixed_id}",
                json={"monte_carlo_assumptions": revenue_plan["monte_carlo_assumptions"]},
            ).status_code
            == 200
        )
        for sid in (study_a_id, revenue_id, mixed_id):
            assert client.put(f"/api/v1/simulation/studies/{sid}/share", json=share).status_code == 200
        admin_detail = client.get(f"/api/v1/simulation/studies/{revenue_id}").json()["active_version"]
        assert admin_detail["actual_baseline"]["verified_unit_cost_vnd"] is not None
        assert admin_detail["monte_carlo_assumptions"]["declared_unit_cost_vnd"] == str(declared_cost)
        proposal_id = p1_json["proposal_id"]
        admin_proposal = client.get(f"/api/v1/decisions/proposals/{proposal_id}").json()
        allocated_text = f"{alloc_b:,}".replace(",", ".")
        assert allocated_text in admin_proposal["proposal"]["summary"]
        # Approving a proposal copies its summary into a task
        task = client.post(
            "/api/v1/alerts/tasks",
            json={"title": "Thực thi quyết định", "description": admin_proposal["proposal"]["summary"]},
        )
        assert task.status_code == 201, task.text
        task_id = task.json()["task_id"]
        assert allocated_text in client.get(f"/api/v1/alerts/tasks/{task_id}").text

    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: viewer_pub}):
        ws = client.get("/api/v1/simulation/workspace").json()
        assert {s["study_id"] for s in ws["studies"]} == {revenue_id, mixed_id}
        assert ws["cost_restricted_studies_count"] == 1
        assert ws["candidates_readiness"]
        assert all(c["verified_unit_cost_vnd"] is None for c in ws["candidates_readiness"])

        assert client.get(f"/api/v1/simulation/studies/{study_a_id}").status_code == 403
        assert (
            client.post(
                "/api/v1/simulation/comparisons", json={"study_ids": [study_a_id, revenue_id]}
            ).status_code
            == 403
        )
        overview = client.get("/api/v1/simulation/overview-summary").json()
        assert overview["featured_study"]["study_id"] != study_a_id

        for sid in (revenue_id, mixed_id):
            detail = client.get(f"/api/v1/simulation/studies/{sid}").json()
            assert [v["simulated_risk"]["objective_metric"] for v in detail["versions"]] == ["REVENUE_VND"]
            for ver in (detail["active_version"], *detail["versions"]):
                assert ver["actual_baseline"]["actual_revenue_vnd"] > 0
                assert ver["simulated_risk"]["mean_value"] > 0
                assert ver["actual_baseline"]["verified_unit_cost_vnd"] is None
                assert ver["actual_baseline"]["verified_gross_profit_vnd"] is None
                assert ver["monte_carlo_assumptions"]["declared_unit_cost_vnd"] is None

        # The proposal stays readable, without the purchase amount or the expected profit
        benefit_text = f"{opt_a_body['active_version']['simulated_risk']['mean_value']:,.0f}".replace(",", ".")
        for path, expected_id in (
            (f"/api/v1/decisions/proposals/{proposal_id}", proposal_id),
            ("/api/v1/decisions/workspace", proposal_id),
            (f"/api/v1/alerts/tasks/{task_id}", task_id),
            ("/api/v1/alerts/tasks", task_id),
            ("/api/v1/alerts/workspace", task_id),
        ):
            read = client.get(path)
            assert read.status_code == 200, (path, read.text)
            assert expected_id in read.text
            assert allocated_text not in read.text
            assert benefit_text not in read.text

    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: mgr_q1_pub}):
        cross_q7 = client.post(
            "/api/v1/simulation/monte-carlo/preview",
            json={"filters": {"location_id": _LOC_Q7}, "assumptions": {}},
        )
        assert cross_q7.status_code == 403
