"""Tests for DECISION-50: Governed Decision Proposals, Approvals, Tasks & Non-Causal Outcomes."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Iterator

from alembic import command
from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest
from sqlalchemy import create_engine, func, inspect, pool, select, text

from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.alerts.models import AlertOperationalTask
from app.modules.analytics.models import BusinessTarget
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.lakehouse.service import get_retention_plan
from app.modules.organization.models import (
    OrgBusinessCalendarDay,
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.recommendations.decision_schemas import (
    CreateDecisionProposalRequest,
    CreateProposalVersionRequest,
    EvaluateProposalOutcomeRequest,
)
from app.modules.recommendations.decision_service import compute_decision_ranking
from app.modules.recommendations.models import DecisionProposal
from app.modules.sales.models import SalesOrder
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

_LOC_Q1 = "loc_d50q1001122334"
_LOC_Q7 = "loc_d50q7001122334"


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


def _publish_gold_batch(
    csv_path: Path,
    *,
    paths: PipelinePaths,
    rows: list[str],
    expected_totals: tuple[int, int, int],
    source_namespace: str,
    snapshot_id: str,
    snapshot_version: int,
) -> None:
    csv_path.write_text(
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        + "\n".join(rows)
        + "\n",
        encoding="utf-8",
    )
    bronze = ingest_csv_to_bronze(source_path=csv_path, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        expected_totals=expected_totals,
        source_namespace=source_namespace,
        snapshot_id=snapshot_id,
        snapshot_version=snapshot_version,
        source_origin="postgresql_sales",
    )


def _seed_decision50_pg_env(
    tmp_path: Path, sales_pg_env: SalesPgTestContext
) -> tuple[Settings, PipelinePaths, str, str]:
    ns = "ns_decision50_pg"
    csv_v1 = tmp_path / "sales_d50_v1.csv"
    settings = Settings(
        api_env="development",
        data_source_path=csv_v1,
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

    # Window v1: 2026-04-01 .. 2026-04-07 (7 days)
    v1_rows = [
        "ORD-D01,2026-04-01,PS-01,Trà đào cam sả,Đồ uống,4,50000,CH_Q1,VND",
        "ORD-D02,2026-04-02,PS-01,Trà đào cam sả,Đồ uống,3,50000,CH_Q1,VND",
        "ORD-D03,2026-04-03,PS-02,Bánh sừng bò,Bánh ngọt,2,60000,CH_Q1,VND",
        "ORD-D04,2026-04-04,PS-01,Trà đào cam sả,Đồ uống,5,50000,CH_Q1,VND",
        "ORD-D05,2026-04-05,PS-03,Cà phê sữa đá,Đồ uống,4,40000,CH_Q7,VND",
        "ORD-D06,2026-04-06,PS-01,Trà đào cam sả,Đồ uống,3,50000,CH_Q1,VND",
        "ORD-D07,2026-04-07,PS-02,Bánh sừng bò,Bánh ngọt,2,60000,CH_Q7,VND",
    ]
    # Sum: 200k + 150k + 120k + 250k + 160k + 150k + 120k = 1_150_000, 7 orders, 23 units
    _publish_gold_batch(
        csv_v1,
        paths=paths,
        rows=v1_rows,
        expected_totals=(1_150_000, 7, 23),
        source_namespace=ns,
        snapshot_id="snap_d50_v1",
        snapshot_version=1,
    )

    with session_scope(settings) as session:
        u_admin = AuthUser(
            username="d50_admin",
            display_name="Quản trị 50",
            password_hash=hash_password("AdminPass#2026!"),
            role="admin",
            is_admin=True,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_manager = AuthUser(
            username="d50_manager",
            display_name="Quản lý 50",
            password_hash=hash_password("ManagerPass#2026!"),
            role="manager",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_analyst = AuthUser(
            username="d50_analyst",
            display_name="Phân tích toàn hệ thống",
            password_hash=hash_password("AnalystPass#2026!"),
            role="analyst",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_analyst_q1 = AuthUser(
            username="d50_analyst_q1",
            display_name="Phân tích Q1",
            password_hash=hash_password("AnalystQ1Pass#2026!"),
            role="analyst",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="SCOPED",
        )
        u_viewer = AuthUser(
            username="d50_viewer",
            display_name="Người xem 50",
            password_hash=hash_password("ViewerPass#2026!"),
            role="viewer",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add_all([u_admin, u_manager, u_analyst, u_analyst_q1, u_viewer])
        session.flush()

        loc_q1 = OrgLocation(
            public_id=_LOC_Q1,
            source_namespace=ns,
            location_code="Q1",
            location_name="Chi nhánh Quận 1",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Chi nhánh Quận 1",
        )
        loc_q7 = OrgLocation(
            public_id=_LOC_Q7,
            source_namespace=ns,
            location_code="Q7",
            location_name="Chi nhánh Quận 7",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Chi nhánh Quận 7",
        )
        session.add_all([loc_q1, loc_q7])
        session.flush()

        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_d50_q1",
                    source_namespace=ns,
                    legacy_channel="CH_Q1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                ),
                OrgChannelLocationMapping(
                    public_id="map_d50_q7",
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
                OrgBusinessCalendarDay(
                    public_id="cal_d50_closed",
                    source_namespace=ns,
                    location_id=None,
                    calendar_date=date(2026, 4, 10),
                    day_status="HOLIDAY",
                    label="Nghỉ lễ giữa kỳ theo dõi",
                ),
            ]
        )

        cat = ProductCategory(
            public_id="cat_d50_bevg",
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="do uong",
            sort_order=1,
            is_active=True,
        )
        session.add(cat)
        session.flush()
        prod = Product(
            public_id="prd_d50_ps01",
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
                on_hand_quantity=2,
            )
        )

        tgt = BusinessTarget(
            public_id="tgt_d50_apr2026",
            source_namespace=ns,
            title="Mục tiêu tháng 04/2026",
            period_type="MONTH",
            period_start=date(2026, 4, 1),
            period_end=date(2026, 4, 30),
            target_revenue_vnd=5_000_000,
            target_orders=120,
            status="ACTIVE",
            category=None,
            created_by_user_id=u_admin.id,
        )
        session.add(tgt)
        session.commit()

    return settings, paths, ns, "tgt_d50_apr2026"


# ---------------------------------------------------------------------------
# Unit Tests: Ranking Formula & Input Validation
# ---------------------------------------------------------------------------


def test_decision_ranking_formula_and_schema_validation() -> None:
    breakdown = compute_decision_ranking(
        proposal_type="PRICE_ADJUSTMENT",
        window_days=7,
        observed_days=7,
        baseline_revenue_vnd=500_000,
        alert_severity="CRITICAL",
        estimated_days_of_cover=2.0,
        scenario_delta_pct=12.0,
        target_revenue_vnd=1_000_000,
        unmapped_location_warning=False,
        has_scenario=True,
        has_target=True,
        has_alert=True,
        snapshot_present=True,
    )
    assert breakdown.formula_version == "decision-rank-v1.0"
    assert breakdown.is_probability_of_success is False
    assert breakdown.missing_cogs_margin_constraint is True
    assert breakdown.missing_supply_lead_time_constraint is True
    assert 0.0 <= breakdown.priority_score <= 100.0
    expected = round(
        0.45 * breakdown.impact_score
        + 0.35 * breakdown.urgency_score
        + 0.20 * breakdown.evidence_completeness_score
        - 0.50 * breakdown.risk_penalty,
        2,
    )
    assert breakdown.priority_score == pytest.approx(expected, abs=0.02)

    # Reject fabricated proposed_purchase_quantity on create/version
    with pytest.raises(ValidationError):
        CreateDecisionProposalRequest(
            title="Thử nghiệm đặt mua",
            proposal_type="STOCK_REPLENISHMENT_ADVISORY",
            action_summary_vi="Đề xuất đặt hàng",
            proposed_purchase_quantity=50,
        )
    with pytest.raises(ValidationError):
        CreateProposalVersionRequest(
            change_note="Cập nhật thêm số lượng",
            proposed_purchase_quantity=0,
        )

    # Reject overlapping before/after outcome evaluation windows
    with pytest.raises(ValidationError):
        EvaluateProposalOutcomeRequest(
            execution_status="EXECUTED_AS_PLANNED",
            adherence_pct=Decimal("90"),
            window_days=7,
            baseline_start_date=date(2026, 4, 1),
            baseline_end_date=date(2026, 4, 7),
            outcome_start_date=date(2026, 4, 7),
            outcome_end_date=date(2026, 4, 13),
        )


# ---------------------------------------------------------------------------
# PostgreSQL Integration: Migration Roundtrip
# ---------------------------------------------------------------------------


@pytest.mark.postgres_integration
def test_decision_50_migration_0025_roundtrip(sales_pg_env: SalesPgTestContext) -> None:
    eng = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    expected = {
        "decision_proposals",
        "decision_proposal_versions",
        "decision_audit_events",
        "decision_outcome_evaluations",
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

            command.downgrade(cfg, "20261126_0024")
            conn.commit()
            tables_after_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected.isdisjoint(tables_after_down)

            command.upgrade(cfg, "head")
            conn.commit()
            tables_after_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected.issubset(tables_after_up)
    finally:
        eng.dispose()


# ---------------------------------------------------------------------------
# PostgreSQL Integration: Full Governance, Stale Guard, Concurrency & Outcomes
# ---------------------------------------------------------------------------


@pytest.mark.postgres_integration
def test_decision_50_full_lifecycle_rbac_org_stale_concurrency_and_outcomes(
    tmp_path: Path, sales_pg_env: SalesPgTestContext
) -> None:
    assert "decisions:propose" in ROLE_PERMISSIONS["analyst"]
    assert "decisions:approve" not in ROLE_PERMISSIONS["analyst"]
    assert "decisions:approve" in ROLE_PERMISSIONS["manager"]
    assert "decisions:view" in ROLE_PERMISSIONS["viewer"]
    assert "decisions:propose" not in ROLE_PERMISSIONS["viewer"]

    settings, paths, ns, target_pub_id = _seed_decision50_pg_env(tmp_path, sales_pg_env)

    with _override_settings(settings):
        with TestClient(app) as client:
            admin_h = _login_headers(client, "d50_admin", "AdminPass#2026!")
            mgr_h = _login_headers(client, "d50_manager", "ManagerPass#2026!")
            analyst_h = _login_headers(client, "d50_analyst", "AnalystPass#2026!")
            analyst_q1_h = _login_headers(client, "d50_analyst_q1", "AnalystQ1Pass#2026!")
            viewer_h = _login_headers(client, "d50_viewer", "ViewerPass#2026!")

            # Seed an active What-If scenario via API to link with proposal
            scen_res = client.post(
                "/api/v1/scenarios",
                headers=analyst_h,
                json={
                    "scenario_name": "Kịch bản điều chỉnh giá đồ uống +6%",
                    "assumptions": {
                        "price_change_pct": "6.00",
                        "volume_mode": "INDEPENDENT_ASSUMPTION",
                        "volume_change_pct": "-2.00",
                    },
                    "origin_surface": "decisions",
                    "origin_context_label": "Tạo từ trung tâm quyết định",
                },
            )
            assert scen_res.status_code == 201, scen_res.text
            scen_pub_id = scen_res.json()["scenario"]["scenario_id"]

            # 1. ACK != APPROVED invariant: POST /api/v1/recommendations/reviews creates ZERO proposals
            ack_res = client.post(
                "/api/v1/recommendations/reviews",
                headers=mgr_h,
                json={
                    "target_key": "PRODUCT:PS-01",
                    "external_product_id": "PS-01",
                    "alert_type": "HIGH_DEMAND_LOW_STOCK",
                    "window_days": 7,
                    "as_of_date": "2026-04-07",
                    "note": "Đã kiểm tra rà soát cảnh báo tồn kho.",
                },
            )
            assert ack_res.status_code == 200, ack_res.text
            ws_after_ack = client.get("/api/v1/decisions/workspace", headers=analyst_h)
            assert ws_after_ack.status_code == 200
            assert ws_after_ack.json()["proposals"] == []

            # 2. Validation & RBAC guards on creation
            bad_qty = client.post(
                "/api/v1/decisions/proposals",
                headers=analyst_h,
                json={
                    "title": "Đặt bổ sung PS-01",
                    "proposal_type": "STOCK_REPLENISHMENT_ADVISORY",
                    "action_summary_vi": "Gửi phiếu dự kiến",
                    "proposed_purchase_quantity": 25,
                },
            )
            assert bad_qty.status_code == 422

            viewer_create = client.post(
                "/api/v1/decisions/proposals",
                headers=viewer_h,
                json={
                    "title": "Người xem thử tạo",
                    "proposal_type": "PRICE_ADJUSTMENT",
                    "action_summary_vi": "Thử nghiệm",
                },
            )
            assert viewer_create.status_code == 403

            # Single-branch scoped analyst omitting location_id is auto-scoped to their permitted branch (never ALL_LOCATIONS)
            scoped_auto = client.post(
                "/api/v1/decisions/proposals",
                headers=analyst_q1_h,
                json={
                    "title": "Q1 tạo nháp tự gắn chi nhánh",
                    "proposal_type": "PRICE_ADJUSTMENT",
                    "action_summary_vi": "Đề xuất tự gắn phạm vi Quận 1",
                    "submit_immediately": False,
                },
            )
            assert scoped_auto.status_code == 201, scoped_auto.text
            assert scoped_auto.json()["proposal"]["scope_mode"] == "SCOPED"
            assert scoped_auto.json()["proposal"]["location_id"] == _LOC_Q1

            scoped_q7 = client.post(
                "/api/v1/decisions/proposals",
                headers=analyst_q1_h,
                json={
                    "title": "Q1 thử tạo Q7",
                    "proposal_type": "PRICE_ADJUSTMENT",
                    "scope_filters": {"location_id": _LOC_Q7, "window_days": 7},
                    "action_summary_vi": "Đề xuất cho Q7",
                },
            )
            assert scoped_q7.status_code == 403

            # Analyst creates governed PRICE_ADJUSTMENT proposal pinned to snap_d50_v1
            create_res = client.post(
                "/api/v1/decisions/proposals",
                headers=analyst_h,
                json={
                    "title": "Điều chỉnh giá nhóm Đồ uống +6% tại Quận 1",
                    "summary": "Tăng nhẹ giá các món chủ lực có nhu cầu ổn định.",
                    "proposal_type": "PRICE_ADJUSTMENT",
                    "scope_filters": {"location_id": _LOC_Q1, "category": "Đồ uống", "window_days": 7},
                    "linked_scenario_id": scen_pub_id,
                    "linked_target_id": target_pub_id,
                    "action_summary_vi": "Cập nhật bảng giá nhóm Đồ uống chi nhánh Quận 1 và theo dõi 7 ngày.",
                    "action_steps_vi": [
                        "Rà soát bảng giá niêm yết tại quầy Quận 1",
                        "Cập nhật POS và theo dõi đơn hàng hàng ngày",
                    ],
                    "submit_immediately": True,
                },
            )
            assert create_res.status_code == 201, create_res.text
            detail = create_res.json()
            prop_id = detail["proposal"]["proposal_id"]
            assert detail["proposal"]["status"] == "PENDING_APPROVAL"
            assert detail["proposal"]["current_version"] == 1
            assert detail["proposal"]["pinned_snapshot_id"] == "snap_d50_v1"
            assert detail["proposal"]["is_evidence_stale"] is False
            assert detail["active_version"]["ranking_score"]["is_probability_of_success"] is False

            # Scoped Q1 analyst CAN view Q1 proposal, CANNOT approve; Analyst CANNOT approve
            assert client.get(f"/api/v1/decisions/proposals/{prop_id}", headers=analyst_q1_h).status_code == 200
            analyst_approve = client.post(
                f"/api/v1/decisions/proposals/{prop_id}/approve",
                headers=analyst_h,
                json={"expected_version": 1, "idempotency_key": "idem-analyst-fail"},
            )
            assert analyst_approve.status_code == 403

            # 3. Publish Gold v2 (adding 2026-04-08..2026-04-14 post-decision days) -> triggers STALE EVIDENCE on v1
            csv_v2 = tmp_path / "sales_d50_v2.csv"
            v2_rows = [
                "ORD-D01,2026-04-01,PS-01,Trà đào cam sả,Đồ uống,4,50000,CH_Q1,VND",
                "ORD-D02,2026-04-02,PS-01,Trà đào cam sả,Đồ uống,3,50000,CH_Q1,VND",
                "ORD-D03,2026-04-03,PS-02,Bánh sừng bò,Bánh ngọt,2,60000,CH_Q1,VND",
                "ORD-D04,2026-04-04,PS-01,Trà đào cam sả,Đồ uống,5,50000,CH_Q1,VND",
                "ORD-D05,2026-04-05,PS-03,Cà phê sữa đá,Đồ uống,4,40000,CH_Q7,VND",
                "ORD-D06,2026-04-06,PS-01,Trà đào cam sả,Đồ uống,3,50000,CH_Q1,VND",
                "ORD-D07,2026-04-07,PS-02,Bánh sừng bò,Bánh ngọt,2,60000,CH_Q7,VND",
                "ORD-D08,2026-04-08,PS-01,Trà đào cam sả,Đồ uống,6,53000,CH_Q1,VND",
                "ORD-D09,2026-04-09,PS-01,Trà đào cam sả,Đồ uống,5,53000,CH_Q1,VND",
                "ORD-D10,2026-04-11,PS-01,Trà đào cam sả,Đồ uống,4,53000,CH_Q1,VND",
                "ORD-D11,2026-04-12,PS-01,Trà đào cam sả,Đồ uống,5,53000,CH_Q1,VND",
                "ORD-D12,2026-04-13,PS-01,Trà đào cam sả,Đồ uống,4,53000,CH_Q1,VND",
                "ORD-D13,2026-04-14,PS-01,Trà đào cam sả,Đồ uống,4,53000,CH_Q1,VND",
            ]
            # Extra: 318k + 265k + 212k + 265k + 212k + 212k = 1_484_000 => 1_150_000 + 1_484_000 = 2_634_000; 13 orders; 51 units
            _publish_gold_batch(
                csv_v2,
                paths=paths,
                rows=v2_rows,
                expected_totals=(2_634_000, 13, 51),
                source_namespace=ns,
                snapshot_id="snap_d50_v2",
                snapshot_version=2,
            )

            # Check Lakehouse retention protects snap_d50_v1 while active proposal pins it
            with session_scope(settings) as s:
                plan = get_retention_plan(settings=settings, session=s)
                protected_map = {item.snapshot_id: item.protection_reasons for item in plan.candidates}
                assert len(protected_map.get("snap_d50_v1", [])) >= 1

            # Stale evidence check blocks approve until v2 rebinds snapshot
            stale_detail = client.get(f"/api/v1/decisions/proposals/{prop_id}", headers=mgr_h).json()
            assert stale_detail["proposal"]["is_evidence_stale"] is True
            stale_approve = client.post(
                f"/api/v1/decisions/proposals/{prop_id}/approve",
                headers=mgr_h,
                json={"expected_version": 1, "idempotency_key": "idem-stale-block"},
            )
            assert stale_approve.status_code == 409
            assert stale_approve.json()["error_code"] == "DECISION_EVIDENCE_STALE"

            # Refresh -> immutable v2
            v2_res = client.post(
                f"/api/v1/decisions/proposals/{prop_id}/versions",
                headers=analyst_h,
                json={
                    "rebind_to_active_snapshot": True,
                    "change_note": "Đồng bộ phiên dữ liệu mới nhất trước khi phê duyệt",
                },
            )
            assert v2_res.status_code == 200, v2_res.text
            v2_body = v2_res.json()
            assert v2_body["proposal"]["current_version"] == 2
            assert v2_body["proposal"]["pinned_snapshot_id"] == "snap_d50_v2"
            assert v2_body["proposal"]["is_evidence_stale"] is False
            assert len(v2_body["versions"]) == 2
            assert v2_body["versions"][1]["pinned_snapshot_id"] == "snap_d50_v1"

            # Mismatched expected_version -> 409 DECISION_VERSION_CONFLICT
            ver_conflict = client.post(
                f"/api/v1/decisions/proposals/{prop_id}/approve",
                headers=mgr_h,
                json={"expected_version": 1, "idempotency_key": "idem-wrong-ver"},
            )
            assert ver_conflict.status_code == 409
            assert ver_conflict.json()["error_code"] == "DECISION_VERSION_CONFLICT"

            # Assign scoped Q1 analyst -> allowed for Q1 proposal; test rejecting out-of-branch assignee on Q7 proposal later
            assign_res = client.post(
                f"/api/v1/decisions/proposals/{prop_id}/assign",
                headers=mgr_h,
                json={
                    "assignee_user_id": next(
                        u["user_id"]
                        for u in client.get("/api/v1/decisions/workspace", headers=mgr_h).json()["assignee_options"]
                        if u["username"] == "d50_analyst_q1"
                    ),
                    "due_date": "2026-04-15",
                    "note": "Giao phụ trách cửa hàng Quận 1",
                },
            )
            assert assign_res.status_code == 200, assign_res.text
            assert assign_res.json()["proposal"]["assignee_username"] == "d50_analyst_q1"

            # 4. Concurrency test: 2 concurrent approvals with DIFFERENT keys -> 1 x 200, 1 x 409
            def _approve_attempt(idx: int) -> tuple[int, dict[str, object]]:
                with TestClient(app) as tc:
                    hdrs = admin_h if idx == 0 else mgr_h
                    resp = tc.post(
                        f"/api/v1/decisions/proposals/{prop_id}/approve",
                        headers=hdrs,
                        json={
                            "expected_version": 2,
                            "idempotency_key": f"idem-concurrent-{idx}",
                            "decision_reason": "Đồng ý triển khai thí điểm tại Q1",
                            "create_operational_task": True,
                        },
                    )
                    return resp.status_code, resp.json()

            with ThreadPoolExecutor(max_workers=2) as ex:
                results = list(ex.map(_approve_attempt, [0, 1]))

            codes = sorted(r[0] for r in results)
            assert codes == [200, 409], results
            win_idx = 0 if results[0][0] == 200 else 1
            win_body = results[win_idx][1]
            linked_task_id = win_body["proposal"]["linked_task_id"]  # type: ignore[index]
            assert isinstance(linked_task_id, str) and linked_task_id.startswith("otask_")

            # Replay with exact winner idempotency key -> idempotent 200 with SAME task
            win_hdrs = admin_h if win_idx == 0 else mgr_h
            replay = client.post(
                f"/api/v1/decisions/proposals/{prop_id}/approve",
                headers=win_hdrs,
                json={
                    "expected_version": 2,
                    "idempotency_key": f"idem-concurrent-{win_idx}",
                    "decision_reason": "Đồng ý triển khai thí điểm tại Q1",
                    "create_operational_task": True,
                },
            )
            assert replay.status_code == 200
            assert replay.json()["proposal"]["linked_task_id"] == linked_task_id

            # Verify exactly 1 AlertOperationalTask row exists in DB
            with session_scope(settings) as s:
                task_cnt = s.scalar(
                    select(func.count()).select_from(AlertOperationalTask).where(
                        AlertOperationalTask.source_namespace == ns,
                        AlertOperationalTask.source_ref_id == prop_id,
                    )
                )
                assert task_cnt == 1

            # 5. Unsupported replenishment & promo execution blocked cleanly
            rep_res = client.post(
                "/api/v1/decisions/proposals",
                headers=analyst_h,
                json={
                    "title": "Đề xuất đặt hàng PS-01 (chờ tham số NCC)",
                    "proposal_type": "STOCK_REPLENISHMENT_ADVISORY",
                    "scope_filters": {"location_id": _LOC_Q1, "external_product_id": "PS-01", "window_days": 7},
                    "action_summary_vi": "Chỉ lưu nhận xét bổ sung tồn kho, chưa cho phép tạo lệnh nhập hàng.",
                    "submit_immediately": True,
                },
            )
            assert rep_res.status_code == 201, rep_res.text
            rep_id = rep_res.json()["proposal"]["proposal_id"]
            assert rep_res.json()["proposal"]["execution_mode"] == "DRAFT_ONLY_UNSUPPORTED_DOMAIN"

            # Approving with create_operational_task=True blocked -> 409 DECISION_ACTION_CAPABILITY_NOT_READY
            rep_blk = client.post(
                f"/api/v1/decisions/proposals/{rep_id}/approve",
                headers=mgr_h,
                json={
                    "expected_version": 1,
                    "idempotency_key": "idem-rep-task-block",
                    "create_operational_task": True,
                },
            )
            assert rep_blk.status_code == 409
            assert rep_blk.json()["error_code"] == "DECISION_ACTION_CAPABILITY_NOT_READY"

            # Approving with create_operational_task=False succeeds as draft review, but execute-action still blocks 409
            rep_ok = client.post(
                f"/api/v1/decisions/proposals/{rep_id}/approve",
                headers=mgr_h,
                json={
                    "expected_version": 1,
                    "idempotency_key": "idem-rep-draft-ok",
                    "decision_reason": "Lưu duyệt nháp đề xuất chờ hợp đồng NCC.",
                    "create_operational_task": False,
                },
            )
            assert rep_ok.status_code == 200
            rep_exec_blk = client.post(
                f"/api/v1/decisions/proposals/{rep_id}/execute-action",
                headers=mgr_h,
                json={"priority": "HIGH"},
            )
            assert rep_exec_blk.status_code == 409
            assert rep_exec_blk.json()["error_code"] == "DECISION_ACTION_CAPABILITY_NOT_READY"

            # Same block check for PROMOTION_CAMPAIGN_ADVISORY + out-of-branch assignee block on Q7
            promo_res = client.post(
                "/api/v1/decisions/proposals",
                headers=analyst_h,
                json={
                    "title": "Đề xuất khuyến mãi Quận 7",
                    "proposal_type": "PROMOTION_CAMPAIGN_ADVISORY",
                    "scope_filters": {"location_id": _LOC_Q7, "window_days": 7},
                    "action_summary_vi": "Ghi nhận nhu cầu chương trình khuyến mãi tại Quận 7.",
                    "submit_immediately": True,
                },
            )
            assert promo_res.status_code == 201
            promo_id = promo_res.json()["proposal"]["proposal_id"]
            assert promo_res.json()["proposal"]["execution_mode"] == "DRAFT_ONLY_UNSUPPORTED_DOMAIN"

            # Scoped Q1 analyst cannot view Q7 proposal -> 403, and manager cannot assign Q1 analyst to Q7 proposal -> 403
            assert client.get(f"/api/v1/decisions/proposals/{promo_id}", headers=analyst_q1_h).status_code == 403
            q1_uid = next(
                u["user_id"]
                for u in client.get("/api/v1/decisions/workspace", headers=mgr_h).json()["assignee_options"]
                if u["username"] == "d50_analyst_q1"
            )
            cross_assign = client.post(
                f"/api/v1/decisions/proposals/{promo_id}/assign",
                headers=mgr_h,
                json={"assignee_user_id": q1_uid},
            )
            assert cross_assign.status_code == 403

            # Reject Q7 proposal (viewer cannot reject; manager requires >=5 chars)
            rej_res = client.post(
                f"/api/v1/decisions/proposals/{promo_id}/reject",
                headers=mgr_h,
                json={
                    "expected_version": 1,
                    "decision_reason": "Chưa có dữ liệu ngân sách khuyến mãi.",
                },
            )
            assert rej_res.status_code == 200
            assert rej_res.json()["proposal"]["status"] == "REJECTED"

            # 6. Outcomes evaluation: non-overlapping windows, AWAITING vs OBSERVED, confounders & non-causal contract
            future_eval = client.post(
                f"/api/v1/decisions/proposals/{prop_id}/outcomes/evaluate",
                headers=analyst_h,
                json={
                    "execution_status": "EXECUTED_AS_PLANNED",
                    "adherence_pct": "100.00",
                    "window_days": 7,
                    "baseline_start_date": "2026-04-01",
                    "baseline_end_date": "2026-04-07",
                    "outcome_start_date": "2026-05-01",
                    "outcome_end_date": "2026-05-07",
                },
            )
            assert future_eval.status_code == 200, future_eval.text
            assert future_eval.json()["outcome"]["evaluation_status"] == "AWAITING_OUTCOME_WINDOW"
            assert future_eval.json()["outcome"]["causal_claim_allowed"] is False

            # Overlapping dates -> 422
            overlap_eval = client.post(
                f"/api/v1/decisions/proposals/{prop_id}/outcomes/evaluate",
                headers=analyst_h,
                json={
                    "execution_status": "EXECUTED_AS_PLANNED",
                    "adherence_pct": "90.00",
                    "window_days": 7,
                    "baseline_start_date": "2026-04-01",
                    "baseline_end_date": "2026-04-07",
                    "outcome_start_date": "2026-04-07",
                    "outcome_end_date": "2026-04-13",
                },
            )
            assert overlap_eval.status_code == 422

            # Valid non-overlapping before (Apr 1..7) & after (Apr 8..14) window with calendar holiday Apr 10
            real_eval = client.post(
                f"/api/v1/decisions/proposals/{prop_id}/outcomes/evaluate",
                headers=analyst_h,
                json={
                    "execution_status": "EXECUTED_AS_PLANNED",
                    "adherence_pct": "92.50",
                    "window_days": 7,
                    "baseline_start_date": "2026-04-01",
                    "baseline_end_date": "2026-04-07",
                    "outcome_start_date": "2026-04-08",
                    "outcome_end_date": "2026-04-14",
                    "selected_confounders": ["EXTERNAL_PROMOTION_OVERLAP"],
                    "confounder_notes_vi": "Quán đối diện chạy ưu đãi cuối tuần 12/04.",
                    "feedback_summary": "Doanh thu đồ uống tại Quận 1 tăng ổn định sau tăng giá 6%.",
                    "lessons_learned": "Theo dõi thêm 7 ngày tiếp theo để kiểm tra độ bền đơn hàng.",
                },
            )
            assert real_eval.status_code == 200, real_eval.text
            out = real_eval.json()["outcome"]
            assert out["attribution_type"] == "OBSERVATIONAL_BEFORE_AFTER_ONLY"
            assert out["causal_claim_allowed"] is False
            assert out["causal_design_status"] == "DEFERRED_TO_CAUSAL_64"
            assert out["adherence_pct"] == pytest.approx(92.5, abs=0.01)
            conf_codes = {c["code"]: c for c in out["confounders"]}
            assert "NO_SALES_CONTROL_GROUP" in conf_codes
            assert conf_codes["CALENDAR_HOLIDAY_OR_CLOSED_DAY"]["source"] == "AUTO_DETECTED"
            assert conf_codes["INCOMPLETE_OBSERVED_DAYS"]["source"] == "AUTO_DETECTED"
            assert conf_codes["EXTERNAL_PROMOTION_OVERLAP"]["source"] == "USER_RECORDED"
            assert out["delta_summary"]["scenario_expected_delta_pct"] is not None
            assert out["delta_summary"]["target_revenue_vnd"] == 5_000_000

            # 7. Dashboard Overview Summary returns real governed status & latest outcome (0 LLM calls)
            ov = client.get("/api/v1/decisions/overview-summary", headers=viewer_h)
            assert ov.status_code == 200, ov.text
            ov_body = ov.json()
            assert ov_body["approved_count"] == 2  # prop_id + rep_id
            assert ov_body["outcomes_recorded_count"] == 1
            assert ov_body["latest_outcome_proposal_id"] == prop_id
            assert len(ov_body["top_proposals"]) >= 2

            # Verify ZERO accidental mutations on sales_orders, products, or inventory_items
            with session_scope(settings) as s:
                assert s.scalar(select(func.count()).select_from(SalesOrder)) == 0
                prod_row = s.scalar(select(Product).where(Product.source_namespace == ns))
                inv_row = s.scalar(select(InventoryItem).where(InventoryItem.source_namespace == ns))
                assert prod_row is not None and prod_row.selling_price == Decimal("50000.00")
                assert inv_row is not None and inv_row.on_hand_quantity == 2
                assert s.scalar(select(func.count()).select_from(DecisionProposal).where(DecisionProposal.source_namespace == ns)) == 4
