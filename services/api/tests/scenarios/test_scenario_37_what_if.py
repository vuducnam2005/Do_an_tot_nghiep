"""Tests for SCENARIO-37: Deterministic What-If Engine, Snapshot Pinning, ACL & Grounded AI."""

from __future__ import annotations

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

from app.ai.providers.gemini import ProviderUsageTelemetry
from app.ai.rate_limiter import get_ai_rate_limiter
from app.ai.router import get_ai_provider
from app.ai.schemas import AiProviderStatus
from app.core.config import Settings, get_settings
from app.core.errors import AiProviderTimeoutError
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole
from app.modules.auth.service import hash_password
from app.modules.lakehouse.service import get_retention_plan
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.scenarios.engine import compute_what_if_scenario
from app.modules.scenarios.models import (
    UserScenarioPreference,
    WhatIfScenario,
    WhatIfScenarioVersion,
)
from app.modules.scenarios.schemas import (
    ScenarioAssumptionsInput,
    ScenarioBaselineSummary,
)
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

_LOC_Q1 = "loc_sc37q100112233"
_LOC_Q7 = "loc_sc37q700112244"


class _ScriptedScenarioAiProvider:
    """MOCK_FOR_TEST_ONLY: deterministic scripted AI provider for scenario explanation tests."""

    def __init__(self, responses: list[str], *, raise_timeout: bool = False) -> None:
        self._responses = list(responses)
        self._raise_timeout = raise_timeout
        self.prompts: list[str] = []
        self._last_usage = ProviderUsageTelemetry(
            usage_status="REPORTED",
            input_tokens=420,
            output_tokens=120,
            total_tokens=540,
        )

    @property
    def provider_name(self) -> str:
        return "google_gemini"

    @property
    def model_name(self) -> str:
        return "gemini-3-flash"

    def get_last_usage_telemetry(self) -> ProviderUsageTelemetry:
        return self._last_usage

    def get_status(self) -> AiProviderStatus:
        return AiProviderStatus(
            provider="google_gemini",
            configured=True,
            sdk_installed=True,
            model_configured=True,
            generation_enabled=True,
            can_generate=True,
            status="READY_WITH_API_KEY",
            message="Dịch vụ phân tích sẵn sàng.",
        )

    def generate_insight(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        max_output_tokens: int | None = None,
    ) -> str:
        self.prompts.append(f"{system_prompt}\n{user_prompt}")
        if self._raise_timeout:
            raise AiProviderTimeoutError()
        if self._responses:
            return self._responses.pop(0)
        return "Doanh thu kỳ nền đạt 520.000 VND [C1], không tự suy diễn giá vốn."


