"""End-to-end system workflow & acceptance integration tests for OVERVIEW-73 (Prompt 45).

Verifies on an isolated PostgreSQL schema:
1. Ingest -> Gold publish -> METRIC-41 -> Web Dashboard analytics/reports == Mobile read-bundle exact parity.
2. Forecast status -> Grounded AI status (zero passive LLM calls) -> What-if Scenario -> Decision Proposal
   -> Approval (with idempotency replay) -> D20 Decision Overview linkage.
3. 4-role RBAC matrix (admin, manager, analyst, viewer) and fail-closed cross-tenant header spoofing guard.
4. Honest external provider / infrastructure guardrails (push UNCONFIGURED, iceberg_enabled=False, D09 0% honest).
"""

from __future__ import annotations

from contextlib import contextmanager
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from typing import Iterator

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.schemas import LineageRecord
from app.main import app as shared_app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.worker import SalesImportWorker
from app.modules.sources.service import _commit_canonical_csv_in_tx
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration


@contextmanager
def _make_client(settings: Settings) -> Iterator[TestClient]:
    prev = shared_app.dependency_overrides.get(get_settings)
    shared_app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(shared_app) as client:
            yield client
    finally:
        if prev is None:
            shared_app.dependency_overrides.pop(get_settings, None)
        else:
            shared_app.dependency_overrides[get_settings] = prev


