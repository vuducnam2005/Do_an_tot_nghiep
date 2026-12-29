"""V5-P5 test suite: Migration 0047, 6-pillar deterministic Business Health scoring, API RBAC/RLS, AI diagnosis, and Assistant tools."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
import json
import os
from pathlib import Path
import secrets
from types import SimpleNamespace

from alembic import command as alembic_command
from alembic.config import Config as AlembicConfig
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect as sa_inspect, pool, select, text
from sqlalchemy.orm import Session

from app.ai.conversational_schemas import AssistantScopeState
from app.ai.llmops_models import AiRequestTrace
from app.ai.providers.base import AiProvider
from app.ai.router import get_ai_provider
from app.ai.schemas import AiProviderStatus
from app.ai.tools import (
    AllowlistedToolExecutor,
    ToolExecutionBundle,
    plan_initial_tool_calls,
)
from app.core.config import get_settings
from app.db.session import normalize_postgres_dsn
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import ROLE_PERMISSIONS, AuthUserPublic
from app.modules.auth.service import hash_password
from app.modules.health import ready as health_ready
from app.modules.health import service as health_service
from app.modules.health.models import BusinessHealthSnapshot
from app.modules.health.scoring import (
    FORMULA_VERSION,
    PILLAR_WEIGHTS,
    HealthScoringInputs,
    compute_business_health_score,
)
from app.modules.inventory.models import StockBalance
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import (
    SalesImportBatch,
    SalesImportJob,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.worker import SalesImportWorker
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    sales_pg_env,  # noqa: F401
)


class _CountingMockAiProvider(AiProvider):
    """Deterministic test double counting every LLM invocation."""

    def __init__(self, *, response_factory) -> None:  # type: ignore[no-untyped-def]
        self._response_factory = response_factory
        self.calls: list[tuple[str, str]] = []

    @property
    def provider_name(self) -> str:
        return "mock_gemini"

    @property
    def model_name(self) -> str:
        return "mock-gemini-v5p5"

    @property
    def is_configured(self) -> bool:
        return True

    def get_status(self) -> AiProviderStatus:
        return AiProviderStatus(
            provider="mock_gemini",
            configured=True,
            sdk_installed=True,
            model_configured=True,
            generation_enabled=True,
            can_generate=True,
            status="READY_WITH_API_KEY",
            message="Sẵn sàng (Mock)",
        )

    def generate_insight(self, system_prompt: str, user_prompt: str) -> str:
        self.calls.append((system_prompt, user_prompt))
        return str(self._response_factory(system_prompt, user_prompt))


def _login_token(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    return str(resp.json()["access_token"])


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ---------------------------------------------------------------------------
# Unit tests: 6-pillar deterministic scoring (no DB needed)
# ---------------------------------------------------------------------------


def test_scoring_healthy_excellent_business() -> None:
    """Healthy retail business across all 6 pillars must score >= 85 (EXCELLENT)."""
    assert sum(PILLAR_WEIGHTS.values()) == 100.0
    out = compute_business_health_score(
        HealthScoringInputs(
            current_revenue=500_000_000,
            previous_revenue=430_000_000,
            revenue_growth_pct=16.28,
            daily_cv=0.14,
            target_progress_pct=104.0,
            gross_margin_pct=28.5,
            previous_gross_margin_pct=26.0,
            margin_delta_pp=2.5,
            loss_product_ratio_pct=0.0,
            low_margin_product_ratio_pct=2.0,
            loss_products_count=0,
            low_margin_products_count=1,
            cost_coverage_pct=100.0,
            total_tracked_stock_items=80,
            out_of_stock_count=0,
            low_stock_count=2,
            slow_moving_count=3,
            out_of_stock_ratio_pct=0.0,
            low_stock_ratio_pct=2.5,
            slow_moving_ratio_pct=3.75,
            top3_product_share_pct=16.0,
            top1_category_share_pct=28.0,
            top1_branch_share_pct=42.0,
            active_branch_count=3,
            open_high_alerts_count=0,
            recent_negative_anomalies_count=0,
            return_rate_pct=0.5,
            closing_completion_rate_pct=98.0,
            data_quality_score_pct=99.2,
            forecast_direction_pct=6.5,
            forecast_error_pct=8.4,
        )
    )
    assert out.overall_score >= 85.0
    assert out.health_grade == "EXCELLENT"
    assert len(out.pillars) == 6
    assert all(p.data_availability == "FULL" for p in out.pillars)
    assert not any(rf.severity == "HIGH" for rf in out.red_flags)
    assert len(out.strengths) >= 3


def test_scoring_medium_business() -> None:
    """Moderate business lands cleanly in GOOD or WATCH (50 <= score < 85)."""
    out = compute_business_health_score(
        HealthScoringInputs(
            current_revenue=220_000_000,
            previous_revenue=225_000_000,
            revenue_growth_pct=-2.22,
            daily_cv=0.38,
            target_progress_pct=82.0,
            gross_margin_pct=17.5,
            margin_delta_pp=-1.2,
            loss_product_ratio_pct=0.0,
            low_margin_product_ratio_pct=14.0,
            cost_coverage_pct=92.0,
            total_tracked_stock_items=50,
            out_of_stock_count=3,
            low_stock_count=8,
            slow_moving_count=10,
            out_of_stock_ratio_pct=6.0,
            low_stock_ratio_pct=16.0,
            slow_moving_ratio_pct=20.0,
            top3_product_share_pct=36.0,
            top1_category_share_pct=46.0,
            top1_branch_share_pct=58.0,
            active_branch_count=3,
            open_high_alerts_count=2,
            recent_negative_anomalies_count=1,
            return_rate_pct=3.5,
            data_quality_score_pct=91.0,
        )
    )
    assert 50.0 <= out.overall_score < 85.0
    assert out.health_grade in ("GOOD", "WATCH")


def test_scoring_critical_loss_business() -> None:
    """Declining, loss-making, stockout-heavy business must score < 50 (CRITICAL) with HIGH red flags."""
    out = compute_business_health_score(
        HealthScoringInputs(
            current_revenue=80_000_000,
            previous_revenue=140_000_000,
            revenue_growth_pct=-42.86,
            daily_cv=0.95,
            target_progress_pct=35.0,
            gross_margin_pct=-2.5,
            margin_delta_pp=-10.0,
            loss_product_ratio_pct=30.0,
            low_margin_product_ratio_pct=35.0,
            loss_products_count=12,
            low_margin_products_count=14,
            cost_coverage_pct=45.0,
            total_tracked_stock_items=40,
            out_of_stock_count=14,
            low_stock_count=15,
            slow_moving_count=25,
            out_of_stock_ratio_pct=35.0,
            low_stock_ratio_pct=37.5,
            slow_moving_ratio_pct=62.5,
            top3_product_share_pct=78.0,
            top1_category_share_pct=88.0,
            top1_branch_share_pct=92.0,
            active_branch_count=3,
            open_high_alerts_count=11,
            recent_negative_anomalies_count=6,
            return_rate_pct=16.0,
            closing_completion_rate_pct=10.0,
            data_quality_score_pct=62.0,
            forecast_direction_pct=-24.0,
            forecast_error_pct=48.0,
        )
    )
    assert out.overall_score < 50.0
    assert out.health_grade == "CRITICAL"
    high_flags = [rf for rf in out.red_flags if rf.severity == "HIGH"]
    assert len(high_flags) >= 3
    flag_ids = {rf.flag_id for rf in out.red_flags}
    assert "loss_products_detected" in flag_ids
    assert "high_out_of_stock" in flag_ids


def test_scoring_missing_optional_inputs_renormalizes_without_div_zero() -> None:
    """Missing business targets, missing cost_price, missing returns & forecast never divide by zero or unfairly penalize."""
    out = compute_business_health_score(
        HealthScoringInputs(
            current_revenue=100_000_000,
            revenue_growth_pct=12.0,
            daily_cv=0.18,
            target_progress_pct=None,
            gross_margin_pct=None,
            margin_delta_pp=None,
            loss_product_ratio_pct=None,
            low_margin_product_ratio_pct=None,
            cost_coverage_pct=None,
            total_tracked_stock_items=0,
            out_of_stock_ratio_pct=None,
            low_stock_ratio_pct=None,
            slow_moving_ratio_pct=None,
            top3_product_share_pct=20.0,
            top1_category_share_pct=30.0,
            top1_branch_share_pct=None,
            active_branch_count=1,
            open_high_alerts_count=0,
            recent_negative_anomalies_count=0,
            return_rate_pct=None,
            closing_completion_rate_pct=None,
            data_quality_score_pct=98.0,
            forecast_direction_pct=None,
            forecast_error_pct=None,
        ),
        is_single_branch=True,
    )
    assert 0.0 <= out.overall_score <= 100.0
    rev_pillar = next(p for p in out.pillars if p.pillar_key == "revenue_growth")
    # Renormalized across growth (+12% -> 93) and daily_cv (0.18 -> ~92), NOT dragged down by missing target!
    assert rev_pillar.score >= 88.0
    prof_pillar = next(p for p in out.pillars if p.pillar_key == "profitability_margin")
    assert prof_pillar.data_availability == "LIMITED"
    assert prof_pillar.score == 60.0

    # Restricted visibility redacts margin text
    out_restricted = compute_business_health_score(
        HealthScoringInputs(gross_margin_pct=25.0, cost_coverage_pct=100.0),
        cost_visibility="RESTRICTED",
    )
    prof_r = next(p for p in out_restricted.pillars if p.pillar_key == "profitability_margin")
    gm_m = next(m for m in prof_r.metrics if m.key == "gross_margin_pct")
    assert gm_m.raw_value is None
    # The score is worked out from the margin itself, so showing it would give the margin away
    assert gm_m.score is None and gm_m.available is False
    assert "Ẩn theo quyền" in gm_m.formatted_value


def test_tool_planner_routes_health_and_profit_questions() -> None:
    """plan_initial_tool_calls must route Vietnamese health and profitability questions to the new tools."""
    scope = AssistantScopeState()
    health_plan = plan_initial_tool_calls(
        question="Sức khỏe doanh nghiệp tháng này thế nào?",
        scope=scope,
        origin_surface="assistant",
    )
    assert any(p.tool_name == "analyze_business_health" for p in health_plan)

    profit_plan = plan_initial_tool_calls(
        question="Chi nhánh nào có biên lợi nhuận tốt nhất?",
        scope=scope,
        origin_surface="assistant",
    )
    assert any(p.tool_name == "query_profitability_overview" for p in profit_plan)


# ---------------------------------------------------------------------------
# Migration 0047 upgrade -> downgrade -> upgrade test
# ---------------------------------------------------------------------------


@pytest.mark.postgres_integration
def test_migration_0047_upgrade_downgrade_upgrade() -> None:
    """Verify migration 20261216_0047 upgrades, downgrades cleanly to 0046, and re-upgrades."""
    base_dsn = (
        os.getenv("TEST_DATABASE_URL", "").strip()
        or os.getenv("DATABASE_URL", "").strip()
    )
    if not base_dsn:
        pytest.skip("PostgreSQL DSN not configured.")

    norm_dsn = normalize_postgres_dsn(base_dsn)
    schema_name = f"mig0047_{secrets.token_hex(5)}"
    sep = "&" if "?" in norm_dsn else "?"
    scoped_dsn = f"{norm_dsn}{sep}options=-csearch_path%3D{schema_name}"

    admin_engine = create_engine(norm_dsn, poolclass=pool.NullPool, future=True)
    with admin_engine.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema_name}"'))

    try:
        api_root = Path(__file__).resolve().parents[1]
        cfg = AlembicConfig(str(api_root / "alembic.ini"))
        cfg.set_main_option("script_location", str(api_root / "migrations"))
        cfg.set_main_option("sqlalchemy.url", scoped_dsn.replace("%", "%%"))
        old_db_env = os.environ.get("DATABASE_URL")
        os.environ["DATABASE_URL"] = scoped_dsn
        try:
            alembic_command.upgrade(cfg, "20261216_0047")
            eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                insp = sa_inspect(eng)
                assert "business_health_snapshots" in insp.get_table_names(schema=schema_name)
                # Verify BUSINESS_HEALTH_AI is accepted by ai_request_traces constraint
                with Session(eng) as ses:
                    ses.execute(text(f'SET search_path TO "{schema_name}"'))
                    trace_row = AiRequestTrace(
                        public_id="trc_mig0047_test",
                        source_namespace="ns_test",
                        surface="BUSINESS_HEALTH_AI",
                        scrubbed_question_preview="check surface",
                        outcome_status="ANSWERED",
                        verification_status="VERIFIED_GROUNDED",
                        cache_hit=False,
                        provider_called=True,
                        latency_ms=120,
                        tool_calls_count=1,
                        citations_count=2,
                        usage_status="UNKNOWN",
                        cost_status="UNKNOWN_NO_PRICING_RATE",
                    )
                    ses.add(trace_row)
                    ses.flush()
                    ses.delete(trace_row)
                    ses.commit()
            finally:
                eng.dispose()

            # Downgrade cleanly back to 20261215_0046
            alembic_command.downgrade(cfg, "20261215_0046")
            eng2 = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                insp2 = sa_inspect(eng2)
                assert "business_health_snapshots" not in insp2.get_table_names(schema=schema_name)
            finally:
                eng2.dispose()

            # Re-upgrade cleanly to 20261216_0047
            alembic_command.upgrade(cfg, "20261216_0047")
            eng3 = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                insp3 = sa_inspect(eng3)
                assert "business_health_snapshots" in insp3.get_table_names(schema=schema_name)
            finally:
                eng3.dispose()
        finally:
            if old_db_env is None:
                os.environ.pop("DATABASE_URL", None)
            else:
                os.environ["DATABASE_URL"] = old_db_env
    finally:
        with admin_engine.begin() as conn:
            conn.execute(text(f'DROP SCHEMA IF EXISTS "{schema_name}" CASCADE'))
        admin_engine.dispose()


# ---------------------------------------------------------------------------
# Full PostgreSQL + Gold Parquet integration tests
# ---------------------------------------------------------------------------


@pytest.mark.postgres_integration
def test_business_health_overview_ai_diagnosis_and_tools_v5(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """End-to-end Gate 5: overview RBAC/RLS, snapshot persistence, AI diagnosis, and 2 Assistant tools."""
    ns = "student_retail_v2_1"
    test_settings = replace(
        sales_pg_env.settings,
        sales_default_namespace=ns,
        lakehouse_dir=tmp_path / "lake_v5p5",
        metadata_dir=tmp_path / "meta_v5p5",
        quality_dir=tmp_path / "quality_v5p5",
        analytics_source_mode="gold",
    )
    app.dependency_overrides[get_settings] = lambda: test_settings

    today = date.today()
    d_prev1 = today - timedelta(days=38)
    d_prev2 = today - timedelta(days=34)
    d_cur1 = today - timedelta(days=5)
    d_cur2 = today - timedelta(days=2)
    d_cur3 = today - timedelta(days=1)

    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))

            loc_a = OrgLocation(
                public_id="loc_v5p5_branch_a00001",
                source_namespace=ns,
                location_code="CH-ANBINH",
                location_name="Cửa hàng An Bình",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            loc_b = OrgLocation(
                public_id="loc_v5p5_branch_b00002",
                source_namespace=ns,
                location_code="CH-BINHMINH",
                location_name="Cửa hàng Bình Minh",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            s.add_all([loc_a, loc_b])
            s.flush()

            cat_bev = ProductCategory(
                source_namespace=ns,
                name="Đồ uống",
                normalized_name="do uong",
            )
            cat_snack = ProductCategory(
                source_namespace=ns,
                name="Bánh kẹo",
                normalized_name="banh keo",
            )
            s.add_all([cat_bev, cat_snack])
            s.flush()

            admin_user = AuthUser(
                username="v5p5_admin",
                display_name="Quản trị V5P5",
                password_hash=hash_password("AdminPass!123"),
                role="admin",
                is_admin=True,
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            bm_user = AuthUser(
                username="bm_anbinh_p5",
                display_name="Quản lý An Bình",
                password_hash=hash_password("BranchPass!123"),
                role="branch_manager",
                is_admin=False,
                is_active=True,
                must_change_password=False,
                location_access_mode="SCOPED",
            )
            viewer_user = AuthUser(
                username="viewer_p5",
                display_name="Người xem tổng quan",
                password_hash=hash_password("ViewerPass!123"),
                role="viewer",
                is_admin=False,
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            s.add_all([admin_user, bm_user, viewer_user])
            s.flush()

            # 3 products: healthy, thin margin, loss-making
            p1 = Product(
                public_id="prd_v5p5_0001",
                source_namespace=ns,
                external_product_id="SKU-H01",
                product_name="Trà xanh đóng chai",
                category_id=cat_bev.id,
                unit="Chai",
                selling_price=Decimal("20000"),
                cost_price=Decimal("12000"),
                currency="VND",
                reorder_point=10,
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            p2 = Product(
                public_id="prd_v5p5_0002",
                source_namespace=ns,
                external_product_id="SKU-H02",
                product_name="Bánh quy bơ hộp",
                category_id=cat_snack.id,
                unit="Hộp",
                selling_price=Decimal("50000"),
                cost_price=Decimal("45000"),  # 10% low margin
                currency="VND",
                reorder_point=10,
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            p3 = Product(
                public_id="prd_v5p5_0003",
                source_namespace=ns,
                external_product_id="SKU-H03",
                product_name="Kẹo xả tồn khuyến mãi",
                category_id=cat_snack.id,
                unit="Gói",
                selling_price=Decimal("15000"),
                cost_price=Decimal("18000"),  # LOSS
                currency="VND",
                reorder_point=10,
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            s.add_all([p1, p2, p3])
            s.flush()

            # Stock balances: Branch A healthy stock, Branch B has OOS & low stock
            s.add_all(
                [
                    StockBalance(
                        source_namespace=ns,
                        location_id=loc_a.id,
                        product_id=p1.id,
                        opening_quantity=100,
                        posted_movements_net=0,
                        on_hand_quantity=100,
                        reorder_level=10,
                    ),
                    StockBalance(
                        source_namespace=ns,
                        location_id=loc_a.id,
                        product_id=p2.id,
                        opening_quantity=80,
                        posted_movements_net=0,
                        on_hand_quantity=80,
                        reorder_level=10,
                    ),
                    StockBalance(
                        source_namespace=ns,
                        location_id=loc_a.id,
                        product_id=p3.id,
                        opening_quantity=40,
                        posted_movements_net=0,
                        on_hand_quantity=40,
                        reorder_level=10,
                    ),
                    StockBalance(
                        source_namespace=ns,
                        location_id=loc_b.id,
                        product_id=p1.id,
                        opening_quantity=0,
                        posted_movements_net=0,
                        on_hand_quantity=0,  # OOS!
                        reorder_level=10,
                    ),
                    StockBalance(
                        source_namespace=ns,
                        location_id=loc_b.id,
                        product_id=p2.id,
                        opening_quantity=3,
                        posted_movements_net=0,
                        on_hand_quantity=3,  # Low stock!
                        reorder_level=10,
                    ),
                    StockBalance(
                        source_namespace=ns,
                        location_id=loc_b.id,
                        product_id=p3.id,
                        opening_quantity=25,
                        posted_movements_net=0,
                        on_hand_quantity=25,
                        reorder_level=10,
                    ),
                ]
            )

            # Seed batch & sales orders across prior + current windows
            profile = resolve_sales_source_profile(test_settings, None)
            batch = SalesImportBatch(
                public_id="sib_v5p5_seed_0001",
                source_namespace=profile.source_namespace,
                source_profile=profile.profile_id,
                data_classification=profile.data_classification,
                currency=profile.currency,
                original_filename="v5p5_seed.csv",
                file_checksum_sha256="b" * 64,
                file_size_bytes=1024,
                raw_artifact_relpath="bronze/v5p5_seed.csv",
                import_status="COMMITTED",
                publish_status="PENDING",
                created_by_user_id=admin_user.id,
            )
            s.add(batch)
            s.flush()

            orders_spec = [
                # Prior window
                ("ORD-P1", d_prev1, loc_a, "CH-ANBINH", [(p1, 20, 20000, 12000)]),
                ("ORD-P2", d_prev2, loc_b, "CH-BINHMINH", [(p2, 10, 50000, 45000)]),
                # Current window: Branch A growing strongly with healthy margin
                ("ORD-C1", d_cur1, loc_a, "CH-ANBINH", [(p1, 25, 20000, 12000)]),
                ("ORD-C2", d_cur2, loc_a, "CH-ANBINH", [(p1, 15, 20000, 12000), (p2, 4, 50000, 45000)]),
                ("ORD-C3", d_cur3, loc_a, "CH-ANBINH", [(p1, 20, 20000, 12000)]),
                # Current window: Branch B declining & selling loss item
                ("ORD-C4", d_cur1, loc_b, "CH-BINHMINH", [(p2, 3, 50000, 45000)]),
                ("ORD-C5", d_cur2, loc_b, "CH-BINHMINH", [(p3, 10, 15000, 18000)]),
            ]
            for idx, (ocode, odt, loc_obj, ch_name, lines) in enumerate(orders_spec, start=1):
                ord_rev = sum(q * sp for _, q, sp, _ in lines)
                o = SalesOrder(
                    public_id=f"ord_v5p5_{idx:012x}",
                    source_namespace=ns,
                    external_order_id=ocode,
                    order_date=odt,
                    channel=ch_name,
                    location_id=loc_obj.id,
                    branch_attribution_basis="EXPLICIT_ORDER",
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    item_count=len(lines),
                    total_quantity=sum(q for _, q, _, _ in lines),
                    total_revenue=Decimal(ord_rev),
                    content_hash_sha256=f"{idx + 100:064x}",
                    import_batch_id=batch.id,
                )
                s.add(o)
                s.flush()
                for l_idx, (prod, qty, sp, cp) in enumerate(lines, start=1):
                    lrev = qty * sp
                    lcogs = qty * cp
                    s.add(
                        SalesOrderItem(
                            order_id=o.id,
                            product_id=prod.external_product_id,
                            product_name=prod.product_name,
                            category="Đồ uống" if prod.id == p1.id else "Bánh kẹo",
                            quantity=qty,
                            unit_price=Decimal(sp),
                            line_revenue=Decimal(lrev),
                            unit_cost_snapshot=Decimal(cp),
                            line_cogs=Decimal(lcogs),
                            line_gross_profit=Decimal(lrev - lcogs),
                            cost_basis_source="CATALOG_REFERENCE_COST",
                            source_row_number=idx * 10 + l_idx,
                        )
                    )

            s.add(
                UserLocationMembership(
                    source_namespace=ns,
                    user_id=bm_user.id,
                    location_id=loc_a.id,
                    is_active=True,
                    granted_by_user_id=admin_user.id,
                )
            )
            s.add(
                SalesImportJob(
                    public_id="sij_v5p5_pub_0001",
                    batch_id=batch.id,
                    job_type="PUBLISH_ONLY",
                    status="QUEUED",
                    checkpoint="DB_COMMITTED",
                )
            )
            s.commit()

        # Publish Gold snapshot
        worker = SalesImportWorker(lambda: test_settings)
        assert worker.run_once(test_settings) is True

        # Prepare mock AI provider that echoes strictly grounded facts from the prompt
        def _grounded_health_ai_factory(_sys: str, user_prompt: str) -> str:
            if "<GROUNDED_BUSINESS_HEALTH_JSON>" in user_prompt:
                body = user_prompt.split("<GROUNDED_BUSINESS_HEALTH_JSON>", 1)[1].split(
                    "</GROUNDED_BUSINESS_HEALTH_JSON>", 1
                )[0]
                ctx = json.loads(body)
                ov = ctx["overall"]
                p0 = ctx["pillars"][0]
                b_notes = [
                    f"{b['location_name']} đạt {b['overall_score']:.2f}/100 điểm ({b['health_grade_label_vi']}) với doanh thu {b['revenue']} [{b['cite_id']}]."
                    for b in ctx.get("branch_scorecard", [])[:2]
                ]
                return json.dumps(
                    {
                        "executive_diagnosis_vi": (
                            f"{ov['scope_label_vi']} đạt {ov['overall_score']:.2f}/100 điểm sức khỏe "
                            f"({ov['health_grade_label_vi']}) [{ov['cite_id']}]. Trụ cột {p0['label_vi']} "
                            f"đạt {p0['score']:.2f}/100 điểm [{p0['cite_id']}]."
                        ),
                        "root_causes": [
                            f"Trụ cột {p0['label_vi']} ghi nhận {p0['score']:.2f}/100 điểm [{p0['cite_id']}].",
                            f"Tổng số tín hiệu rủi ro ưu tiên hiện có là {ov['red_flags_count']} [{ov['cite_id']}].",
                        ],
                        "branch_comparison_notes": b_notes
                        or [f"Phạm vi đánh giá hiện tại là {ov['scope_label_vi']} [{ov['cite_id']}]."],
                        "action_plan_7d": [
                            "Rà soát ngay các mặt hàng bán lỗ và bổ sung tồn kho cho điểm bán bị thiếu hàng.",
                            "Kiểm tra kế hoạch điều chuyển hàng giữa các chi nhánh để giữ ổn định bán hàng.",
                        ],
                        "action_plan_30d": [
                            "Chuẩn hóa danh mục giá gốc và thiết lập mục tiêu doanh thu định kỳ cho từng chi nhánh.",
                            "Theo dõi điểm sức khỏe định kỳ theo tuần để cải thiện trụ cột yếu nhất.",
                        ],
                        "cited_ids": [ov["cite_id"], p0["cite_id"]],
                    },
                    ensure_ascii=False,
                )
            # Conversational assistant turn reply echoing real numeric evidence from executed tool facts
            if '"tool": "query_profitability_overview"' in user_prompt:
                return json.dumps(
                    {
                        "answer_text": (
                            "Tổng doanh thu đạt 2.600.000 ₫ [C1] với độ phủ dữ liệu giá vốn đạt 100,00% [C5]."
                        ),
                        "cited_ids": ["C1", "C5"],
                        "follow_up_suggestions": ["Xem chi tiết từng mặt hàng bán lỗ"],
                    },
                    ensure_ascii=False,
                )
            return json.dumps(
                {
                    "answer_text": (
                        "Cửa hàng An Bình đạt doanh thu 1.400.000 ₫ trong cửa sổ 30 ngày với 6 trụ cột đã đối chiếu [C8]."
                    ),
                    "cited_ids": ["C1", "C8"],
                    "follow_up_suggestions": ["So sánh chi tiết 6 trụ cột của từng chi nhánh"],
                },
                ensure_ascii=False,
            )

        mock_provider = _CountingMockAiProvider(response_factory=_grounded_health_ai_factory)
        app.dependency_overrides[get_ai_provider] = lambda: mock_provider

        with TestClient(app) as client:
            admin_tok = _login_token(client, "v5p5_admin", "AdminPass!123")
            bm_tok = _login_token(client, "bm_anbinh_p5", "BranchPass!123")
            viewer_tok = _login_token(client, "viewer_p5", "ViewerPass!123")

            # 1. Admin GET /overview -> 0 LLM calls, 6 pillars, full branch scorecard, snapshot persisted
            r_adm = client.get(
                "/api/v1/health-analytics/overview?window_days=30",
                headers=_hdr(admin_tok),
            )
            assert r_adm.status_code == 200, r_adm.text
            d_adm = r_adm.json()
            assert len(mock_provider.calls) == 0
            assert d_adm["formula_version"] == FORMULA_VERSION
            assert d_adm["scope_mode"] == "ALL_BRANCHES"
            assert d_adm["cost_visibility"] == "VISIBLE"
            assert len(d_adm["pillars"]) == 6
            assert sum(p["weight_pct"] for p in d_adm["pillars"]) == 100.0
            assert len(d_adm["branch_scorecard"]) == 2
            # Branch A should outscore Branch B (better growth, margin & stock)
            sc_map = {b["location_id"]: b for b in d_adm["branch_scorecard"]}
            assert sc_map["loc_v5p5_branch_a00001"]["overall_score"] > sc_map["loc_v5p5_branch_b00002"]["overall_score"]
            assert len(d_adm["history"]) >= 1

            # Idempotent snapshot upsert on repeat GET
            r_adm2 = client.get(
                "/api/v1/health-analytics/overview?window_days=30",
                headers=_hdr(admin_tok),
            )
            assert r_adm2.status_code == 200
            assert len(mock_provider.calls) == 0
            with Session(engine) as s:
                s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
                snaps = list(
                    s.scalars(
                        select(BusinessHealthSnapshot).where(
                            BusinessHealthSnapshot.source_namespace == ns,
                            BusinessHealthSnapshot.scope_key == "CHAIN",
                            BusinessHealthSnapshot.window_days == 30,
                        )
                    )
                )
                assert len(snaps) == 1
                as_of_date = snaps[0].as_of_date

            # Asked again it is not worked out again, until something it is made from changes
            worked_out: list[int] = []
            real_overview = health_ready.get_business_health_overview

            def counted_overview(*args: object, **kwargs: object) -> object:
                worked_out.append(1)
                return real_overview(*args, **kwargs)

            with monkeypatch.context() as patched:
                patched.setattr(health_ready, "get_business_health_overview", counted_overview)
                overview_url = "/api/v1/health-analytics/overview?window_days=30"
                assert client.get(overview_url, headers=_hdr(admin_tok)).json() == r_adm2.json()
                assert worked_out == []
                with Session(engine) as s:
                    s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
                    balance = s.scalar(select(StockBalance).where(StockBalance.source_namespace == ns).limit(1))
                    balance.updated_at = balance.updated_at + timedelta(seconds=5)
                    s.commit()
                assert client.get(overview_url, headers=_hdr(admin_tok)).status_code == 200
                assert worked_out == [1]
                # Another account never gets the answer kept for the whole chain
                own = client.get(overview_url, headers=_hdr(bm_tok)).json()
                assert len(worked_out) == 2
                assert {b["location_id"] for b in own["branch_scorecard"]} == {"loc_v5p5_branch_a00001"}

            # Two pages ask at once and the other one writes the first line of the day: both still get an answer
            def other_request_writes_first(size: int) -> str:
                with Session(engine) as other:
                    other.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
                    other.add(
                        BusinessHealthSnapshot(
                            public_id=f"bhs_{secrets.token_hex(size)}",
                            source_namespace=ns,
                            scope_key="CHAIN",
                            as_of_date=as_of_date,
                            window_days=7,
                            formula_version=FORMULA_VERSION,
                            overall_score=Decimal("50.00"),
                            health_grade="WATCH",
                            pillars_json="{}",
                            red_flags_count=0,
                            snapshot_id=snaps[0].snapshot_id,
                            computed_at=snaps[0].computed_at,
                        )
                    )
                    other.commit()
                return secrets.token_hex(size)

            with monkeypatch.context() as patched:
                patched.setattr(health_service, "secrets", SimpleNamespace(token_hex=other_request_writes_first))
                r_race = client.get("/api/v1/health-analytics/overview?window_days=7", headers=_hdr(admin_tok))
            assert r_race.status_code == 200, r_race.text
            assert len(r_race.json()["history"]) == 1

            # 2. Branch Manager GET /overview -> own branch only, 403 cross-branch
            r_bm = client.get(
                "/api/v1/health-analytics/overview?window_days=30",
                headers=_hdr(bm_tok),
            )
            assert r_bm.status_code == 200, r_bm.text
            d_bm = r_bm.json()
            assert d_bm["scope_mode"] == "SINGLE_BRANCH"
            assert d_bm["selected_location_id"] == "loc_v5p5_branch_a00001"
            assert len(d_bm["branch_scorecard"]) == 1
            assert d_bm["branch_scorecard"][0]["location_id"] == "loc_v5p5_branch_a00001"

            r_bm_cross = client.get(
                "/api/v1/health-analytics/overview?window_days=30&location_id=loc_v5p5_branch_b00002",
                headers=_hdr(bm_tok),
            )
            assert r_bm_cross.status_code == 403

            # 3. Viewer GET /overview -> cost_visibility == RESTRICTED
            r_view = client.get(
                "/api/v1/health-analytics/overview?window_days=30",
                headers=_hdr(viewer_tok),
            )
            assert r_view.status_code == 200, r_view.text
            d_view = r_view.json()
            assert d_view["cost_visibility"] == "RESTRICTED"
            assert all(b["gross_margin_pct"] is None for b in d_view["branch_scorecard"])
            assert len(mock_provider.calls) == 0

            # 4. Admin POST /ai-diagnosis -> VERIFIED_GROUNDED + trace surface BUSINESS_HEALTH_AI + cache hit
            r_ai1 = client.post(
                "/api/v1/health-analytics/ai-diagnosis",
                headers=_hdr(admin_tok),
                json={"window_days": 30},
            )
            assert r_ai1.status_code == 200, r_ai1.text
            d_ai1 = r_ai1.json()
            assert d_ai1["status"] == "OK"
            assert d_ai1["analysis_surface"] == "BUSINESS_HEALTH_AI"
            assert d_ai1["verification_status"] == "VERIFIED_GROUNDED"
            assert d_ai1["cached"] is False
            assert len(d_ai1["root_causes"]) >= 1
            assert len(d_ai1["action_plan_7d"]) >= 1
            assert len(d_ai1["action_plan_30d"]) >= 1
            assert len(d_ai1["citations"]) >= 1
            assert d_ai1["citations"][0]["source_tool"] == "analyze_business_health"
            assert len(mock_provider.calls) == 1

            with Session(engine) as s:
                s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
                traces = list(
                    s.scalars(
                        select(AiRequestTrace).where(
                            AiRequestTrace.surface == "BUSINESS_HEALTH_AI"
                        )
                    )
                )
                assert len(traces) >= 1

            # Second identical call -> cache hit (0 extra LLM calls)
            r_ai2 = client.post(
                "/api/v1/health-analytics/ai-diagnosis",
                headers=_hdr(admin_tok),
                json={"window_days": 30},
            )
            assert r_ai2.status_code == 200
            assert r_ai2.json()["cached"] is True
            assert len(mock_provider.calls) == 1

            # Out-of-ledger focus question -> ABSTAINED (0 extra LLM calls)
            r_ai_abs = client.post(
                "/api/v1/health-analytics/ai-diagnosis",
                headers=_hdr(admin_tok),
                json={
                    "window_days": 30,
                    "focus_question": "Cho biết lợi nhuận ròng sau thuế và chi phí mặt bằng?",
                },
            )
            assert r_ai_abs.status_code == 200
            assert r_ai_abs.json()["status"] == "ABSTAINED"
            assert r_ai_abs.json()["verification_status"] == "ABSTAINED_INSUFFICIENT_EVIDENCE"
            assert len(mock_provider.calls) == 1

            # Branch Manager cross-branch POST /ai-diagnosis -> 403 (0 extra LLM calls)
            r_ai_cross = client.post(
                "/api/v1/health-analytics/ai-diagnosis",
                headers=_hdr(bm_tok),
                json={"window_days": 30, "location_id": "loc_v5p5_branch_b00002"},
            )
            assert r_ai_cross.status_code == 403
            assert len(mock_provider.calls) == 1

            # 5. Direct Assistant Tool tests (analyze_business_health & query_profitability_overview)
            with Session(engine) as s:
                s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
                adm_row = s.scalar(select(AuthUser).where(AuthUser.username == "v5p5_admin"))
                bm_row = s.scalar(select(AuthUser).where(AuthUser.username == "bm_anbinh_p5"))
                vw_row = s.scalar(select(AuthUser).where(AuthUser.username == "viewer_p5"))
                assert adm_row and bm_row and vw_row

                def _to_pub(u: AuthUser) -> AuthUserPublic:
                    return AuthUserPublic(
                        id=u.id,
                        username=u.username,
                        display_name=u.display_name,
                        role=u.role,  # type: ignore[arg-type]
                        is_admin=u.is_admin,
                        is_active=u.is_active,
                        must_change_password=u.must_change_password,
                        location_access_mode=u.location_access_mode,  # type: ignore[arg-type]
                        permissions=list(ROLE_PERMISSIONS[u.role]),
                    )

                adm_pub, bm_pub, vw_pub = _to_pub(adm_row), _to_pub(bm_row), _to_pub(vw_row)

            # Admin succeeds on both new tools
            adm_exec = AllowlistedToolExecutor(settings=test_settings, current_user=adm_pub)
            b_adm = ToolExecutionBundle()
            a_health = adm_exec.execute_call(
                b_adm, tool_name="analyze_business_health", raw_arguments={"window_days": 30}
            )
            assert a_health.status == "SUCCEEDED"
            assert a_health.facts_emitted_count > 0

            a_prof = adm_exec.execute_call(
                b_adm, tool_name="query_profitability_overview", raw_arguments={}
            )
            assert a_prof.status == "SUCCEEDED"
            assert a_prof.facts_emitted_count > 0

            # Viewer lacks finance:view_cost -> ACCESS_DENIED on query_profitability_overview
            vw_exec = AllowlistedToolExecutor(settings=test_settings, current_user=vw_pub)
            b_vw = ToolExecutionBundle()
            a_vw_prof = vw_exec.execute_call(
                b_vw, tool_name="query_profitability_overview", raw_arguments={}
            )
            assert a_vw_prof.status == "ACCESS_DENIED"

            # Branch Manager blocked cross-branch on analyze_business_health
            bm_exec = AllowlistedToolExecutor(settings=test_settings, current_user=bm_pub)
            b_bm = ToolExecutionBundle()
            a_bm_cross = bm_exec.execute_call(
                b_bm,
                tool_name="analyze_business_health",
                raw_arguments={"window_days": 30, "location_id": "loc_v5p5_branch_b00002"},
            )
            assert a_bm_cross.status == "ACCESS_DENIED"

            # 6. End-to-end /api/v1/ai/chat using both new tools -> VERIFIED_GROUNDED
            c_resp = client.post(
                "/api/v1/ai/conversations",
                headers=_hdr(admin_tok),
                json={"title": "Kiểm thử sức khỏe & lợi nhuận"},
            )
            assert c_resp.status_code == 201, c_resp.text
            conv_id = c_resp.json()["conversation_id"]

            chat_health = client.post(
                "/api/v1/ai/chat",
                headers=_hdr(admin_tok),
                json={
                    "conversation_id": conv_id,
                    "question": "Sức khỏe doanh nghiệp 30 ngày qua thế nào?",
                    "origin_surface": "assistant",
                },
            )
            assert chat_health.status_code == 200, chat_health.text
            ch_h_json = chat_health.json()
            assert ch_h_json["assistant_message"]["verification_status"] == "VERIFIED_GROUNDED"
            assert any(
                t["tool_id"] == "analyze_business_health" and t["status"] == "SUCCEEDED"
                for t in ch_h_json["assistant_message"]["tool_calls"]
            )

            chat_prof = client.post(
                "/api/v1/ai/chat",
                headers=_hdr(admin_tok),
                json={
                    "conversation_id": conv_id,
                    "question": "Chi nhánh nào có biên lợi nhuận tốt nhất?",
                    "origin_surface": "assistant",
                },
            )
            assert chat_prof.status_code == 200, chat_prof.text
            ch_p_json = chat_prof.json()
            assert ch_p_json["assistant_message"]["verification_status"] == "VERIFIED_GROUNDED"
            assert any(
                t["tool_id"] == "query_profitability_overview" and t["status"] == "SUCCEEDED"
                for t in ch_p_json["assistant_message"]["tool_calls"]
            )
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
