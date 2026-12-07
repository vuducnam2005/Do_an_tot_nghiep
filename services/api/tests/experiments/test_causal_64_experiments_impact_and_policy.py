"""Comprehensive backend & PostgreSQL integration tests for CAUSAL-64 (Experimentation, Causal Impact & Policy Evaluation)."""

from __future__ import annotations

import csv
from dataclasses import replace
from datetime import date
from decimal import Decimal
import json
import os
from pathlib import Path
import sys

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.exc import IntegrityError

REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DATASETS_DIR = REPO_ROOT / "scripts" / "datasets"
if str(SCRIPTS_DATASETS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DATASETS_DIR))

from app.ai.tools import AllowlistedToolExecutor, ToolExecutionBundle  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.auth.dependencies import get_current_user  # noqa: E402
from app.modules.auth.models import AuthUser  # noqa: E402
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole  # noqa: E402
from app.modules.auth.service import hash_password  # noqa: E402
from app.modules.customers.models import CustomerPiiIdentity, CustomerProfile  # noqa: E402
from app.modules.experiments.models import CausalAnalysisRun, CausalExperiment  # noqa: E402
from app.modules.experiments.schemas import PowerCalculationRequest  # noqa: E402
from app.modules.experiments.service import compute_power_and_sample_size  # noqa: E402
from app.modules.lakehouse.service import _collect_db_references  # noqa: E402
from app.modules.marketing.models import MarketingCampaign  # noqa: E402
from app.modules.organization.models import OrgLocation, UserLocationMembership  # noqa: E402
from app.modules.recommendations.models import DecisionAuditEvent, DecisionProposal  # noqa: E402
from generate_causal_research_pack import generate_causal_research_pack  # noqa: E402
from tests.auth.pg_test_guard import (  # noqa: E402
    OwnedSchemaRegistry,
    ValidatedTestTarget,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

_LOC_Q1 = "loc_c64_000000000001"
_LOC_Q7 = "loc_c64_000000000002"


def _get_validated_test_target() -> ValidatedTestTarget:
    return validate_test_database_url(
        os.environ.get("TEST_DATABASE_URL", ""),
        raw_app_url=os.environ.get("DATABASE_URL", ""),
    )


def _make_user(
    user_id: int,
    username: str,
    role: UserRole,
    *,
    location_access_mode: str = "ALL_LOCATIONS",
) -> AuthUserPublic:
    return AuthUserPublic(
        id=user_id,
        username=username,
        display_name=username.upper(),
        is_admin=(role == "admin"),
        role=role,
        is_active=True,
        must_change_password=False,
        location_access_mode=location_access_mode,  # type: ignore[arg-type]
        permissions=list(ROLE_PERMISSIONS[role]),
    )


def _load_csv_units(csv_path: Path) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    with csv_path.open("r", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            rows.append(
                {
                    "unit_key": r["unit_key"],
                    "arm": r["arm"],
                    "assigned_propensity": r["assigned_propensity"] or None,
                    "exposed": r["exposed"].lower() == "true",
                    "location_public_id": r["location_public_id"] or None,
                    "segment_key": r["segment_key"] or None,
                    "observed_date": r["observed_date"] or None,
                    "pre_net_revenue_vnd": r["pre_net_revenue_vnd"] or "0",
                    "pre_orders_count": int(r["pre_orders_count"] or 0),
                    "pre_units_sold": int(r["pre_units_sold"] or 0),
                    "pre_recency_days": int(r["pre_recency_days"]) if r["pre_recency_days"] else None,
                    "post_net_revenue_vnd": r["post_net_revenue_vnd"] or "0",
                    "post_verified_gross_profit_vnd": (
                        r["post_verified_gross_profit_vnd"]
                        if r["post_verified_gross_profit_vnd"] != ""
                        else None
                    ),
                    "post_orders_count": int(r["post_orders_count"] or 0),
                    "post_units_sold": int(r["post_units_sold"] or 0),
                    "post_returned_vnd": r["post_returned_vnd"] or "0",
                    "campaign_cost_allocated_vnd": r["campaign_cost_allocated_vnd"] or "0",
                    "unit_price_vnd": r["unit_price_vnd"] if r["unit_price_vnd"] != "" else None,
                }
            )
    return rows


def test_causal_64_alembic_0034_downgrade_upgrade_roundtrip() -> None:
    target = _get_validated_test_target()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    registry = OwnedSchemaRegistry()
    run_id = "c64_mig_rt"
    schema_name: str | None = None

    api_dir = REPO_ROOT / "services" / "api"
    expected_tables = {
        "causal_experiments",
        "causal_analysis_protocols",
        "causal_experiment_units",
        "causal_analysis_runs",
        "causal_experiment_events",
    }

    try:
        with admin_engine.connect() as conn:
            schema_name = create_owned_test_schema(
                conn, target=target, registry=registry, run_id=run_id
            )
        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        mig_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with mig_engine.connect() as conn:
                conn.execute(text(f'SET search_path TO "{schema_name}"'))
                conn.commit()
                cfg = Config(str(api_dir / "alembic.ini"))
                cfg.set_main_option("script_location", str(api_dir / "migrations"))
                cfg.set_main_option("sqlalchemy.url", scoped_dsn.replace("%", "%%"))
                cfg.attributes["connection"] = conn
                cfg.attributes["target_schema"] = schema_name
                cfg.attributes["database_url"] = scoped_dsn
                cfg.attributes["skip_logging_config"] = True

                command.upgrade(cfg, "head")
                conn.commit()
                tables_up = set(inspect(conn).get_table_names(schema=schema_name))
                assert expected_tables.issubset(tables_up)

                command.downgrade(cfg, "20261126_0033")
                conn.commit()
                tables_down = set(inspect(conn).get_table_names(schema=schema_name))
                assert expected_tables.isdisjoint(tables_down)

                command.upgrade(cfg, "head")
                conn.commit()
                tables_reup = set(inspect(conn).get_table_names(schema=schema_name))
                assert expected_tables.issubset(tables_reup)
        finally:
            mig_engine.dispose()
    finally:
        if schema_name is not None:
            with admin_engine.connect() as conn:
                drop_owned_test_schema(
                    conn,
                    target=target,
                    registry=registry,
                    schema_name=schema_name,
                    run_id=run_id,
                )
        admin_engine.dispose()


def test_causal_64_research_pack_determinism_power_check_and_canonical_guards(
    tmp_path: Path,
) -> None:
    d1 = tmp_path / "pack1"
    d2 = tmp_path / "pack2"
    m1 = generate_causal_research_pack(d1, seed=42, source_namespace="research_causal_t1")
    m2 = generate_causal_research_pack(d2, seed=42, source_namespace="research_causal_t1")

    assert m1["data_classification"] == "DEMO_SYNTHETIC_DATA"
    assert m1["is_demo"] is True
    assert m1["randomization_provenance"] == "SYNTHETIC_SEEDED_RESEARCH"
    assert m1["files"] == m2["files"]

    with pytest.raises(FileExistsError):
        generate_causal_research_pack(d1, seed=42)

    for protected_ns in ("student_retail_v2_1", "default_retail"):
        with pytest.raises(ValueError, match="Forbidden source_namespace"):
            generate_causal_research_pack(
                tmp_path / f"blocked_{protected_ns}",
                seed=42,
                source_namespace=protected_ns,
            )

    # Statistical power & multiple testing adjustment checks
    p_single = compute_power_and_sample_size(
        PowerCalculationRequest(
            outcome_kind="CONTINUOUS_METRIC",
            baseline_mean="220000",
            baseline_std="80000",
            mde_abs="25000",
            treatment_allocation_pct="50.00",
            alpha="0.0500",
            power_target="0.8000",
            num_hypotheses=1,
            current_total_sample=400,
        )
    )
    p_multi = compute_power_and_sample_size(
        PowerCalculationRequest(
            outcome_kind="CONTINUOUS_METRIC",
            baseline_mean="220000",
            baseline_std="80000",
            mde_abs="25000",
            treatment_allocation_pct="50.00",
            alpha="0.0500",
            power_target="0.8000",
            num_hypotheses=4,
            current_total_sample=400,
        )
    )
    assert p_multi.multiple_testing_adjusted is True
    assert Decimal(p_multi.effective_alpha) == Decimal("0.0125")
    assert p_multi.required_total_units > p_single.required_total_units
    assert p_single.is_adequately_powered is True

    p_conv = compute_power_and_sample_size(
        PowerCalculationRequest(
            outcome_kind="CONVERSION_RATE",
            baseline_mean="0.20",
            baseline_std=None,
            mde_abs="0.05",
            treatment_allocation_pct="50.00",
        )
    )
    assert p_conv.required_total_units > 1000


def test_causal_64_ab_did_aipw_elasticity_diagnostics_policy_rbac_and_ai_tool(
    tmp_path: Path,
) -> None:
    target = _get_validated_test_target()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    registry = OwnedSchemaRegistry()
    run_id = "c64_e2e"
    schema_name: str | None = None
    api_dir = REPO_ROOT / "services" / "api"

    pack_dir = tmp_path / "pack"
    generate_causal_research_pack(pack_dir, seed=42, source_namespace="causal_64_ns")

    meta_dir = tmp_path / "meta"
    meta_dir.mkdir(parents=True, exist_ok=True)
    (meta_dir / "causal_64_ns").mkdir(parents=True, exist_ok=True)
    (meta_dir / "causal_64_ns" / "published_gold_manifest.json").write_text(
        json.dumps({"snapshot_id": "snap_c64_pinned_01", "gold_run_id": "gold_20261126T010101Z_abcdef"}),
        encoding="utf-8",
    )

    try:
        with admin_engine.connect() as conn:
            schema_name = create_owned_test_schema(
                conn, target=target, registry=registry, run_id=run_id
            )
        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        mig_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with mig_engine.connect() as conn:
                conn.execute(text(f'SET search_path TO "{schema_name}"'))
                conn.commit()
                cfg = Config(str(api_dir / "alembic.ini"))
                cfg.set_main_option("script_location", str(api_dir / "migrations"))
                cfg.set_main_option("sqlalchemy.url", scoped_dsn.replace("%", "%%"))
                cfg.attributes["connection"] = conn
                cfg.attributes["target_schema"] = schema_name
                cfg.attributes["database_url"] = scoped_dsn
                cfg.attributes["skip_logging_config"] = True
                command.upgrade(cfg, "head")
                conn.commit()
        finally:
            mig_engine.dispose()

        ns = "causal_64_ns"
        settings = Settings(
            database_url=scoped_dsn,
            sales_default_namespace=ns,
            lakehouse_dir=tmp_path / "lake",
            metadata_dir=meta_dir,
            quality_dir=tmp_path / "qual",
            forecast_models_dir=tmp_path / "models",
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
        )

        with session_scope(settings) as session:
            u_admin = AuthUser(
                username="c64_admin",
                display_name="Quản trị Thử nghiệm",
                password_hash=hash_password("AdminPass#2026!"),
                role="admin",
                is_admin=True,
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            u_mgr_q1 = AuthUser(
                username="c64_mgr_q1",
                display_name="Quản lý Quận 1",
                password_hash=hash_password("MgrPass#2026!"),
                role="manager",
                is_admin=False,
                is_active=True,
                must_change_password=False,
                location_access_mode="SCOPED",
            )
            u_analyst = AuthUser(
                username="c64_analyst",
                display_name="Chuyên viên Phân tích",
                password_hash=hash_password("AnalystPass#2026!"),
                role="analyst",
                is_admin=False,
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            u_viewer = AuthUser(
                username="c64_viewer",
                display_name="Người xem",
                password_hash=hash_password("ViewerPass#2026!"),
                role="viewer",
                is_admin=False,
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            session.add_all([u_admin, u_mgr_q1, u_analyst, u_viewer])
            session.flush()

            loc_q1 = OrgLocation(
                public_id=_LOC_Q1,
                source_namespace=ns,
                location_code="CN-Q1",
                location_name="Cửa hàng Quận 1",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            loc_q7 = OrgLocation(
                public_id=_LOC_Q7,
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
                    is_active=True,
                )
            )

            camp = MarketingCampaign(
                public_id="mcmp_c64_00010002",
                source_namespace=ns,
                campaign_code="KM-C64-VIP",
                campaign_name="Ưu đãi khách thân thiết Quận 1",
                campaign_type="PERCENT_DISCOUNT",
                status="ACTIVE",
                start_date=date(2026, 2, 1),
                end_date=date(2026, 2, 21),
                discount_value=Decimal("10"),
                conflict_policy="BEST_DISCOUNT_WINS",
            )
            prop = DecisionProposal(
                public_id="dprop_c64_00010002",
                source_namespace=ns,
                proposal_code="DP-C64-01",
                title="Đề xuất điều chỉnh ưu đãi nhóm khách hàng",
                proposal_type="PRICE_ADJUSTMENT",
                status="APPROVED",
                proposer_user_id=u_admin.id,
            )
            session.add_all([camp, prop])
            session.flush()

            # Seed 12 consenting + 2 opted-out customers with isolated PII vault
            for idx in range(1, 15):
                is_opt_out = idx >= 13
                cp = CustomerProfile(
                    public_id=f"cust_c64_{idx:014d}",
                    source_namespace=ns,
                    customer_code=f"KH-C64-{idx:03d}",
                    external_customer_ref=f"EXT-C64-{idx:03d}",
                    home_location_id=loc_q1.id,
                    privacy_status="OPTED_OUT_ANALYTICS" if is_opt_out else "ACTIVE",
                    consent_status="OPTED_OUT" if is_opt_out else "ANALYTICS_OPT_IN",
                    data_classification="DEMO_SYNTHETIC_DATA",
                )
                session.add(cp)
                session.flush()
                session.add(
                    CustomerPiiIdentity(
                        customer_id=cp.id,
                        source_namespace=ns,
                        full_name=f"Trần Tuyệt Mật {idx}",
                        phone=f"0912777{idx:03d}",
                        phone_masked="0912***",
                        email=f"pii_c64_{idx}@example.vn",
                        email_masked="p***@example.vn",
                    )
                )

            admin_pub = _make_user(u_admin.id, u_admin.username, "admin")
            mgr_q1_pub = _make_user(
                u_mgr_q1.id, u_mgr_q1.username, "manager", location_access_mode="SCOPED"
            )
            analyst_pub = _make_user(u_analyst.id, u_analyst.username, "analyst")
            viewer_pub = _make_user(u_viewer.id, u_viewer.username, "viewer")
            prop_db_id = int(prop.id)
            session.commit()

        active_holder: dict[str, object] = {"user": admin_pub, "settings": settings}
        prev_overrides = app.dependency_overrides.copy()
        app.dependency_overrides[get_settings] = lambda: active_holder["settings"]
        app.dependency_overrides[get_current_user] = lambda: active_holder["user"]

        try:
            with TestClient(app) as client:
                # 1. Block fake randomization when provenance is QUASI_EXPERIMENTAL_OBSERVED
                bad_rand = client.post(
                    "/api/v1/experiments",
                    json={
                        "experiment_code": "EXP-FAKE-RAND",
                        "title": "Thử nghiệm thiếu bằng chứng ngẫu nhiên",
                        "hypothesis_vi": "Kiểm tra chặn gán khống thử nghiệm ngẫu nhiên",
                        "study_design": "RANDOMIZED_AB",
                        "assignment_unit": "CUSTOMER",
                        "randomization_provenance": "QUASI_EXPERIMENTAL_OBSERVED",
                        "protocol": {
                            "pre_period_start": "2026-01-01",
                            "pre_period_end": "2026-01-31",
                            "post_period_start": "2026-02-01",
                            "post_period_end": "2026-02-21",
                        },
                    },
                )
                assert bad_rand.status_code == 409
                assert bad_rand.json()["error_code"] == "RANDOMIZATION_EVIDENCE_MISSING"

                # 2. Block temporal leakage (overlapping pre & post windows -> 422)
                bad_leak = client.post(
                    "/api/v1/experiments",
                    json={
                        "experiment_code": "EXP-LEAK",
                        "title": "Thử nghiệm chồng lấn thời gian",
                        "hypothesis_vi": "Kiểm tra chặn rò rỉ cửa sổ thời gian",
                        "study_design": "DIFFERENCE_IN_DIFFERENCES",
                        "assignment_unit": "STORE_DAY",
                        "randomization_provenance": "QUASI_EXPERIMENTAL_OBSERVED",
                        "protocol": {
                            "pre_period_start": "2026-01-01",
                            "pre_period_end": "2026-02-05",
                            "post_period_start": "2026-02-01",
                            "post_period_end": "2026-02-21",
                        },
                    },
                )
                assert bad_leak.status_code == 422

                # 3. Block synthetic backfill on canonical namespace student_retail_v2_1
                canonical_settings = replace(
                    settings, sales_default_namespace="student_retail_v2_1"
                )
                active_holder["settings"] = canonical_settings
                blocked_canon = client.post(
                    "/api/v1/experiments",
                    json={
                        "experiment_code": "EXP-CANON-BLOCK",
                        "title": "Chặn ghi vào nguồn chuẩn",
                        "hypothesis_vi": "Không cho phép tạo thử nghiệm ngẫu nhiên giả trên nguồn gốc",
                        "study_design": "RANDOMIZED_AB",
                        "assignment_unit": "CUSTOMER",
                        "randomization_provenance": "SYNTHETIC_SEEDED_RESEARCH",
                        "protocol": {
                            "pre_period_start": "2026-01-01",
                            "pre_period_end": "2026-01-31",
                            "post_period_start": "2026-02-01",
                            "post_period_end": "2026-02-21",
                        },
                    },
                )
                assert blocked_canon.status_code == 409
                assert blocked_canon.json()["error_code"] == "LEGACY_NAMESPACE_BACKFILL_FORBIDDEN"
                active_holder["settings"] = settings

                # 4. Create & Analyze Randomized A/B Study (AB_WELCH_CUPED + MHT + Subgroup CATE + Policy + Decision Sync)
                ab_res = client.post(
                    "/api/v1/experiments",
                    json={
                        "experiment_code": "EXP-AB-VIP-01",
                        "title": "Thử nghiệm đối chứng ưu đãi nhóm khách hàng",
                        "hypothesis_vi": "Áp dụng ưu đãi 10% tăng doanh thu thuần sau hoàn trả có kiểm soát chi phí",
                        "study_design": "RANDOMIZED_AB",
                        "assignment_unit": "CUSTOMER",
                        "randomization_provenance": "SYNTHETIC_SEEDED_RESEARCH",
                        "linked_campaign_id": "mcmp_c64_00010002",
                        "linked_decision_proposal_id": "dprop_c64_00010002",
                        "protocol": {
                            "estimand_type": "ITT",
                            "primary_outcome_metric": "NET_REVENUE_AFTER_RETURNS_VND",
                            "secondary_metrics": [
                                "VERIFIED_GROSS_PROFIT_VND",
                                "UNITS_SOLD",
                            ],
                            "multiple_testing_method": "HOLM_BONFERRONI",
                            "pre_period_start": "2026-01-01",
                            "pre_period_end": "2026-01-31",
                            "post_period_start": "2026-02-01",
                            "post_period_end": "2026-02-21",
                        },
                    },
                )
                assert ab_res.status_code == 201
                ab_id = ab_res.json()["experiment"]["experiment_id"]

                # Append protocol v2 immutably before running analysis
                p2_res = client.post(
                    f"/api/v1/experiments/{ab_id}/protocols",
                    json={
                        "estimand_type": "ITT",
                        "primary_outcome_metric": "NET_REVENUE_AFTER_RETURNS_VND",
                        "secondary_metrics": [
                            "VERIFIED_GROSS_PROFIT_VND",
                            "UNITS_SOLD",
                        ],
                        "multiple_testing_method": "HOLM_BONFERRONI",
                        "pre_period_start": "2026-01-01",
                        "pre_period_end": "2026-01-31",
                        "post_period_start": "2026-02-01",
                        "post_period_end": "2026-02-21",
                        "change_note": "Khóa danh sách 2 chỉ tiêu phụ trước khi nạp dữ liệu",
                    },
                )
                assert p2_res.status_code == 200
                assert p2_res.json()["experiment"]["current_protocol_version"] == 2
                assert len(p2_res.json()["protocols"]) == 2

                ab_units = [
                    {
                        **u,
                        "location_public_id": _LOC_Q1 if u["location_public_id"] == "loc_causal_q1" else _LOC_Q7,
                    }
                    for u in _load_csv_units(pack_dir / "ab_randomized_units.csv")
                ]
                imp_ab = client.post(
                    f"/api/v1/experiments/{ab_id}/units/import",
                    json={
                        "source_mode": "EXPLICIT_UNITS",
                        "units": ab_units,
                        "provenance_note_vi": "Nạp 240 đơn vị từ gói nghiên cứu hạt giống 42",
                    },
                )
                assert imp_ab.status_code == 200

                run_ab = client.post(
                    f"/api/v1/experiments/{ab_id}/analyze",
                    json={"sync_to_decision_proposal": True},
                )
                assert run_ab.status_code == 200
                ab_detail = run_ab.json()
                ab_run = ab_detail["analysis_runs"][0]
                assert ab_run["estimator_method"] == "AB_WELCH_CUPED"
                assert ab_run["analysis_status"] == "VALIDATED_READY"
                assert ab_run["uses_forecast_band_as_effect_ci"] is False
                assert ab_run["is_randomized_evidence"] is True
                assert ab_run["significant_after_mht"] is True

                pt_ab = float(ab_run["point_estimate"])
                ci_l_ab = float(ab_run["ci_lower"])
                ci_u_ab = float(ab_run["ci_upper"])
                assert 35_000 <= pt_ab <= 55_000
                assert ci_l_ab > 25_000 and ci_u_ab > pt_ab
                assert float(ab_run["diagnostics"]["cuped_variance_reduction_pct"]) > 10.0
                assert ab_run["diagnostics"]["srm_passed"] is True
                assert len(ab_run["secondary_effects"]) == 2
                assert len(ab_run["heterogeneous_effects"]) == 3

                cate_by_seg = {
                    c["segment_key"]: float(c["point_estimate"])
                    for c in ab_run["heterogeneous_effects"]
                }
                assert cate_by_seg["CHAMPIONS_LOYAL"] > cate_by_seg["REGULAR_ACTIVE"] > cate_by_seg["AT_RISK_HIBERNATING"]
                # Targeted policy beats blanket policy because AT_RISK_HIBERNATING CATE (~6k) < campaign cost (14k)!
                assert (
                    ab_run["policy_evaluation"]["recommended_policy_code"]
                    == "TARGETED_POSITIVE_SEGMENTS"
                )
                assert ab_run["policy_evaluation"]["auto_execution_enabled"] is False

                # Lock experiment as COMPLETED and verify protocol mutation is blocked (409 PROTOCOL_LOCKED)
                st_res = client.post(
                    f"/api/v1/experiments/{ab_id}/status",
                    json={"target_status": "COMPLETED", "note_vi": "Chốt biên bản thử nghiệm"},
                )
                assert st_res.status_code == 200
                locked_prot = client.post(
                    f"/api/v1/experiments/{ab_id}/protocols",
                    json={
                        "pre_period_start": "2026-01-01",
                        "pre_period_end": "2026-01-31",
                        "post_period_start": "2026-02-01",
                        "post_period_end": "2026-02-21",
                        "change_note": "Cố tình sửa sau khi chốt",
                    },
                )
                assert locked_prot.status_code == 409
                assert locked_prot.json()["error_code"] == "PROTOCOL_LOCKED"

                # 5. Difference-in-Differences Study (parallel pre-trends + E-value sensitivity)
                did_res = client.post(
                    "/api/v1/experiments",
                    json={
                        "experiment_code": "EXP-DID-STORE-01",
                        "title": "Đối chiếu chênh lệch kép trưng bày cửa hàng",
                        "hypothesis_vi": "Cửa hàng Quận 1 tăng doanh thu ngày so với Quận 7 sau ngày triển khai",
                        "study_design": "DIFFERENCE_IN_DIFFERENCES",
                        "assignment_unit": "STORE_DAY",
                        "randomization_provenance": "QUASI_EXPERIMENTAL_OBSERVED",
                        "protocol": {
                            "estimand_type": "ATT",
                            "primary_outcome_metric": "NET_REVENUE_AFTER_RETURNS_VND",
                            "pre_period_start": "2026-01-05",
                            "pre_period_end": "2026-01-25",
                            "post_period_start": "2026-01-26",
                            "post_period_end": "2026-02-15",
                        },
                    },
                )
                assert did_res.status_code == 201
                did_id = did_res.json()["experiment"]["experiment_id"]
                did_units = [
                    {
                        **u,
                        "location_public_id": _LOC_Q1 if u["location_public_id"] == "loc_causal_q1" else _LOC_Q7,
                    }
                    for u in _load_csv_units(pack_dir / "did_store_panel.csv")
                ]
                client.post(
                    f"/api/v1/experiments/{did_id}/units/import",
                    json={"source_mode": "EXPLICIT_UNITS", "units": did_units},
                )
                run_did = client.post(f"/api/v1/experiments/{did_id}/analyze", json={})
                assert run_did.status_code == 200
                did_run = run_did.json()["analysis_runs"][0]
                assert did_run["estimator_method"] == "DID_PANEL_CLUSTER"
                assert did_run["diagnostics"]["parallel_trends_passed"] is True
                assert 950_000 <= float(did_run["point_estimate"]) <= 1_450_000
                assert float(did_run["policy_evaluation"]["e_value_point"]) > 1.5

                # 6. Confounded Observational Study (AIPW Doubly Robust + Overlap & Balance)
                obs_res = client.post(
                    "/api/v1/experiments",
                    json={
                        "experiment_code": "EXP-AIPW-OBS-01",
                        "title": "Đánh giá trọng số kép ưu đãi tự chọn",
                        "hypothesis_vi": "Khử sai lệch khách chi tiêu cao tự chọn mã ưu đãi",
                        "study_design": "PROPENSITY_DOUBLY_ROBUST",
                        "assignment_unit": "CUSTOMER",
                        "randomization_provenance": "QUASI_EXPERIMENTAL_OBSERVED",
                        "protocol": {
                            "estimand_type": "ATE",
                            "primary_outcome_metric": "NET_REVENUE_AFTER_RETURNS_VND",
                            "pre_period_start": "2026-01-01",
                            "pre_period_end": "2026-01-31",
                            "post_period_start": "2026-02-01",
                            "post_period_end": "2026-02-28",
                        },
                    },
                )
                assert obs_res.status_code == 201
                obs_id = obs_res.json()["experiment"]["experiment_id"]
                obs_units = [
                    {
                        **u,
                        "location_public_id": _LOC_Q1 if u["location_public_id"] == "loc_causal_q1" else _LOC_Q7,
                    }
                    for u in _load_csv_units(pack_dir / "observational_confounded_units.csv")
                ]
                client.post(
                    f"/api/v1/experiments/{obs_id}/units/import",
                    json={"source_mode": "EXPLICIT_UNITS", "units": obs_units},
                )
                run_obs = client.post(f"/api/v1/experiments/{obs_id}/analyze", json={})
                assert run_obs.status_code == 200
                obs_run = run_obs.json()["analysis_runs"][0]
                assert obs_run["estimator_method"] == "AIPW_DOUBLY_ROBUST"
                assert float(obs_run["diagnostics"]["overlap_in_bounds_pct"]) > 70.0
                assert float(obs_run["diagnostics"]["max_weighted_smd"]) < float(
                    obs_run["diagnostics"]["max_pre_covariate_smd"]
                )
                assert 25_000 <= float(obs_run["point_estimate"]) <= 55_000

                # 7. Price Elasticity Study (LOG_LOG_FE_ELASTICITY)
                el_res = client.post(
                    "/api/v1/experiments",
                    json={
                        "experiment_code": "EXP-ELAST-CF01",
                        "title": "Độ nhạy sản lượng theo giá cà phê hạt",
                        "hypothesis_vi": "Giảm đơn giá làm tăng sản lượng bán có kiểm soát cuối tuần",
                        "study_design": "PRICE_ELASTICITY_PANEL",
                        "assignment_unit": "PRODUCT_DAY",
                        "randomization_provenance": "QUASI_EXPERIMENTAL_OBSERVED",
                        "location_id": _LOC_Q7,
                        "protocol": {
                            "estimand_type": "PRICE_ELASTICITY_LOG_LOG",
                            "primary_outcome_metric": "UNITS_SOLD",
                            "pre_period_start": "2026-01-05",
                            "pre_period_end": "2026-01-25",
                            "post_period_start": "2026-01-26",
                            "post_period_end": "2026-02-15",
                        },
                    },
                )
                assert el_res.status_code == 201
                el_id = el_res.json()["experiment"]["experiment_id"]
                el_units = [
                    {**u, "location_public_id": _LOC_Q7}
                    for u in _load_csv_units(pack_dir / "price_elasticity_panel.csv")
                ]
                client.post(
                    f"/api/v1/experiments/{el_id}/units/import",
                    json={"source_mode": "EXPLICIT_UNITS", "units": el_units},
                )
                run_el = client.post(f"/api/v1/experiments/{el_id}/analyze", json={})
                assert run_el.status_code == 200
                el_run = run_el.json()["analysis_runs"][0]
                assert el_run["estimator_method"] == "LOG_LOG_FE_ELASTICITY"
                assert -1.85 <= float(el_run["point_estimate"]) <= -0.85

                # 8. Deterministic Customer Hash Assignment (excludes OPTED_OUT, 0 PII leaked)
                hash_exp = client.post(
                    "/api/v1/experiments",
                    json={
                        "experiment_code": "EXP-HASH-Q1",
                        "title": "Phân bổ băm khách hàng Quận 1",
                        "hypothesis_vi": "Kiểm tra phân bổ băm tất định tôn trọng quyền từ chối",
                        "study_design": "RANDOMIZED_AB",
                        "assignment_unit": "CUSTOMER",
                        "randomization_provenance": "EXPLICIT_RANDOMIZED_ASSIGNMENT",
                        "location_id": _LOC_Q1,
                        "protocol": {
                            "pre_period_start": "2026-01-01",
                            "pre_period_end": "2026-01-31",
                            "post_period_start": "2026-02-01",
                            "post_period_end": "2026-02-21",
                        },
                    },
                )
                assert hash_exp.status_code == 201
                hash_id = hash_exp.json()["experiment"]["experiment_id"]
                asg_res = client.post(
                    f"/api/v1/experiments/{hash_id}/assign-customers",
                    json={"salt_key": "q1-salt-2026"},
                )
                assert asg_res.status_code == 200
                asg_exp = asg_res.json()["experiment"]
                # Exactly 12 consenting customers assigned (2 opted-out excluded!)
                assert asg_exp["control_units_count"] + asg_exp["treatment_units_count"] == 12
                assert "Trần Tuyệt Mật" not in asg_res.text
                assert "0912777" not in asg_res.text

                # 9. RBAC & ORG-45 Branch Isolation
                active_holder["user"] = mgr_q1_pub
                q7_forbidden = client.get(f"/api/v1/experiments/{el_id}")
                assert q7_forbidden.status_code == 403
                q1_allowed = client.get(f"/api/v1/experiments/{hash_id}")
                assert q1_allowed.status_code == 200

                active_holder["user"] = analyst_pub
                assert client.get("/api/v1/experiments/workspace").status_code == 200
                assert client.post("/api/v1/experiments/power-check", json={}).status_code == 200
                assert (
                    client.post(f"/api/v1/experiments/{ab_id}/analyze", json={}).status_code
                    == 403
                )

                active_holder["user"] = viewer_pub
                assert client.get("/api/v1/experiments/workspace").status_code == 403
                assert client.get("/api/v1/experiments/overview-summary").status_code == 403

            # 10. Verify DB-level CheckConstraint against forecast band misuse, Decision audit sync & Lakehouse pin
            with session_scope(settings) as session:
                daud_cnt = session.scalar(
                    select(DecisionAuditEvent).where(
                        DecisionAuditEvent.proposal_id == prop_db_id,
                        DecisionAuditEvent.event_type == "CAUSAL_IMPACT_REVIEWED",
                    )
                )
                assert daud_cnt is not None

                snap_refs, _, _, _, _ = _collect_db_references(session, source_namespace=ns)
                assert "snap_c64_pinned_01" in snap_refs

                exp_first = session.scalar(select(CausalExperiment).limit(1))
                assert exp_first is not None
                with pytest.raises(IntegrityError):
                    with session.begin_nested():
                        session.add(
                            CausalAnalysisRun(
                                public_id="crun_illegal_fc_band",
                                experiment_id=exp_first.id,
                                source_namespace=ns,
                                protocol_version_number=1,
                                estimator_method="AB_WELCH_CUPED",
                                analysis_status="VALIDATED_READY",
                                uses_forecast_band_as_effect_ci=True,
                                is_randomized_evidence=True,
                                sample_size_control=10,
                                sample_size_treatment=10,
                                summary_vi="Vi phạm ràng buộc dùng dải dự báo",
                            )
                        )
                        session.flush()

            # Verify AI Tool #11 (query_causal_impact_overview) emits grounded citations & 0 PII
            executor = AllowlistedToolExecutor(
                settings=settings,
                current_user=admin_pub,
            )
            bundle = ToolExecutionBundle()
            audit = executor.execute_call(
                bundle,
                tool_name="query_causal_impact_overview",
                raw_arguments={},
            )
            assert audit.status == "SUCCEEDED"
            assert audit.facts_emitted_count >= 2
            dumped = json.dumps(bundle.facts_payloads, ensure_ascii=False)
            assert "Trần Tuyệt Mật" not in dumped
            assert '"uses_forecast_band_as_effect_ci": false' in dumped.lower()
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(prev_overrides)
    finally:
        if schema_name is not None:
            with admin_engine.connect() as conn:
                drop_owned_test_schema(
                    conn,
                    target=target,
                    registry=registry,
                    schema_name=schema_name,
                    run_id=run_id,
                )
        admin_engine.dispose()
