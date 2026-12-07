from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.ai.providers.base import AiProvider
from app.ai.schemas import AiProviderStatus
from app.core.config import get_settings
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.pipeline import run_medallion_pipeline
from app.data_pipeline.schemas import LineageRecord
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.quality.models import QualityFreshnessPolicy, QualitySuggestionDraft
from app.modules.quality.schemas import GenerateQualitySuggestionsRequest
from app.modules.quality.service import generate_quality_suggestions
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.worker import SalesImportWorker
from app.modules.sources.service import _commit_canonical_csv_in_tx
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration


class _FakeGeminiQualityProvider(AiProvider):
    @property
    def provider_name(self) -> str:
        return "fake_gemini"

    @property
    def model_name(self) -> str:
        return "gemini-fake"

    def get_status(self) -> AiProviderStatus:
        return AiProviderStatus(
            provider="fake_gemini",
            configured=True,
            sdk_installed=True,
            model_configured=True,
            generation_enabled=True,
            can_generate=True,
            status="READY_WITH_API_KEY",
            message="Sẵn sàng",
        )

    def generate_insight(self, system_instruction: str, prompt: str) -> str:
        items = json.loads(prompt)
        return json.dumps(
            [
                f"Đề xuất nháp đã đối chiếu số liệu: {it['draft_action']}"
                for it in items
            ],
            ensure_ascii=False,
        )


