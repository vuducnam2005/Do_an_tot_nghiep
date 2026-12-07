"""PostgreSQL integration & scientific verification tests for MODEL-48 (Registry, Promote/Rollback, Drift & DQ Sensitivity)."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import re
import secrets

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.main import app
from app.ml.scoped import compute_file_sha256, run_scoped_forecast_suite
from app.ml.source import pin_active_snapshot
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.jobs.models import JobSchedule
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.organization.models import (
    OrganizationProfile,
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.worker import SalesImportWorker
from app.modules.sources.service import _commit_canonical_csv_in_tx
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

API_DIR = Path(__file__).resolve().parents[2]
REPO_ROOT = API_DIR.parent.parent


def _resolve_test_dsn() -> tuple[str, str]:
    env_file = REPO_ROOT / ".env.auth.local"
    env_map: dict[str, str] = {}
    if env_file.is_file():
        for line in env_file.read_text(encoding="utf-8").splitlines():
            m = re.match(r"^\s*([^#=]+?)\s*=\s*(.*)\s*$", line)
            if m:
                env_map[m.group(1).strip()] = m.group(2).strip().strip('"').strip("'")
    raw_app = env_map.get("DATABASE_URL", "")
    raw_test = env_map.get("TEST_DATABASE_URL", "")
    if not raw_test and raw_app:
        raw_test = re.sub(r"/retail_decision_ai(\?|$)", r"/retail_decision_ai_test\1", raw_app)
    return raw_test, raw_app


def _build_sales_csv(
    start_date: date,
    num_days: int,
    *,
    order_prefix: str = "M48",
    multiplier: float = 1.0,
) -> str:
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    for i in range(num_days):
        d = start_date + timedelta(days=i)
        ds = d.isoformat()
        base_qty = (14 if d.weekday() >= 5 else 9) + (i % 3)
        qty = max(1, int(round(base_qty * multiplier)))
        lines.append(
            f"{order_prefix}-DR-{d.strftime('%Y%m%d')}, {ds},SP-M48-01,Cà phê Pha Phin,Đồ uống,{qty},60000,Quầy Q1".replace(
                ", ", ","
            )
        )
    return "\n".join(lines) + "\n"


def test_migration_0017_downgrade_and_upgrade_roundtrip() -> None:
    raw_test, raw_app = _resolve_test_dsn()
    target = validate_test_database_url(raw_test, raw_app_url=raw_app)
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    try:
        with admin_engine.connect() as conn:
            schema_name = create_owned_test_schema(
                conn, target=target, registry=registry, run_id=run_id
            )
        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        mig_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with mig_engine.connect() as mc:
                mc.execute(text(f'SET search_path TO "{schema_name}"'))
                mc.commit()
                cfg = Config(str(API_DIR / "alembic.ini"))
                cfg.set_main_option("script_location", str(API_DIR / "migrations"))
                cfg.attributes["skip_logging_config"] = True
                cfg.attributes["connection"] = mc
                cfg.attributes["target_schema"] = schema_name
                cfg.attributes["database_url"] = scoped_dsn

                command.upgrade(cfg, "20261125_0017")
                mc.commit()
                ver1 = mc.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                assert ver1 == "20261125_0017"

                command.downgrade(cfg, "20261125_0016")
                mc.commit()
                ver2 = mc.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                assert ver2 == "20261125_0016"

                command.upgrade(cfg, "head")
                mc.commit()
                tables_head = set(
                    mc.execute(
                        text(
                            "SELECT table_name FROM information_schema.tables "
                            "WHERE table_schema = :schema"
                        ),
                        {"schema": schema_name},
                    ).scalars()
                )
                assert {
                    "ml_suite_runs",
                    "ml_historical_forecasts",
                    "ml_registry_events",
                    "ml_monitoring_policies",
                }.issubset(tables_head)
        finally:
            mig_engine.dispose()
    finally:
        if schema_name is not None and registry.is_owned(run_id, target, schema_name):
            with admin_engine.connect() as conn:
                drop_owned_test_schema(
                    conn, target=target, registry=registry, run_id=run_id, schema_name=schema_name
                )
        admin_engine.dispose()


def test_model_48_registry_promote_rollback_monitoring_dq_and_rbac_end_to_end(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_test, raw_app = _resolve_test_dsn()
    target = validate_test_database_url(raw_test, raw_app_url=raw_app)
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None

    try:
        with admin_engine.connect() as conn:
            schema_name = create_owned_test_schema(
                conn, target=target, registry=registry, run_id=run_id
            )
        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        mig_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with mig_engine.connect() as mc:
                mc.execute(text(f'SET search_path TO "{schema_name}"'))
                mc.commit()
                cfg = Config(str(API_DIR / "alembic.ini"))
                cfg.set_main_option("script_location", str(API_DIR / "migrations"))
                cfg.attributes["skip_logging_config"] = True
                cfg.attributes["connection"] = mc
                cfg.attributes["target_schema"] = schema_name
                cfg.attributes["database_url"] = scoped_dsn
                command.upgrade(cfg, "head")
                mc.commit()
        finally:
            mig_engine.dispose()

        ns = f"ns_m48_{run_id}"
        lh_dir = tmp_path / "lake"
        meta_dir = tmp_path / "metadata"
        qual_dir = tmp_path / "quality"
        models_dir = tmp_path / "models"
        for d in (lh_dir, meta_dir, qual_dir, models_dir):
            d.mkdir(parents=True, exist_ok=True)

        test_settings = Settings(
            api_env="development",
            sales_default_namespace=ns,
            sales_default_classification="DEMO_SYNTHETIC_DATA",
            lakehouse_dir=lh_dir,
            metadata_dir=meta_dir,
            quality_dir=qual_dir,
            forecast_models_dir=models_dir,
            analytics_source_mode="gold",
            database_url=scoped_dsn,
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
            source_secret_key=secrets.token_hex(32),
            report_email_delivery_enabled=False,
        )
        monkeypatch.setenv("SALES_WORKER_ENABLED", "false")
        monkeypatch.setenv("PLATFORM_JOB_WORKER_ENABLED", "false")

        seed_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(seed_engine) as db:
                u_admin = AuthUser(
                    username="m48_admin",
                    password_hash=hash_password("AdminPass#2026!"),
                    display_name="Quản trị M48",
                    role="admin",
                    is_admin=True,
                    is_active=True,
                    must_change_password=False,
                    location_access_mode="ALL_LOCATIONS",
                )
                u_viewer = AuthUser(
                    username="m48_viewer",
                    password_hash=hash_password("ViewerPass#2026!"),
                    display_name="Người xem M48",
                    role="viewer",
                    is_admin=False,
                    is_active=True,
                    must_change_password=False,
                    location_access_mode="ALL_LOCATIONS",
                )
                u_scoped = AuthUser(
                    username="m48_scoped",
                    password_hash=hash_password("ScopedPass#2026!"),
                    display_name="Quản lý Q1",
                    role="manager",
                    is_admin=False,
                    is_active=True,
                    must_change_password=False,
                    location_access_mode="SCOPED",
                )
                db.add_all([u_admin, u_viewer, u_scoped])
                db.flush()
                admin_id = int(u_admin.id)

                org = OrganizationProfile(
                    source_namespace=ns,
                    business_name="Chuỗi Bán Lẻ M48",
                    default_timezone="Asia/Ho_Chi_Minh",
                    default_currency="VND",
                    reporting_calendar="RETAIL_7DAY",
                    fiscal_year_start_month=1,
                )
                loc_q1 = OrgLocation(
                    public_id="loc_m48q1_01234567",
                    source_namespace=ns,
                    location_code="CN-Q1",
                    location_name="Chi nhánh Quận 1",
                    location_type="STORE",
                    status="ACTIVE",
                    is_system_unknown=False,
                )
                db.add_all([org, loc_q1])
                db.flush()

                db.add_all(
                    [
                        OrgChannelLocationMapping(
                            public_id="map_m48q1_01234567",
                            source_namespace=ns,
                            legacy_channel="Quầy Q1",
                            location_id=int(loc_q1.id),
                            mapping_status="VERIFIED",
                            confidence_basis="MANUAL_VERIFIED",
                            updated_by_user_id=admin_id,
                        ),
                        UserLocationMembership(
                            user_id=int(u_scoped.id),
                            location_id=int(loc_q1.id),
                            source_namespace=ns,
                            is_active=True,
                            granted_by_user_id=admin_id,
                        ),
                    ]
                )

                cat = ProductCategory(
                    public_id="cat_m48drk01234567",
                    source_namespace=ns,
                    name="Đồ uống",
                    normalized_name="đồ uống",
                    sort_order=1,
                    is_active=True,
                )
                db.add(cat)
                db.flush()
                db.add(
                    Product(
                        public_id="prd_m48_0000000001",
                        source_namespace=ns,
                        external_product_id="SP-M48-01",
                        product_name="Cà phê Pha Phin",
                        category_id=int(cat.id),
                        unit="gói",
                        selling_price=Decimal("60000"),
                        cost_price=Decimal("36000"),
                        currency="VND",
                        reorder_point=10,
                        status="ACTIVE",
                        data_classification="DEMO_SYNTHETIC_DATA",
                        created_by_user_id=admin_id,
                        updated_by_user_id=admin_id,
                    )
                )
                db.commit()

                # Seed 135 continuous days ending 2026-11-06 (>= 125 for H=7 and H=14)
                profile = resolve_sales_source_profile(test_settings, None)
                csv_initial = _build_sales_csv(date(2026, 6, 25), 135, order_prefix="INIT")
                _commit_canonical_csv_in_tx(
                    db,
                    settings=test_settings,
                    profile=profile,
                    csv_text=csv_initial,
                    source_filename="init_135d.csv",
                    actor_user_id=admin_id,
                )
                db.commit()
        finally:
            seed_engine.dispose()

        sw = SalesImportWorker(lambda: test_settings)
        while sw.run_once(test_settings):
            pass

        # Train initial active champion R1
        r1 = run_scoped_forecast_suite(
            settings=test_settings,
            models_dir=models_dir,
            scopes=("overall", "location"),
            horizons=(7,),
            targets=("revenue",),
            hgbr_max_iter=20,
            max_workers=1,
            activate_immediately=True,
        )
        r1_id = str(r1["suite_run_id"])

        previous_overrides = app.dependency_overrides.copy()
        app.dependency_overrides[get_settings] = lambda: test_settings
        try:
            with TestClient(app) as client:
                def _login(u: str, p: str) -> dict[str, str]:
                    res = client.post("/api/v1/auth/login", json={"username": u, "password": p})
                    assert res.status_code == 200, res.text
                    return {"Authorization": f"Bearer {res.json()['access_token']}"}

                admin_h = _login("m48_admin", "AdminPass#2026!")
                viewer_h = _login("m48_viewer", "ViewerPass#2026!")
                scoped_h = _login("m48_scoped", "ScopedPass#2026!")

                # 1. Registry auto-syncs R1 as ACTIVE_CHAMPION
                reg_init = client.get("/api/v1/forecast/registry", headers=admin_h)
                assert reg_init.status_code == 200, reg_init.text
                reg_data = reg_init.json()
                assert reg_data["active_suite_run"]["suite_run_id"] == r1_id
                assert reg_data["pending_candidate_count"] == 0

                # 2. Enqueue candidate training (stage_as_candidate=True) -> MUST NOT auto-promote!
                enq_cand = client.post(
                    "/api/v1/forecast/scoped/train",
                    headers=admin_h,
                    json={
                        "scopes": ["overall", "location"],
                        "horizons": [7],
                        "targets": ["revenue"],
                        "stage_as_candidate": True,
                    },
                )
                assert enq_cand.status_code == 202, enq_cand.text
                assert enq_cand.json()["staged_as_candidate"] is True

                pw = PlatformJobWorker(lambda: test_settings)
                assert pw.run_once(test_settings) is True

                reg_after_cand = client.get("/api/v1/forecast/registry", headers=admin_h).json()
                assert reg_after_cand["active_suite_run"]["suite_run_id"] == r1_id
                assert reg_after_cand["pending_candidate_count"] == 1
                r2_item = next(
                    r for r in reg_after_cand["runs"] if r["lifecycle_status"] == "CANDIDATE"
                )
                r2_id = r2_item["suite_run_id"]
                assert r2_item["approval_status"] == "PENDING_REVIEW"

                # 3. Anti-test-peeking guard: clone R2 into R_lucky with worse CV WAPE (0.48) but artificially tiny Holdout WAPE (0.005)
                r2_dir = models_dir / "scoped" / "runs" / r2_id
                r_lucky_id = f"{r2_id}_lucky_test"
                r_lucky_dir = models_dir / "scoped" / "runs" / r_lucky_id
                import shutil

                shutil.copytree(r2_dir, r_lucky_dir)
                lucky_manifest_path = r_lucky_dir / "suite_manifest.json"
                lm = json.loads(lucky_manifest_path.read_text(encoding="utf-8"))
                lm["suite_run_id"] = r_lucky_id
                for sk, sm in lm["slots"].items():
                    if sm.get("status") == "READY":
                        sm["cv_mean_wape"] = 0.48
                        sm["holdout_wape"] = 0.005
                lucky_manifest_path.write_text(json.dumps(lm, indent=2), encoding="utf-8")

                cmp_lucky = client.get(
                    f"/api/v1/forecast/registry/compare?candidate_run_id={r_lucky_id}",
                    headers=admin_h,
                )
                assert cmp_lucky.status_code == 200, cmp_lucky.text
                assert cmp_lucky.json()["promotion_decision"] == "NOT_RECOMMENDED_CV_REGRESSION"

                # Promoting R_lucky without explicit override MUST fail with 409 FAIR_PROTOCOL_CV_REGRESSION!
                prom_lucky_blocked = client.post(
                    f"/api/v1/forecast/registry/runs/{r_lucky_id}/promote",
                    headers=admin_h,
                    json={"reason": "Thử kích hoạt theo holdout thấp", "acknowledge_cv_regression": False},
                )
                assert prom_lucky_blocked.status_code == 409
                assert prom_lucky_blocked.json()["error_code"] == "FAIR_PROTOCOL_CV_REGRESSION"

                # Reject R_lucky cleanly -> promoting rejected run blocked
                rej_res = client.post(
                    f"/api/v1/forecast/registry/runs/{r_lucky_id}/reject",
                    headers=admin_h,
                    json={"reason": "Sai số kiểm chứng lùi kém hơn bản gốc"},
                )
                assert rej_res.status_code == 200
                assert (
                    client.post(
                        f"/api/v1/forecast/registry/runs/{r_lucky_id}/promote",
                        headers=admin_h,
                        json={"reason": "Thử lại", "acknowledge_cv_regression": True},
                    ).status_code
                    == 409
                )

                # 4. Fair comparison & human promotion of valid candidate R2 -> R2 becomes ACTIVE_CHAMPION
                cmp_r2 = client.get(
                    f"/api/v1/forecast/registry/compare?candidate_run_id={r2_id}",
                    headers=admin_h,
                ).json()
                assert cmp_r2["promotion_decision"] == "ELIGIBLE_FOR_HUMAN_PROMOTION"

                prom_r2 = client.post(
                    f"/api/v1/forecast/registry/runs/{r2_id}/promote",
                    headers=admin_h,
                    json={"reason": "Đạt chuẩn đối chiếu đa cửa sổ"},
                )
                assert prom_r2.status_code == 200, prom_r2.text
                assert prom_r2.json()["active_suite_run_id"] == r2_id

                # 5. Atomic Rollback back to R1 (verifying checksum + source alignment & preserving R2)
                rb_r1 = client.post(
                    "/api/v1/forecast/registry/rollback",
                    headers=admin_h,
                    json={"reason": "Khôi phục kiểm thử phiên gốc R1"},
                )
                assert rb_r1.status_code == 200, rb_r1.text
                assert rb_r1.json()["active_suite_run_id"] == r1_id
                assert r2_dir.is_dir()

                # Tamper checksum guard: corrupt 1 byte in R2 slot forecast.json -> promote blocked with 409 ARTIFACT_CHECKSUM_MISMATCH
                r2_manifest = json.loads((r2_dir / "suite_manifest.json").read_text(encoding="utf-8"))
                first_ready_rel = next(
                    v["slot_relpath"]
                    for v in r2_manifest["slots"].values()
                    if v.get("status") == "READY"
                )
                tampered_fc_path = r2_dir / first_ready_rel / "forecast.json"
                orig_fc_bytes = tampered_fc_path.read_bytes()
                tampered_fc_path.write_bytes(orig_fc_bytes + b" ")
                tamper_prom = client.post(
                    f"/api/v1/forecast/registry/runs/{r2_id}/promote",
                    headers=admin_h,
                    json={"reason": "Thử kích hoạt tệp bị sửa"},
                )
                assert tamper_prom.status_code == 409
                assert tamper_prom.json()["error_code"] == "ARTIFACT_CHECKSUM_MISMATCH"
                tampered_fc_path.write_bytes(orig_fc_bytes)
                assert compute_file_sha256(tampered_fc_path)

                # 6. Scheduled retrain with review -> stages CANDIDATE without auto-promoting!
                sched_create = client.post(
                    "/api/v1/forecast/registry/retrain-schedules",
                    headers=admin_h,
                    json={
                        "name": "Huấn luyện dự báo hàng ngày chờ duyệt",
                        "interval_minutes": 60,
                        "scopes": ["overall"],
                        "horizons": [7],
                        "targets": ["revenue"],
                    },
                )
                assert sched_create.status_code == 201, sched_create.text
                sched_pub_id = sched_create.json()["schedule_id"]

                eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
                try:
                    with Session(eng) as s:
                        srow = s.scalar(select(JobSchedule).where(JobSchedule.public_id == sched_pub_id))
                        assert srow is not None
                        srow.next_run_at = datetime.now(timezone.utc) - timedelta(seconds=5)
                        s.commit()
                finally:
                    eng.dispose()

                assert pw.run_once(test_settings) is True
                reg_after_sched = client.get("/api/v1/forecast/registry", headers=admin_h).json()
                assert reg_after_sched["active_suite_run"]["suite_run_id"] == r1_id
                assert reg_after_sched["pending_candidate_count"] >= 1

                # 7. RBAC & ORG-45 Isolation
                assert client.get("/api/v1/forecast/registry", headers=viewer_h).status_code == 200
                assert (
                    client.post(
                        "/api/v1/forecast/registry/rollback",
                        headers=viewer_h,
                        json={"reason": "Viewer không có quyền"},
                    ).status_code
                    == 403
                )
                assert client.get("/api/v1/forecast/registry", headers=scoped_h).status_code == 403
                assert (
                    client.get(
                        "/api/v1/forecast/monitoring?scope_type=overall&horizon=7",
                        headers=scoped_h,
                    ).status_code
                    == 403
                )
                scoped_loc_mon = client.get(
                    "/api/v1/forecast/monitoring?scope_type=location&location_id=loc_m48q1_01234567&horizon=7",
                    headers=scoped_h,
                )
                assert scoped_loc_mon.status_code == 200, scoped_loc_mon.text

                # 8. Monitoring 4-way classification & strict issue-time actuals join + DQ sensitivity (F10-09)
                mon_0 = client.get(
                    "/api/v1/forecast/monitoring?scope_type=overall&target_metric=revenue&horizon=7",
                    headers=admin_h,
                ).json()
                assert mon_0["health_status"] == "AWAITING_ACTUALS"
                assert mon_0["matched_post_cutoff_days"] == 0
                assert mon_0["sufficient_live_window"] is False
                assert len(mon_0["dq_sensitivity"]["perturbation_scenarios"]) == 4

                # Import 3 new post-cutoff days (2026-11-07..2026-11-09): < 7 days -> SOURCE_CHANGED (window insufficient!)
                eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
                try:
                    with Session(eng) as s:
                        profile = resolve_sales_source_profile(test_settings, None)
                        _commit_canonical_csv_in_tx(
                            s,
                            settings=test_settings,
                            profile=profile,
                            csv_text=_build_sales_csv(date(2026, 11, 7), 3, order_prefix="POST3"),
                            source_filename="post_3d.csv",
                            actor_user_id=admin_id,
                        )
                        s.commit()
                finally:
                    eng.dispose()
                while sw.run_once(test_settings):
                    pass

                mon_3 = client.get(
                    "/api/v1/forecast/monitoring?scope_type=overall&target_metric=revenue&horizon=7",
                    headers=admin_h,
                ).json()
                assert mon_3["health_status"] == "SOURCE_CHANGED"
                assert mon_3["matched_post_cutoff_days"] == 3
                assert mon_3["sufficient_live_window"] is False
                for pt in mon_3["live_comparison_points"]:
                    assert pt["cutoff_date"] == "2026-11-06"
                    assert pt["cutoff_date"] < pt["target_date"]

                # Rollback to R2 (which was trained on old 2026-11-06 snapshot) MUST now fail with 409 SOURCE_MISMATCH!
                rb_stale = client.post(
                    f"/api/v1/forecast/registry/runs/{r2_id}/promote",
                    headers=admin_h,
                    json={"reason": "Thử kích hoạt bản cũ sau khi nguồn đổi"},
                )
                assert rb_stale.status_code == 409
                assert rb_stale.json()["error_code"] == "SOURCE_MISMATCH"

                # Import 5 more days (2026-11-10..2026-11-14) with 3.5x demand spike -> full 7-day post-cutoff window degrades!
                eng = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
                try:
                    with Session(eng) as s:
                        profile = resolve_sales_source_profile(test_settings, None)
                        _commit_canonical_csv_in_tx(
                            s,
                            settings=test_settings,
                            profile=profile,
                            csv_text=_build_sales_csv(
                                date(2026, 11, 10), 5, order_prefix="SPIKE5", multiplier=3.5
                            ),
                            source_filename="spike_5d.csv",
                            actor_user_id=admin_id,
                        )
                        s.commit()
                finally:
                    eng.dispose()
                while sw.run_once(test_settings):
                    pass

                mon_7 = client.get(
                    "/api/v1/forecast/monitoring?scope_type=overall&target_metric=revenue&horizon=7",
                    headers=admin_h,
                ).json()
                assert mon_7["matched_post_cutoff_days"] == 7
                assert mon_7["sufficient_live_window"] is True
                assert mon_7["health_status"] == "MODEL_DEGRADATION"
                assert mon_7["live_wape"] > mon_7["reference_holdout_wape"]
                for pt in mon_7["live_comparison_points"]:
                    assert pt["cutoff_date"] == "2026-11-06"
                    assert pt["cutoff_date"] < pt["target_date"]

                hist_ledger = client.get(
                    "/api/v1/forecast/historical?scope_type=overall&target_metric=revenue&horizon=7",
                    headers=admin_h,
                ).json()
                assert len(hist_ledger["batches"]) >= 2
                assert hist_ledger["batches"][0]["realized_days_count"] == 7

                # Verify DATA_FRESHNESS_STALE takes precedence over MODEL_DEGRADATION when freshness SLA breaches!
                from app.data_pipeline.config import PipelinePaths

                snap_now = pin_active_snapshot(test_settings)
                old_pub_time = (datetime.now(timezone.utc) - timedelta(hours=120)).isoformat()
                man_path = PipelinePaths.from_settings(test_settings).published_gold_manifest_path
                man_json = json.loads(man_path.read_text(encoding="utf-8"))
                man_json["published_at"] = old_pub_time
                man_path.write_text(json.dumps(man_json, indent=2), encoding="utf-8")

                # Set freshness policy critical threshold to 24h so 120h snapshot breaches SLA
                fpol_res = client.put(
                    "/api/v1/quality/freshness-policy",
                    headers=admin_h,
                    json={"freshness_warn_hours": 12, "freshness_critical_hours": 24},
                )
                assert fpol_res.status_code == 200, fpol_res.text
                mon_stale = client.get(
                    "/api/v1/forecast/monitoring?scope_type=overall&target_metric=revenue&horizon=7",
                    headers=admin_h,
                ).json()
                assert mon_stale["freshness_status"] == "STALE"
                assert mon_stale["health_status"] == "DATA_FRESHNESS_STALE"
                assert snap_now is not None
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(previous_overrides)
    finally:
        if schema_name is not None and registry.is_owned(run_id, target, schema_name):
            with admin_engine.connect() as conn:
                drop_owned_test_schema(
                    conn, target=target, registry=registry, run_id=run_id, schema_name=schema_name
                )
        admin_engine.dispose()