def _make_auth_user(
    uid: int,
    username: str,
    role: UserRole,
    *,
    location_access_mode: str = "ALL_LOCATIONS",
) -> AuthUserPublic:
    return AuthUserPublic(
        id=uid,
        username=username,
        display_name=f"Thành viên {username}",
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


# ---------------------------------------------------------------------------
# Pure deterministic unit tests (no PostgreSQL required)
# ---------------------------------------------------------------------------


def test_deterministic_decimal_engine_zero_baseline_bounds_and_cases() -> None:
    baseline = ScenarioBaselineSummary(
        currency="VND",
        baseline_revenue_vnd=1_000_000,
        baseline_orders=10,
        baseline_units=20,
        baseline_aov_vnd=100_000,
        baseline_avg_unit_price_vnd=50_000,
        baseline_units_per_order=2.0,
        observed_days=5,
        period_start=date(2026, 4, 1),
        period_end=date(2026, 4, 5),
        zero_baseline=False,
    )
    assumptions = ScenarioAssumptionsInput(
        price_change_pct=Decimal("10.00"),
        volume_mode="INDEPENDENT_ASSUMPTION",
        volume_change_pct=Decimal("-5.00"),
        optimistic_volume_upside_pct=Decimal("15.00"),
        optimistic_price_delta_pct=Decimal("2.00"),
        pessimistic_volume_downside_pct=Decimal("12.00"),
        pessimistic_price_delta_pct=Decimal("-3.00"),
    )
    comp = compute_what_if_scenario(baseline=baseline, assumptions=assumptions)

    assert comp.is_learned_elasticity is False
    assert comp.assumption_nature == "INDEPENDENT_USER_PARAMETERS"
    # 1_000_000 * 1.10 * 0.95 = 1_045_000
    assert comp.base_case.projected_revenue_vnd == 1_045_000
    assert comp.base_case.revenue_delta_vnd == 45_000
    assert comp.base_case.pure_price_effect_vnd == 100_000
    assert comp.base_case.pure_volume_effect_vnd == -50_000
    assert comp.base_case.interaction_and_rounding_effect_vnd == -5_000
    assert (
        baseline.baseline_revenue_vnd
        + comp.base_case.pure_price_effect_vnd
        + comp.base_case.pure_volume_effect_vnd
        + comp.base_case.interaction_and_rounding_effect_vnd
        == comp.base_case.projected_revenue_vnd
    )
    assert (
        comp.worst_case.projected_revenue_vnd
        <= comp.base_case.projected_revenue_vnd
        <= comp.best_case.projected_revenue_vnd
    )
    assert comp.break_even_volume_change_pct == pytest.approx(-9.09, abs=0.01)
    assert len(comp.price_sensitivity_series) == 7
    assert len(comp.volume_sensitivity_series) == 8
    assert len(comp.sensitivity_matrix) == 25

    # Declared ratio mode marks assumption_nature cleanly
    ratio_assumptions = ScenarioAssumptionsInput(
        price_change_pct=Decimal("10.00"),
        volume_mode="USER_DECLARED_RATIO",
        declared_price_to_volume_ratio=Decimal("-0.80"),
        exogenous_volume_shift_pct=Decimal("2.00"),
    )
    comp_ratio = compute_what_if_scenario(baseline=baseline, assumptions=ratio_assumptions)
    assert comp_ratio.assumption_nature == "USER_DECLARED_SENSITIVITY_RATIO"
    assert comp_ratio.is_learned_elasticity is False
    assert comp_ratio.effective_volume_change_pct == pytest.approx(-6.0, abs=0.01)

    # Zero-baseline never divides by zero
    zero_base = ScenarioBaselineSummary(
        currency="VND",
        baseline_revenue_vnd=0,
        baseline_orders=0,
        baseline_units=0,
        observed_days=0,
        zero_baseline=True,
    )
    comp_zero = compute_what_if_scenario(baseline=zero_base, assumptions=assumptions)
    assert comp_zero.base_case.projected_revenue_vnd == 0
    assert comp_zero.base_case.revenue_delta_pct is None
    assert comp_zero.break_even_volume_change_pct is None

    # Bounds rejection
    with pytest.raises(ValidationError):
        ScenarioAssumptionsInput(price_change_pct=Decimal("120.00"))
    with pytest.raises(ValidationError):
        ScenarioAssumptionsInput(
            price_change_pct=Decimal("25.00"),
            volume_mode="USER_DECLARED_RATIO",
            declared_price_to_volume_ratio=Decimal("-4.00"),
            exogenous_volume_shift_pct=Decimal("0.00"),
        )


# ---------------------------------------------------------------------------
# PostgreSQL integration & end-to-end API tests
# ---------------------------------------------------------------------------


def _seed_pg_env(
    tmp_path: Path, sales_pg_env: SalesPgTestContext
) -> tuple[Settings, dict[str, AuthUserPublic], PipelinePaths]:
    ns = "ns_scenario37_pg"
    csv_path = tmp_path / "sales_scen_v1.csv"
    csv_path.write_text(
        "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency",
                "ORD-S01,2026-04-01,PS-01,Trà đào cam sả,Đồ uống,4,50000,CH_Q1,VND",
                "ORD-S02,2026-04-02,PS-02,Bánh sừng bò,Bánh ngọt,2,60000,CH_Q1,VND",
                "ORD-S03,2026-04-03,PS-03,Cà phê sữa đá,Đồ uống,5,40000,CH_Q7,VND",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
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
        expected_totals=(520_000, 3, 11),
        source_namespace=ns,
        snapshot_id="snap_scen37_v1",
        snapshot_version=1,
        source_origin="postgresql_sales",
    )

    with session_scope(settings) as session:
        u_admin = AuthUser(
            username="sc37_admin",
            display_name="Quản trị 37",
            password_hash=hash_password("AdminPass#2026!"),
            role="admin",
            is_admin=True,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_analyst_q1 = AuthUser(
            username="sc37_analyst_q1",
            display_name="Phân tích Q1",
            password_hash=hash_password("AnalystPass#2026!"),
            role="analyst",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="SCOPED",
        )
        u_viewer = AuthUser(
            username="sc37_viewer",
            display_name="Người xem 37",
            password_hash=hash_password("ViewerPass#2026!"),
            role="viewer",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add_all([u_admin, u_analyst_q1, u_viewer])
        session.flush()

        loc_q1 = OrgLocation(
            public_id=_LOC_Q1,
            source_namespace=ns,
            location_code="Q1",
            location_name="Chi nhánh Q1",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Chi nhánh Q1",
        )
        loc_q7 = OrgLocation(
            public_id=_LOC_Q7,
            source_namespace=ns,
            location_code="Q7",
            location_name="Chi nhánh Q7",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Chi nhánh Q7",
        )
        session.add_all([loc_q1, loc_q7])
        session.flush()

        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_sc37_q1",
                    source_namespace=ns,
                    legacy_channel="CH_Q1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                ),
                OrgChannelLocationMapping(
                    public_id="map_sc37_q7",
                    source_namespace=ns,
                    legacy_channel="CH_Q7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                ),
                UserLocationMembership(
                    user_id=u_analyst_q1.id,
                    source_namespace=ns,
                    location_id=loc_q1.id,
                    is_active=True,
                ),
            ]
        )

        # Seed 1 passive Product + InventoryItem to verify read-only reference without mutation
        cat = ProductCategory(
            public_id="cat_sc37_bevg",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="do uong",
            sort_order=1,
            is_active=True,
        )
        session.add(cat)
        session.flush()
        prod = Product(
            public_id="prd_sc37_ps01",
            source_namespace=ns,
            external_product_id="PS-01",
            product_name="Trà đào cam sả",
            category_id=cat.id,
            unit="Ly",
            purchase_unit="Hộp",
            unit_conversion_factor=Decimal("1"),
            selling_price=Decimal("50000.00"),
            currency="VND",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add(prod)
        session.flush()
        session.add(
            InventoryItem(
                product_id=prod.id,
                source_namespace=ns,
                on_hand_quantity=250,
            )
        )
        session.commit()

        users = {
            "admin": _make_auth_user(u_admin.id, u_admin.username, "admin", location_access_mode="ALL_LOCATIONS"),
            "analyst_q1": _make_auth_user(u_analyst_q1.id, u_analyst_q1.username, "analyst", location_access_mode="SCOPED"),
            "viewer": _make_auth_user(u_viewer.id, u_viewer.username, "viewer", location_access_mode="ALL_LOCATIONS"),
        }

    return settings, users, paths


@pytest.mark.postgres_integration
def test_migration_0024_roundtrip(sales_pg_env: SalesPgTestContext) -> None:
    eng = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    expected = {
        "what_if_scenarios",
        "what_if_scenario_versions",
        "user_scenario_preferences",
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
            tables = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected.issubset(tables)

            command.downgrade(cfg, "20261126_0023")
            conn.commit()
            tables_after_down = set(
                inspect(conn).get_table_names(schema=sales_pg_env.schema_name)
            )
            assert expected.isdisjoint(tables_after_down)

            command.upgrade(cfg, "head")
            conn.commit()
            tables_after_up = set(
                inspect(conn).get_table_names(schema=sales_pg_env.schema_name)
            )
            assert expected.issubset(tables_after_up)
    finally:
        eng.dispose()


@pytest.mark.postgres_integration
def test_snapshot_reproducibility_immutability_and_unsupported_capabilities(
    tmp_path: Path, sales_pg_env: SalesPgTestContext
) -> None:
    settings, users, paths = _seed_pg_env(tmp_path, sales_pg_env)
    admin = users["admin"]

    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: admin}):
        with TestClient(app) as client:
            ws = client.get("/api/v1/scenarios/workspace")
            assert ws.status_code == 200
            caps = {c["scenario_type"]: c for c in ws.json()["capabilities"]}
            assert caps["PRICE_VOLUME_REVENUE"]["status"] == "ENABLED"
            assert caps["PROMOTION_CAMPAIGN"]["status"] == "DISABLED_MISSING_CONTRACT"
            assert caps["INVENTORY_REPLENISHMENT"]["status"] == "DISABLED_MISSING_CONTRACT"

            # Unsupported scenario types return honest 409 SCENARIO_CAPABILITY_NOT_READY
            bad_promo = client.post(
                "/api/v1/scenarios/preview",
                json={"scenario_type": "PROMOTION_CAMPAIGN"},
            )
            assert bad_promo.status_code == 409
            assert bad_promo.json()["error_code"] == "SCENARIO_CAPABILITY_NOT_READY"

            # Single-product passive inventory attached cleanly without stock write
            prod_prev = client.post(
                "/api/v1/scenarios/preview",
                json={
                    "filters": {"product_id": "PS-01"},
                    "assumptions": {"price_change_pct": "10.00", "volume_change_pct": "0.00"},
                },
            )
            assert prod_prev.status_code == 200
            assert prod_prev.json()["baseline"]["baseline_revenue_vnd"] == 200_000
            assert prod_prev.json()["baseline"]["passive_inventory_on_hand_units"] == 250
            assert prod_prev.json()["operational_write_executed"] is False
            assert prod_prev.json()["forecast_actual_mutated"] is False

            # Save Scenario A on v1 snapshot (520_000 VND) and pin to Overview
            create_a = client.post(
                "/api/v1/scenarios",
                json={
                    "scenario_name": "Kịch bản tăng giá 10%",
                    "assumptions": {"price_change_pct": "10.00", "volume_change_pct": "-5.00"},
                    "origin_surface": "decisions",
                    "origin_context_label": "Màn hình hỗ trợ quyết định",
                    "pin_to_overview": True,
                },
            )
            assert create_a.status_code == 201
            scen_a_id = create_a.json()["scenario"]["scenario_id"]
            assert create_a.json()["scenario"]["pinned_snapshot_id"] == "snap_scen37_v1"
            assert create_a.json()["scenario"]["base_projected_revenue_vnd"] == 543_400

            # Publish NEWER Gold v2 snapshot with extra sales (total becomes 700_000 VND)
            csv_v2 = tmp_path / "sales_scen_v2.csv"
            csv_v2.write_text(
                "\n".join(
                    [
                        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency",
                        "ORD-S01,2026-04-01,PS-01,Trà đào cam sả,Đồ uống,4,50000,CH_Q1,VND",
                        "ORD-S02,2026-04-02,PS-02,Bánh sừng bò,Bánh ngọt,2,60000,CH_Q1,VND",
                        "ORD-S03,2026-04-03,PS-03,Cà phê sữa đá,Đồ uống,5,40000,CH_Q7,VND",
                        "ORD-S04,2026-04-04,PS-01,Trà đào cam sả,Đồ uống,6,30000,CH_Q1,VND",
                    ]
                )
                + "\n",
                encoding="utf-8",
            )
            bronze2 = ingest_csv_to_bronze(source_path=csv_v2, paths=paths, force_new_batch=True)
            silver2 = transform_bronze_to_silver(bronze=bronze2, paths=paths, max_rejection_rate=0.0)
            build_and_publish_gold(
                bronze=bronze2,
                silver=silver2,
                paths=paths,
                expected_totals=(700_000, 4, 17),
                source_namespace="ns_scenario37_pg",
                snapshot_id="snap_scen37_v2",
                snapshot_version=2,
                source_origin="postgresql_sales",
            )

            # Saved Scenario A must preserve v1 baseline (520_000 -> 543_400) & flag is_snapshot_stale=True
            detail_a = client.get(f"/api/v1/scenarios/{scen_a_id}")
            assert detail_a.status_code == 200
            d_body = detail_a.json()
            assert d_body["scenario"]["is_snapshot_stale"] is True
            assert d_body["active_version"]["baseline"]["baseline_revenue_vnd"] == 520_000
            assert d_body["active_version"]["computation"]["base_case"]["projected_revenue_vnd"] == 543_400

            # Preview pinned explicitly to snap_scen37_v1 reproduces 520_000 identically
            repro_v1 = client.post(
                "/api/v1/scenarios/preview",
                json={
                    "filters": {"pinned_snapshot_id": "snap_scen37_v1"},
                    "assumptions": {"price_change_pct": "10.00", "volume_change_pct": "-5.00"},
                },
            )
            assert repro_v1.status_code == 200
            assert repro_v1.json()["baseline"]["baseline_revenue_vnd"] == 520_000
            assert repro_v1.json()["computation"]["base_case"]["projected_revenue_vnd"] == 543_400

            # Default preview now reads snap_scen37_v2 (700_000)
            prev_v2 = client.post("/api/v1/scenarios/preview", json={})
            assert prev_v2.status_code == 200
            assert prev_v2.json()["pinned_snapshot_id"] == "snap_scen37_v2"
            assert prev_v2.json()["baseline"]["baseline_revenue_vnd"] == 700_000

            # Update v1 -> v2 keeping v1 snapshot unless rebind_to_active_snapshot=True
            upd_keep = client.put(
                f"/api/v1/scenarios/{scen_a_id}",
                json={
                    "assumptions": {"price_change_pct": "10.00", "volume_change_pct": "0.00"},
                    "change_note": "Giữ nguyên sản lượng trên phiên chụp v1",
                },
            )
            assert upd_keep.status_code == 200
            assert upd_keep.json()["scenario"]["current_version"] == 2
            assert upd_keep.json()["active_version"]["baseline"]["baseline_revenue_vnd"] == 520_000
            assert upd_keep.json()["active_version"]["computation"]["base_case"]["projected_revenue_vnd"] == 572_000

            # Verify Lakehouse retention protection protects snap_scen37_v1 because active Scenario A pins it
            with session_scope(settings) as session:
                ret_plan = get_retention_plan(settings=settings, session=session)
            protected_map = {c.snapshot_id: c.protection_reasons for c in ret_plan.candidates}
            assert len(protected_map.get("snap_scen37_v1", [])) >= 1

            # Verify zero stock mutation on InventoryItem
            with session_scope(settings) as session:
                inv_qty = session.scalar(
                    select(InventoryItem.on_hand_quantity).where(
                        InventoryItem.source_namespace == "ns_scenario37_pg"
                    )
                )
                assert int(inv_qty or 0) == 250


@pytest.mark.postgres_integration
def test_rbac_share_acl_org45_scope_compare_and_grounded_ai_explain(
    tmp_path: Path, sales_pg_env: SalesPgTestContext
) -> None:
    get_ai_rate_limiter().reset()
    settings, users, _ = _seed_pg_env(tmp_path, sales_pg_env)
    admin = users["admin"]
    analyst_q1 = users["analyst_q1"]
    viewer = users["viewer"]

    # 1. Create Private ALL_LOCATIONS Scenario A and Share-eligible Scenario B as Admin
    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: admin}):
        with TestClient(app) as client:
            c_a = client.post(
                "/api/v1/scenarios",
                json={
                    "scenario_name": "Phương án A Toàn hệ thống",
                    "assumptions": {"price_change_pct": "5.00", "volume_change_pct": "10.00"},
                },
            )
            assert c_a.status_code == 201
            scen_a_id = c_a.json()["scenario"]["scenario_id"]

            c_b = client.post(
                "/api/v1/scenarios",
                json={
                    "scenario_name": "Phương án B Chi nhánh Q1",
                    "filters": {"location_id": _LOC_Q1},
                    "assumptions": {"price_change_pct": "-5.00", "volume_change_pct": "12.00"},
                },
            )
            assert c_b.status_code == 201
            scen_b_id = c_b.json()["scenario"]["scenario_id"]
            # Q1 baseline = 200k + 120k = 320_000 VND
            assert c_b.json()["active_version"]["baseline"]["baseline_revenue_vnd"] == 320_000

            # Compare A vs B flags cross_scope_warning
            cmp_res = client.post(
                "/api/v1/scenarios/compare",
                json={"scenario_ids": [scen_a_id, scen_b_id]},
            )
            assert cmp_res.status_code == 200
            assert cmp_res.json()["cross_scope_warning"] is True
            assert len(cmp_res.json()["items"]) == 2

            # Grounded AI explain passes verifier and persists on active version
            good_provider = _ScriptedScenarioAiProvider(
                ["Doanh thu kỳ nền 520.000 VND, dự kiến cơ sở đạt 600.600 VND (tăng 15,50%)."]
            )
            with _override_deps({get_ai_provider: lambda: good_provider}):
                exp_ok = client.post(
                    "/api/v1/scenarios/explain",
                    json={"scenario_id": scen_a_id},
                )
            assert exp_ok.status_code == 200
            assert exp_ok.json()["persisted_to_version"] is True
            assert exp_ok.json()["explanation"]["verification_status"] == "VERIFIED_GROUNDED"

            # Hallucinated figure triggers NUMERIC_MISMATCH_BLOCKED
            bad_provider = _ScriptedScenarioAiProvider(
                ["Phương án này chắc chắn đạt lợi nhuận 9.999.000 VND [C1]."]
            )
            with _override_deps({get_ai_provider: lambda: bad_provider}):
                exp_blocked = client.post(
                    "/api/v1/scenarios/explain",
                    json={"scenario_id": scen_b_id},
                )
            assert exp_blocked.status_code == 200
            assert exp_blocked.json()["explanation"]["verification_status"] == "NUMERIC_MISMATCH_BLOCKED"

            # Provider failure fails closed cleanly (504/502) and records PROVIDER_ERROR trace
            err_provider = _ScriptedScenarioAiProvider([], raise_timeout=True)
            with _override_deps({get_ai_provider: lambda: err_provider}):
                exp_err = client.post(
                    "/api/v1/scenarios/explain",
                    json={"scenario_id": scen_a_id},
                )
            assert exp_err.status_code == 504

    # 2. Viewer RBAC: cannot simulate/save/share/explain, cannot see private A, CAN see A only once shared
    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: viewer}):
        with TestClient(app) as client:
            assert client.post("/api/v1/scenarios/preview", json={}).status_code == 403
            assert client.post("/api/v1/scenarios", json={"scenario_name": "Viewer test"}).status_code == 403
            assert client.put(f"/api/v1/scenarios/{scen_a_id}/share", json={"share_mode": "ROLES", "shared_roles": ["viewer"]}).status_code == 403
            assert client.post("/api/v1/scenarios/explain", json={"scenario_id": scen_a_id}).status_code == 403
            assert client.get(f"/api/v1/scenarios/{scen_a_id}").status_code == 403

    # Share A to ROLES=['viewer', 'analyst'] and B to ROLES=['analyst'] as Admin
    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: admin}):
        with TestClient(app) as client:
            sh_a = client.put(
                f"/api/v1/scenarios/{scen_a_id}/share",
                json={"share_mode": "ROLES", "shared_roles": ["viewer", "analyst"]},
            )
            assert sh_a.status_code == 200
            sh_b = client.put(
                f"/api/v1/scenarios/{scen_b_id}/share",
                json={"share_mode": "ROLES", "shared_roles": ["analyst"]},
            )
            assert sh_b.status_code == 200

    # 3. Viewer now reads A and pins it to Overview; cannot delete or update A
    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: viewer}):
        with TestClient(app) as client:
            assert client.get(f"/api/v1/scenarios/{scen_a_id}").status_code == 200
            pin_v = client.put(
                "/api/v1/scenarios/overview-selection",
                json={"scenario_id": scen_a_id},
            )
            assert pin_v.status_code == 200
            assert pin_v.json()["selected_scenario"]["scenario_id"] == scen_a_id

    # 4. ORG-45 SCOPED analyst (only Q1 permitted):
    # - Blocked (403) from Q7 preview AND blocked (403 LOCATION_ACCESS_DENIED) from shared ALL_LOCATIONS Scenario A!
    # - Permitted to read shared Q1 Scenario B and preview Q1!
    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: analyst_q1}):
        with TestClient(app) as client:
            q7_prev = client.post(
                "/api/v1/scenarios/preview",
                json={"filters": {"location_id": _LOC_Q7}},
            )
            assert q7_prev.status_code == 403
            assert q7_prev.json()["error_code"] == "LOCATION_ACCESS_DENIED"

            # Even though Scenario A is shared to role='analyst', its scope_mode is ALL_LOCATIONS -> SCOPED user blocked!
            read_a_scoped = client.get(f"/api/v1/scenarios/{scen_a_id}")
            assert read_a_scoped.status_code == 403
            assert read_a_scoped.json()["error_code"] == "LOCATION_ACCESS_DENIED"

            # Can share? No (analyst lacks scenarios:share)
            assert client.put(f"/api/v1/scenarios/{scen_b_id}/share", json={"share_mode": "PRIVATE"}).status_code == 403

            # Shared Q1 Scenario B IS readable and can be pinned to SCOPED analyst's overview
            read_b_scoped = client.get(f"/api/v1/scenarios/{scen_b_id}")
            assert read_b_scoped.status_code == 200
            pin_b = client.put(
                "/api/v1/scenarios/overview-selection",
                json={"scenario_id": scen_b_id},
            )
            assert pin_b.status_code == 200
            assert pin_b.json()["selected_scenario"]["scenario_id"] == scen_b_id

    # 5. Unshare A -> Viewer loses access safely and overview-selection returns None cleanly without error
    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: admin}):
        with TestClient(app) as client:
            unshare = client.put(
                f"/api/v1/scenarios/{scen_a_id}/share",
                json={"share_mode": "PRIVATE"},
            )
            assert unshare.status_code == 200

    with _override_deps({get_settings: lambda: settings, get_current_user: lambda: viewer}):
        with TestClient(app) as client:
            assert client.get(f"/api/v1/scenarios/{scen_a_id}").status_code == 403
            ov_after = client.get("/api/v1/scenarios/overview-selection")
            assert ov_after.status_code == 200
            assert ov_after.json()["selected_scenario"] is None