def _login_hdrs(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_migration_0013_downgrade_upgrade_and_check_constraints(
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
            command.downgrade(cfg, "20261124_0012")
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "data_contract_versions" not in tables_down
            assert "quality_freshness_policies" not in tables_down
            assert "quality_suggestion_drafts" not in tables_down

            command.upgrade(cfg, "head")
            conn.commit()
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "data_contract_versions" in tables_up
            assert "quality_freshness_policies" in tables_up
            assert "quality_suggestion_drafts" in tables_up

        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            s.add(
                QualityFreshnessPolicy(
                    public_id="qfsl_bad0123456789abc",
                    source_namespace="ns_chk",
                    freshness_warn_hours=72,
                    freshness_critical_hours=24,
                )
            )
            with pytest.raises(IntegrityError):
                s.flush()
            s.rollback()

            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            s.add(
                QualitySuggestionDraft(
                    public_id="qsug_bad0123456789abc",
                    source_namespace="ns_chk",
                    target_dataset_id="daily_revenue",
                    finding_code="TEST",
                    source_type="DETERMINISTIC_DIAGNOSTIC",
                    status="DRAFT",
                    title="Gợi ý không hợp lệ",
                    evidence_summary="Dẫn chứng",
                    proposed_action="Hành động",
                    requires_human_approval=False,
                )
            )
            with pytest.raises(IntegrityError):
                s.flush()
            s.rollback()
    finally:
        engine.dispose()


def test_contracts_drift_gate_freshness_sla_rbac_and_suggestion_drafts(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    ns = f"qual42_{sales_pg_env.schema_name[-8:]}"
    test_settings = replace(
        sales_pg_env.settings,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        analytics_source_mode="gold",
        sales_default_namespace=ns,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    app.dependency_overrides[get_settings] = lambda: test_settings
    try:
        eng = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(eng) as s:
                admin_id: int | None = None
                scoped_mgr_id: int | None = None
                for uname, role, pwd, is_adm, loc_mode in [
                    ("qual_admin", "admin", "QualAdminPass#2026", True, "ALL_LOCATIONS"),
                    ("qual_analyst", "analyst", "QualAnalystPass#2026", False, "ALL_LOCATIONS"),
                    ("qual_viewer", "viewer", "QualViewerPass#2026", False, "ALL_LOCATIONS"),
                    ("qual_scoped_mgr", "manager", "QualManagerPass#2026", False, "SCOPED"),
                ]:
                    u = AuthUser(
                        username=uname,
                        display_name=uname,
                        password_hash=hash_password(pwd),
                        is_active=True,
                        is_admin=is_adm,
                        role=role,
                        location_access_mode=loc_mode,
                        must_change_password=False,
                    )
                    s.add(u)
                    s.flush()
                    if uname == "qual_admin":
                        admin_id = int(u.id)
                    elif uname == "qual_scoped_mgr":
                        scoped_mgr_id = int(u.id)
                assert admin_id is not None and scoped_mgr_id is not None

                loc = OrgLocation(
                    public_id="loc_0123456789abcdef",
                    source_namespace=ns,
                    location_code="CH-Q1",
                    location_name="Cửa hàng Quận 1",
                    location_type="STORE",
                    status="ACTIVE",
                    is_system_unknown=False,
                )
                s.add(loc)
                s.flush()
                s.add(
                    OrgChannelLocationMapping(
                        public_id="map_0123456789abcdef",
                        source_namespace=ns,
                        legacy_channel="Online",
                        location_id=loc.id,
                        mapping_status="VERIFIED",
                    )
                )
                s.add(
                    UserLocationMembership(
                        user_id=scoped_mgr_id,
                        source_namespace=ns,
                        location_id=loc.id,
                    )
                )
                s.commit()

                # Seed 35 days of sales and publish Snapshot #1
                profile = resolve_sales_source_profile(test_settings, None)
                lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
                start = date(2026, 10, 1)
                for i in range(35):
                    d = (start + timedelta(days=i)).isoformat()
                    lines.append(
                        f"QL-{i + 1:03d},{d},SP-01,Trà Đào Cam Sả,Đồ uống,2,55000,Online"
                    )
                _commit_canonical_csv_in_tx(
                    s,
                    settings=test_settings,
                    profile=profile,
                    actor_user_id=admin_id,
                    csv_text="\n".join(lines) + "\n",
                    source_filename="seed_qual.csv",
                )
                s.commit()
        finally:
            eng.dispose()

        SalesImportWorker(lambda: test_settings).run_once(test_settings)
        paths = PipelinePaths.from_settings(test_settings)
        active_manifest_bytes = paths.published_gold_manifest_path.read_bytes()

        with TestClient(app) as client:
            admin_hdr = _login_hdrs(client, "qual_admin", "QualAdminPass#2026")
            analyst_hdr = _login_hdrs(client, "qual_analyst", "QualAnalystPass#2026")
            viewer_hdr = _login_hdrs(client, "qual_viewer", "QualViewerPass#2026")
            scoped_hdr = _login_hdrs(client, "qual_scoped_mgr", "QualManagerPass#2026")

            # 1. RBAC & Location Scope guards
            assert client.get("/api/v1/quality/overview", headers=viewer_hdr).status_code == 403
            ov_resp = client.get("/api/v1/quality/overview", headers=analyst_hdr)
            assert ov_resp.status_code == 200
            ov = ov_resp.json()
            assert ov["score"]["overall_score_pct"] == 100.0
            assert ov["freshness"]["sla_status"] == "WITHIN_SLA"

            assert (
                client.put(
                    "/api/v1/quality/freshness-policy",
                    headers=analyst_hdr,
                    json={"freshness_warn_hours": 12, "freshness_critical_hours": 24},
                ).status_code
                == 403
            )
            assert (
                client.put(
                    "/api/v1/quality/freshness-policy",
                    headers=scoped_hdr,
                    json={"freshness_warn_hours": 12, "freshness_critical_hours": 24},
                ).status_code
                == 403
            )

            # 2. Freshness SLA threshold update & timestamp evaluation
            sla_upd = client.put(
                "/api/v1/quality/freshness-policy",
                headers=admin_hdr,
                json={
                    "freshness_warn_hours": 12,
                    "freshness_critical_hours": 24,
                    "notes": "Ngưỡng độ mới bán lẻ hàng ngày",
                },
            )
            assert sla_upd.status_code == 200
            assert sla_upd.json()["sla_status"] == "WITHIN_SLA"

            # Backdate published_at by 30 hours -> BREACHED SLA & DEGRADED_FRESHNESS impact
            m_cur = LineageRecord.model_validate_json(active_manifest_bytes.decode("utf-8"))
            m_old = m_cur.model_copy(
                update={"published_at": datetime.now(timezone.utc) - timedelta(hours=30)}
            )
            paths.published_gold_manifest_path.write_text(
                m_old.model_dump_json(indent=2) + "\n",
                encoding="utf-8",
            )
            ov_breach = client.get("/api/v1/quality/overview", headers=admin_hdr).json()
            assert ov_breach["freshness"]["sla_status"] == "BREACHED"
            dash_imp = next(
                i
                for i in ov_breach["impact_dependencies"]
                if i["consumer_id"] == "executive_dashboard"
            )
            assert dash_imp["readiness_status"] == "DEGRADED_FRESHNESS"

            # Restore exact active manifest bytes
            paths.published_gold_manifest_path.write_bytes(active_manifest_bytes)

            # 3. Contract evolution proposal -> approval -> blocks non-compliant pipeline while keeping active Gold!
            base_silver_eval = next(
                ev
                for ev in ov["contract_evaluations"]
                if ev["dataset_id"] == "silver_valid_sales"
            )
            base_cols = base_silver_eval["active_contract"]["required_columns"]

            prop_v2 = client.post(
                "/api/v1/quality/contracts/proposals",
                headers=admin_hdr,
                json={
                    "dataset_id": "silver_valid_sales",
                    "required_columns": [*base_cols, "loyalty_member_tier"],
                    "allowed_extra_columns": [],
                    "max_rejection_rate_pct": 10.0,
                    "max_null_rate_pct": 5.0,
                    "change_summary": "Yêu cầu thêm trường hạng thành viên trong hợp đồng v2",
                },
            )
            assert prop_v2.status_code == 200
            prop_v2_id = prop_v2.json()["contract_id"]
            assert prop_v2.json()["status"] == "PROPOSED"
            assert prop_v2.json()["version_number"] == 2

            rev_v2 = client.post(
                f"/api/v1/quality/contracts/proposals/{prop_v2_id}/review",
                headers=admin_hdr,
                json={"decision": "APPROVE", "review_note": "Phê duyệt áp dụng hợp đồng v2"},
            )
            assert rev_v2.status_code == 200
            assert rev_v2.json()["status"] == "ACTIVE"

            # Now active snapshot lacks loyalty_member_tier -> DRIFT_DETECTED, and new batch is HALTED before Gold swap!
            ov_drift = client.get("/api/v1/quality/overview", headers=admin_hdr).json()
            silver_drift = next(
                ev
                for ev in ov_drift["contract_evaluations"]
                if ev["dataset_id"] == "silver_valid_sales"
            )
            assert silver_drift["compliance_status"] == "DRIFT_DETECTED"
            assert "loyalty_member_tier" in silver_drift["missing_required_columns"]

            cand_csv = tmp_path / "cand_missing_col.csv"
            cand_csv.write_text(
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel\n"
                "CAND-01,2026-11-10,SP-01,Trà Đào,Đồ uống,2,55000,Online\n",
                encoding="utf-8",
            )
            eng2 = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                with Session(eng2) as s2:
                    halted_res = run_medallion_pipeline(
                        source_path=cand_csv,
                        settings=test_settings,
                        contract_session=s2,
                        source_namespace=ns,
                    )
                    assert halted_res.status == "FAILED"
                    assert halted_res.lineage is None
            finally:
                eng2.dispose()

            # Active Gold MUST remain untouched while Bronze raw & Silver artifacts of halted batch remain intact!
            assert paths.published_gold_manifest_path.read_bytes() == active_manifest_bytes
            assert (paths.lakehouse_dir / halted_res.bronze.raw_file_relpath).is_file()

            # 4. Generate Grounded Quality Suggestions (deterministic + AI-grounded draft) & Human Review
            gen_det = client.post(
                "/api/v1/quality/suggestions/generate",
                headers=admin_hdr,
                json={"use_ai": False},
            )
            assert gen_det.status_code == 200
            det_items = gen_det.json()
            assert len(det_items) >= 1
            assert det_items[0]["source_type"] == "DETERMINISTIC_DIAGNOSTIC"
            assert det_items[0]["requires_human_approval"] is True

            # Also verify AI-grounded draft via injected FakeGeminiQualityProvider
            eng3 = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
            try:
                with Session(eng3) as s3:
                    admin_pub = AuthUserPublic(
                        id=admin_id,
                        username="qual_admin",
                        display_name="qual_admin",
                        role="admin",
                        is_active=True,
                        is_admin=True,
                        permissions=list(ROLE_PERMISSIONS["admin"]),
                        must_change_password=False,
                        location_access_mode="ALL_LOCATIONS",
                    )
                    ai_items = generate_quality_suggestions(
                        s3,
                        settings=test_settings,
                        current_user=admin_pub,
                        payload=GenerateQualitySuggestionsRequest(use_ai=True),
                        provider=_FakeGeminiQualityProvider(),
                    )
                    assert ai_items[0].source_type == "AI_GROUNDED_DRAFT"
                    assert ai_items[0].verification_status == "UNVERIFIED_LLM_OUTPUT"
                    assert ai_items[0].requires_human_approval is True
                    ai_sug_id = ai_items[0].suggestion_id
            finally:
                eng3.dispose()

            rev_sug = client.post(
                f"/api/v1/quality/suggestions/{ai_sug_id}/review",
                headers=admin_hdr,
                json={
                    "decision": "APPROVE",
                    "review_note": "Đã kiểm tra dẫn chứng và đồng ý tạo đề xuất hợp đồng v3",
                },
            )
            assert rev_sug.status_code == 200
            assert rev_sug.json()["status"] == "APPROVED"

            # Propose & approve v3 restoring canonical columns -> returns to COMPLIANT
            prop_v3 = client.post(
                "/api/v1/quality/contracts/proposals",
                headers=admin_hdr,
                json={
                    "dataset_id": "silver_valid_sales",
                    "required_columns": base_cols,
                    "allowed_extra_columns": ["loyalty_member_tier"],
                    "max_rejection_rate_pct": 10.0,
                    "max_null_rate_pct": 5.0,
                    "change_summary": "Chuyển trường hạng thành viên sang tùy chọn trong v3",
                },
            )
            assert prop_v3.status_code == 200
            rev_v3 = client.post(
                f"/api/v1/quality/contracts/proposals/{prop_v3.json()['contract_id']}/review",
                headers=admin_hdr,
                json={"decision": "APPROVE", "review_note": "Duyệt v3 tương thích ngược"},
            )
            assert rev_v3.status_code == 200
            assert rev_v3.json()["version_number"] == 3
            assert rev_v3.json()["status"] == "ACTIVE"
    finally:
        app.dependency_overrides.pop(get_settings, None)
