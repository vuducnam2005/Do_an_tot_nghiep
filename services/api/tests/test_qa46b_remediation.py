"""Regression tests for QA-46B Phase 2 remediations across security, accounting, ML/AI, and contracts."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from pydantic import ValidationError
import pytest

from app.ai.verifier import evaluate_pre_generation_abstain
from app.core.config import DEFAULT_DATA_PATH, Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import create_app
from app.ml.registry_service import _load_legacy_root_model_summary
from app.ml.repository import ForecastRepository
from app.modules.anomalies.service import _resolve_anomaly_artifacts_root
from app.modules.auth.models import AuthUser
from app.modules.auth.service import bootstrap_admin_user, hash_password
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.schemas import CreateProductRequest
from app.modules.recommendations.models import DecisionProposal
from app.modules.sales.parser import parse_and_validate_sales_csv
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.simulation.service import _resolve_active_gold_snapshot_id
from tests.audit.test_audit_67_central_privacy_backup_restore import (
    _run_alembic_cmd,
    isolated_postgres_schema,
    make_auth_headers,
)


def test_qa46_0002_csv_parser_rejects_all_formula_injection_prefixes() -> None:
    """QA46-0002 & QA46-0033: CSV import must reject =, +, -, @ prefixes across string columns."""
    profile = resolve_sales_source_profile(Settings())
    csv_text = (
        "order_id,order_date,product_id,product_name,category,channel,order_status,quantity,unit_price,currency\n"
        "ORD-F1,2026-03-01,SKU-01,=CMD|' /C calc'!A0,Đồ uống,POS,completed,1,20000,VND\n"
        "ORD-F2,2026-03-01,SKU-02,Cà phê,+SUM(A1:A2),POS,completed,1,20000,VND\n"
        "ORD-F3,2026-03-01,SKU-03,Trà đào,Đồ uống,-2+3,completed,1,20000,VND\n"
        "ORD-F4,2026-03-01,SKU-04,@IMPORTXML('http://x'),Đồ uống,POS,completed,1,20000,VND\n"
        "ORD-OK,2026-03-01,SKU-05,Bánh quy bơ,Bánh kẹo,Cửa hàng Quận 1,completed,2,35000,VND\n"
    )
    parsed = parse_and_validate_sales_csv(
        filename="qa46_formula_check.csv",
        csv_text=csv_text,
        profile=profile,
        existing_orders={},
        formula_policy="REJECT",
    )
    assert len(parsed.classified_orders) == 1
    assert parsed.classified_orders[0].order.external_order_id == "ORD-OK"
    assert parsed.error_rows == 4
    formula_errors = [e for e in parsed.errors if "FORMULA" in e.error_code]
    assert len(formula_errors) == 4


def test_qa46_0015_verifier_allows_implemented_domains_and_abstains_unimplemented() -> None:
    """QA46-0015: Wave-H Marketing/Customer/Recommender/Causal tools must not abstain, while COGS/ROAS abstain."""
    for valid_q in (
        "Chiến dịch khuyến mãi marketing nào đang chạy hiệu quả?",
        "Phân khúc khách hàng RFM và tỷ lệ mua lặp lại kỳ này thế nào?",
        "Gợi ý sản phẩm mua kèm và kết quả thử nghiệm nhân quả ra sao?",
    ):
        gate = evaluate_pre_generation_abstain(valid_q)
        assert not gate.should_abstain, f"Unexpected abstain on {valid_q!r}: {gate}"

    for blocked_q in (
        "Biên lợi nhuận ròng và giá vốn COGS trong kỳ này đạt bao nhiêu?",
        "Công nợ nhà cung cấp phải trả tháng này bao nhiêu?",
        "Chỉ số ROAS ngân sách quảng cáo là bao nhiêu?",
    ):
        gate = evaluate_pre_generation_abstain(blocked_q)
        assert gate.should_abstain, f"Expected abstain on {blocked_q!r}"


def test_qa46_0016_simulation_resolves_published_gold_snapshot(tmp_path: Path) -> None:
    """QA46-0016: _resolve_active_gold_snapshot_id imports gold_manifest cleanly and returns real snapshot_id."""
    settings = Settings(
        data_source_path=DEFAULT_DATA_PATH,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
        analytics_source_mode="gold",
    )
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=DEFAULT_DATA_PATH, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    manifest = build_and_publish_gold(bronze=bronze, silver=silver, paths=paths)

    resolved_id = _resolve_active_gold_snapshot_id(settings, manifest.source_namespace or "default_retail")
    assert resolved_id == manifest.snapshot_id


def test_qa46_0030_anomaly_artifacts_path_and_legacy_root_model_summary(
    tmp_path: Path,
    forecast_repo: ForecastRepository,
) -> None:
    """QA46-0030: No duplicate <ns>/<ns> in anomaly artifact path and legacy root model reads mae cleanly."""
    ns_dir = tmp_path / "models" / "default_retail"
    settings = Settings(forecast_models_dir=ns_dir)
    anom_root = _resolve_anomaly_artifacts_root(settings, "default_retail")
    assert anom_root == ns_dir / "anomalies"
    assert "default_retail/default_retail" not in anom_root.as_posix()

    legacy = _load_legacy_root_model_summary(forecast_repo.models_dir)
    assert legacy is not None
    assert legacy.validation_mae == 10.0


def test_qa46_0035_product_sku_allows_slash_and_rejects_traversal() -> None:
    """QA46-0035: Product SKU validator allows internal '/' matching error copy, while blocking '..'."""
    ok = CreateProductRequest(
        external_product_id="SKU-CF/500G",
        product_name="Cà phê hạt rang mộc",
        category="Đồ uống",
    )
    assert ok.external_product_id == "SKU-CF/500G"

    with pytest.raises(ValidationError):
        CreateProductRequest(
            external_product_id="../SKU-TRAVERSAL",
            product_name="Sản phẩm lỗi",
            category="Đồ uống",
        )


@pytest.mark.postgres_integration
def test_qa46_0010_and_0028_location_grant_revoke_and_backup_fk_restore(tmp_path: Path) -> None:
    """QA46-0010 & QA46-0028: LOCATION_SCOPE grant/revoke works and verify-restore stubs all auth_users FKs."""
    with isolated_postgres_schema() as (dsn, schema, _base):
        _run_alembic_cmd(dsn, schema, ["upgrade", "head"])
        lake_dir = tmp_path / "lake"
        meta_dir = tmp_path / "metadata"
        qual_dir = tmp_path / "quality"
        models_dir = tmp_path / "models"
        for d in (lake_dir, meta_dir, qual_dir, models_dir):
            d.mkdir(parents=True, exist_ok=True)
        settings = Settings(
            database_url=dsn,
            lakehouse_dir=lake_dir,
            metadata_dir=meta_dir,
            quality_dir=qual_dir,
            forecast_models_dir=models_dir,
            data_source_path=DEFAULT_DATA_PATH,
            source_secret_key="0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
        )
        with session_scope(settings) as session:
            admin, _ = bootstrap_admin_user(
                session,
                username="admin_qa46",
                password="AdminStrongPassword!2026",
                display_name="Admin QA46",
            )
            admin.must_change_password = False
            analyst = AuthUser(
                username="analyst_qa46",
                display_name="Analyst QA46",
                password_hash=hash_password("AnalystStrongPass!2026"),
                role="analyst",
                is_admin=False,
                is_active=True,
                must_change_password=False,
                location_access_mode="SCOPED",
            )
            session.add(analyst)
            loc = OrgLocation(
                public_id="loc_qa46b_q1",
                source_namespace="default_retail",
                location_code="CH_QA46_Q1",
                location_name="Cửa hàng Quận 1 QA46",
                location_type="STORE",
                status="ACTIVE",
            )
            session.add(loc)
            session.flush()

            session.add(
                DecisionProposal(
                    public_id="dprop_qa46b_fk01",
                    proposal_code="DEC-QA46B-01",
                    source_namespace="default_retail",
                    proposal_type="PRICE_ADJUSTMENT",
                    status="DRAFT",
                    title="Đề xuất kiểm thử FK khôi phục",
                    summary="Kiểm thử khôi phục khóa ngoại auth_users trên bảng decision_proposals.",
                    proposer_user_id=analyst.id,
                    due_date=date.today() + timedelta(days=7),
                )
            )
            session.commit()
            loc_db_id = int(loc.id)
            analyst_db_id = int(analyst.id)

        test_app = create_app()
        test_app.dependency_overrides[get_settings] = lambda: settings
        with TestClient(test_app) as client:
            admin_h = make_auth_headers(client, "admin_qa46", "AdminStrongPassword!2026")
            analyst_h = make_auth_headers(client, "analyst_qa46", "AnalystStrongPass!2026")

            req_resp = client.post(
                "/api/v1/identity/access-requests",
                headers=analyst_h,
                json={
                    "request_type": "LOCATION_SCOPE",
                    "requested_location_mode": "SCOPED",
                    "requested_location_public_ids": ["loc_qa46b_q1"],
                    "justification": "Cần quyền xem số liệu Cửa hàng Quận 1 phục vụ đối soát tuần.",
                },
            )
            assert req_resp.status_code in (200, 201), req_resp.text
            req_id = req_resp.json()["request_id"]

            app_resp = client.post(
                f"/api/v1/identity/access-requests/{req_id}/decide",
                headers=admin_h,
                json={"decision": "APPROVE", "review_note": "Đồng ý cấp quyền chi nhánh."},
            )
            assert app_resp.status_code == 200, app_resp.text

            with session_scope(settings) as session:
                mem = session.query(UserLocationMembership).filter_by(
                    user_id=analyst_db_id, location_id=loc_db_id
                ).one_or_none()
                assert mem is not None and mem.is_active is True

            rev_resp = client.post(
                f"/api/v1/identity/access-requests/{req_id}/revoke",
                headers=admin_h,
                json={"review_note": "Thu hồi sau khi kết thúc đợt đối soát."},
            )
            assert rev_resp.status_code == 200, rev_resp.text

            with session_scope(settings) as session:
                mem_after = session.query(UserLocationMembership).filter_by(
                    user_id=analyst_db_id, location_id=loc_db_id
                ).one()
                assert mem_after.is_active is False

            bk_resp = client.post(
                "/api/v1/audit/backups",
                headers=admin_h,
                json={
                    "bundle_scope": "OPERATIONAL_NO_AUTH",
                    "include_auth_partition": False,
                },
            )
            assert bk_resp.status_code in (200, 201), bk_resp.text
            backup_id = bk_resp.json()["backup_id"]

            vr_resp = client.post(
                f"/api/v1/audit/backups/{backup_id}/verify-restore",
                headers=admin_h,
            )
            assert vr_resp.status_code == 200, vr_resp.text
            assert vr_resp.json()["restore_verification_status"] in (
                "VERIFIED_CLEAN",
                "PASSED",
                "SUCCEEDED",
            )