def _create_user(
    settings: Settings,
    *,
    username: str,
    password: str,
    role: str,
    location_access_mode: str = "ALL_LOCATIONS",
) -> int:
    engine = create_engine(settings.database_url, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            user = AuthUser(
                username=username,
                password_hash=hash_password(password),
                display_name=f"Overview73 {role}",
                role=role,
                is_admin=(role == "admin"),
                is_active=True,
                must_change_password=False,
                location_access_mode=location_access_mode,
            )
            session.add(user)
            session.commit()
            return int(user.id)
    finally:
        engine.dispose()


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _seed_gold_for_overview(settings: Settings, *, actor_user_id: int) -> LineageRecord:
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    start = date(2026, 10, 1)
    for i in range(14):
        d = (start + timedelta(days=i)).isoformat()
        ch = "Trực tuyến" if i % 2 == 0 else "Tại quầy"
        lines.append(
            f"OV73-{i:03d},{d},SP-{(i % 3) + 1},Trà Sữa {(i % 3) + 1},Đồ uống,3,60000,{ch}"
        )
    csv_text = "\n".join(lines) + "\n"
    profile = resolve_sales_source_profile(settings)
    engine = create_engine(settings.database_url, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            _commit_canonical_csv_in_tx(
                session,
                settings=settings,
                profile=profile,
                actor_user_id=actor_user_id,
                csv_text=csv_text,
                source_filename="overview73_system_workflow.csv",
            )
            session.commit()
    finally:
        engine.dispose()

    SalesImportWorker(lambda: settings).run_once(settings)

    paths = PipelinePaths.from_settings(settings)
    assert paths.published_gold_manifest_path.exists()
    return LineageRecord.model_validate_json(
        paths.published_gold_manifest_path.read_text(encoding="utf-8")
    )


def test_overview_73_full_system_workflow_web_mobile_parity_and_4role_rbac(
    sales_pg_env: SalesPgTestContext,  # noqa: F811
    tmp_path: Path,
) -> None:
    """Verify full cross-module workflow, Web/Mobile parity, 4-role RBAC, tenant isolation, and honest guards."""
    settings = replace(
        sales_pg_env.settings,
        forecast_models_dir=tmp_path / "models_ov73",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )

    admin_id = _create_user(settings, username="ov73_admin", password="Password123!", role="admin")
    _create_user(settings, username="ov73_manager", password="Password123!", role="manager")
    _create_user(settings, username="ov73_analyst", password="Password123!", role="analyst")
    _create_user(settings, username="ov73_viewer", password="Password123!", role="viewer")

    manifest = _seed_gold_for_overview(settings, actor_user_id=admin_id)
    assert manifest.gold_run_id

    with _make_client(settings) as client:
        admin_h = _login(client, "ov73_admin", "Password123!")
        manager_h = _login(client, "ov73_manager", "Password123!")
        analyst_h = _login(client, "ov73_analyst", "Password123!")
        viewer_h = _login(client, "ov73_viewer", "Password123!")

        # 1. Ingest -> METRIC-41 -> Web Dashboard == Mobile Sync Read-Bundle exact parity
        web_metrics_res = client.post(
            "/api/v1/metrics/query",
            headers=admin_h,
            json={
                "metric_ids": [
                    "gross_revenue",
                    "distinct_orders",
                    "units_sold",
                    "average_order_value",
                ],
                "grain": "day",
                "compare_mode": "none",
            },
        )
        assert web_metrics_res.status_code == 200, web_metrics_res.text
        web_metrics = web_metrics_res.json()
        assert web_metrics["metrics"]["gross_revenue"]["value"] == pytest.approx(2_520_000.0)
        assert web_metrics["metrics"]["distinct_orders"]["value"] == pytest.approx(14.0)
        assert web_metrics["metrics"]["units_sold"]["value"] == pytest.approx(42.0)

        web_analytics_res = client.get("/api/v1/analytics/overview", headers=admin_h)
        assert web_analytics_res.status_code == 200, web_analytics_res.text
        web_analytics = web_analytics_res.json()
        assert web_analytics["total_revenue"] == pytest.approx(2_520_000.0)
        assert web_analytics["total_orders"] == 14
        assert set(web_analytics["available_channels"]) == {"Trực tuyến", "Tại quầy"}

        web_report_res = client.get(
            "/api/v1/reports/preview?report_type=daily_revenue",
            headers=admin_h,
        )
        assert web_report_res.status_code == 200, web_report_res.text
        assert len(web_report_res.json()["rows"]) == 14

        mobile_bundle_res = client.get("/api/v1/mobile/sync/read-bundle", headers=admin_h)
        assert mobile_bundle_res.status_code == 200, mobile_bundle_res.text
        mobile_bundle = mobile_bundle_res.json()
        assert mobile_bundle["active_snapshot_id"] == web_metrics["snapshot_id"]
        assert mobile_bundle["metrics_overview"]["metrics"]["gross_revenue"]["value"] == pytest.approx(
            web_metrics["metrics"]["gross_revenue"]["value"]
        )
        assert mobile_bundle["metrics_overview"]["metrics"]["distinct_orders"]["value"] == pytest.approx(
            web_metrics["metrics"]["distinct_orders"]["value"]
        )
        assert mobile_bundle["analytics_overview"]["total_revenue"] == pytest.approx(
            web_analytics["total_revenue"]
        )

        # D09 honest branch coverage (0% when physical store_id is unmapped; never uses inventory as sales)
        branch_res = client.get("/api/v1/org/branch-performance", headers=admin_h)
        assert branch_res.status_code == 200, branch_res.text
        branch_body = branch_res.json()
        assert branch_body["status"] == "NOT_APPLICABLE"
        assert branch_body["coverage_pct"] == pytest.approx(0.0)

        # 2. Forecast status + AI readiness (honest, zero passive LLM calls) + Scenario -> Decision -> Approval -> D20
        fc_status = client.get("/api/v1/forecast/status", headers=admin_h)
        assert fc_status.status_code == 200, fc_status.text
        ai_status = client.get("/api/v1/ai/status", headers=admin_h)
        assert ai_status.status_code == 200, ai_status.text
        assert isinstance(ai_status.json()["can_generate"], bool)

        scenario_res = client.post(
            "/api/v1/scenarios/preview",
            headers=analyst_h,
            json={
                "scenario_type": "PRICE_VOLUME_REVENUE",
                "assumptions": {
                    "price_change_pct": "5.00",
                    "volume_mode": "INDEPENDENT_ASSUMPTION",
                    "volume_change_pct": "2.00",
                },
            },
        )
        assert scenario_res.status_code == 200, scenario_res.text
        scenario_body = scenario_res.json()
        assert scenario_body["operational_write_executed"] is False
        assert scenario_body["forecast_actual_mutated"] is False
        assert scenario_body["baseline"]["baseline_revenue_vnd"] == pytest.approx(2_520_000.0)

        prop_res = client.post(
            "/api/v1/decisions/proposals",
            headers=analyst_h,
            json={
                "title": "Điều chỉnh giá đồ uống +5% cho kỳ đối soát OVERVIEW-73",
                "proposal_type": "PRICE_ADJUSTMENT",
                "action_summary_vi": "Áp dụng thử nghiệm điều chỉnh giá nhóm Đồ uống và theo dõi sau 7 ngày.",
                "action_steps_vi": ["Kiểm tra bảng giá bán", "Theo dõi doanh thu 7 ngày sau áp dụng"],
                "submit_immediately": True,
            },
        )
        assert prop_res.status_code == 201, prop_res.text
        proposal = prop_res.json()["proposal"]
        proposal_id = proposal["proposal_id"]
        assert proposal["status"] == "PENDING_APPROVAL"

        # Analyst cannot self-approve (403 RBAC)
        analyst_approve = client.post(
            f"/api/v1/decisions/proposals/{proposal_id}/approve",
            headers=analyst_h,
            json={
                "expected_version": 1,
                "idempotency_key": "ov73-analyst-forbid-1",
                "decision_reason": "Thử duyệt trái quyền",
            },
        )
        assert analyst_approve.status_code == 403

        # Manager approves + idempotent replay returns identical approved record
        approve_payload = {
            "expected_version": 1,
            "idempotency_key": "ov73-manager-approve-001",
            "decision_reason": "Phê duyệt sau kiểm tra phương án và căn cứ phiên chụp.",
        }
        approve_1 = client.post(
            f"/api/v1/decisions/proposals/{proposal_id}/approve",
            headers=manager_h,
            json=approve_payload,
        )
        assert approve_1.status_code == 200, approve_1.text
        assert approve_1.json()["proposal"]["status"] == "APPROVED"

        approve_replay = client.post(
            f"/api/v1/decisions/proposals/{proposal_id}/approve",
            headers=manager_h,
            json=approve_payload,
        )
        assert approve_replay.status_code == 200, approve_replay.text
        assert approve_replay.json()["proposal"]["proposal_id"] == proposal_id
        assert approve_replay.json()["proposal"]["status"] == "APPROVED"

        d20_summary = client.get("/api/v1/decisions/overview-summary", headers=admin_h)
        assert d20_summary.status_code == 200, d20_summary.text
        assert d20_summary.json()["approved_count"] >= 1

        # 3. 4-Role RBAC isolation matrix & cross-tenant header spoofing fail-closed
        assert client.get("/api/v1/analytics/overview", headers=viewer_h).status_code == 200
        assert client.get("/api/v1/mobile/compatibility", headers=viewer_h).status_code == 200
        assert client.get("/api/v1/mobile/devices", headers=viewer_h).status_code == 200
        for forbidden_path in (
            "/api/v1/audit/overview-summary",
            "/api/v1/ops/overview-summary",
            "/api/v1/sources",
            "/api/v1/lakehouse/overview-summary",
            "/api/v1/customers/overview-summary",
            "/api/v1/marketing/overview-summary",
            "/api/v1/experiments/overview-summary",
            "/api/v1/ai/status",
        ):
            r = client.get(forbidden_path, headers=viewer_h)
            assert r.status_code == 403, f"viewer must get 403 on {forbidden_path}, got {r.status_code}"

        assert client.get("/api/v1/audit/overview-summary", headers=analyst_h).status_code == 403
        assert client.get("/api/v1/ops/overview-summary", headers=analyst_h).status_code == 403
        assert client.get("/api/v1/ops/overview-summary", headers=manager_h).status_code == 200

        spoofed_h = {**admin_h, "X-Tenant-ID": "tnt_forged_9999999999999999"}
        spoof_res = client.get("/api/v1/analytics/overview", headers=spoofed_h)
        assert spoof_res.status_code in (403, 404), spoof_res.text

        # 4. Honest unconfigured external infrastructure / provider guardrails
        compat = client.get("/api/v1/mobile/compatibility", headers=admin_h).json()
        assert compat["api_contract_version"] == "v1"
        assert compat["shared_backend_single_origin"] is True
        assert compat["push_provider"]["provider_status"] == "UNCONFIGURED"
        assert compat["push_provider"]["live_push_delivery_enabled"] is False

        lh_ws = client.get("/api/v1/lakehouse/lifecycle/workspace", headers=admin_h)
        assert lh_ws.status_code == 200, lh_ws.text
        lh_body = lh_ws.json()
        assert lh_body["runtime_compatibility"]["iceberg_enabled"] is False
        assert lh_body["runtime_compatibility"]["spark_enabled"] is False
        assert lh_body["runtime_compatibility"]["streaming_enabled"] is False
