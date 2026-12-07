"""PostgreSQL integration & mathematical verification tests for FORECAST-65
(Hierarchical Reconciliation, Quantile/Intermittent/Cold-Start/Ensembles, Non-Causal Attribution & Segment Bias)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import re
import secrets

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import numpy as np
import pytest
from sqlalchemy import create_engine, func, pool, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.main import app
from app.ml.research_models import (
    MlAdvancedExperimentCandidate,
    MlAdvancedExperimentRun,
    MlFeatureAttributionItem,
    MlFeatureAttributionRun,
    MlHierarchyReconciliationNode,
    MlHierarchyReconciliationRun,
    MlSegmentBiasRow,
    MlSegmentBiasRun,
)
from app.ml.research_service import (
    _READONLY_WORKSPACE_CACHE,
    compute_causal_croston_classic,
    compute_causal_tsb_rate,
    compute_pinball_loss,
    enforce_monotone_non_crossing_quantiles,
    fit_convex_ensemble_weights,
    hamilton_largest_remainder_round,
    mint_wls_reconcile_matrix,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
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


def _build_multi_hierarchy_sales_csv(start_date: date, num_days: int = 140) -> str:
    """Deterministic multi-category, multi-branch (+ unmapped channel), smooth + intermittent + cold-start CSV."""
    rng = np.random.default_rng(20261126)
    lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    mature_skus = [
        ("SP-F65-01", "Cà phê Rang Xay Đặc Biệt", "Đồ uống", 65000, "Quầy Q1", "smooth"),
        ("SP-F65-02", "Trà Ô Long Nhài", "Đồ uống", 48000, "Quầy Q3", "smooth"),
        ("SP-F65-03", "Sữa Hạt Hạnh Nhân", "Đồ uống", 52000, "Quầy Q1", "erratic"),
        ("SP-F65-04", "Gạo Thơm ST25 Túi 5Kg", "Thực phẩm khô", 165000, "Quầy Q1", "smooth"),
        ("SP-F65-05", "Mì Ý Lúa Mạch Cứng", "Thực phẩm khô", 42000, "Quầy Q3", "smooth"),
        ("SP-F65-06", "Hạt Điều Rang Củi Hộp Quà", "Thực phẩm khô", 210000, "Quầy Q1", "intermittent"),
        ("SP-F65-07", "Bộ Ấm Pha Trà Gốm Sứ", "Đồ uống", 290000, "Sàn TMĐT Chưa Gán", "intermittent"),
    ]
    for day_idx in range(num_days):
        d = start_date + timedelta(days=day_idx)
        ds = d.isoformat()
        is_wknd = d.weekday() >= 5
        for p_idx, (pid, pname, cat, price, chan, mode) in enumerate(mature_skus):
            if mode == "intermittent":
                # Active roughly 30% of days (>= 35 active days over 140 days -> ADI ~ 3.3 >= 1.32)
                if (day_idx + p_idx * 3) % 3 != 0:
                    continue
                qty = int(rng.integers(2, 7))
            elif mode == "erratic":
                qty = int((18 if is_wknd else 6) + rng.integers(1, 10))
            else:
                qty = int((14 if is_wknd else 8) + (day_idx % 3) + (p_idx % 2))
            lines.append(
                f"F65-{day_idx:03d}-{p_idx},{ds},{pid},{pname},{cat},{qty},{price},{chan}"
            )

        # Brand-new cold-start SKU launched only in the final 12 days (< 93 minimum_required_days for H=7!)
        if day_idx >= num_days - 12:
            lines.append(
                f"F65-COLD-{day_idx:03d},{ds},SP-COLD-08,Nước Ép Lựu Mới Mở Bán,Đồ uống,5,55000,Quầy Q1"
            )
    return "\n".join(lines) + "\n"


def test_migration_0035_downgrade_and_upgrade_roundtrip() -> None:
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

                command.upgrade(cfg, "20261126_0035")
                mc.commit()
                ver1 = mc.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                assert ver1 == "20261126_0035"

                command.downgrade(cfg, "20261126_0034")
                mc.commit()
                ver2 = mc.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
                assert ver2 == "20261126_0034"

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
                expected_tables = {
                    "ml_hierarchy_reconciliation_runs",
                    "ml_hierarchy_reconciliation_nodes",
                    "ml_advanced_experiment_runs",
                    "ml_advanced_experiment_candidates",
                    "ml_feature_attribution_runs",
                    "ml_feature_attribution_items",
                    "ml_segment_bias_runs",
                    "ml_segment_bias_rows",
                }
                assert expected_tables.issubset(tables_head)

                # Verify hard DB CheckConstraint: is_causal_claim MUST be FALSE
                with Session(mig_engine) as db:
                    bad_attr = MlFeatureAttributionRun(
                        public_id="fatr_bad_causal0001",
                        source_namespace="ns_guard",
                        attribution_code="bad_causal_1",
                        scope_type="overall",
                        segment_key="ALL",
                        target_metric="revenue",
                        horizon=7,
                        snapshot_id="snap_1",
                        data_fingerprint="fp_1",
                        evaluated_model_type="ridge",
                        attribution_method="PERMUTATION",
                        shap_toolchain_status="NOT_INSTALLED",
                        validation_status="VALIDATED",
                        is_causal_claim=True,
                        disclaimer_vi="Test",
                    )
                    db.add(bad_attr)
                    with pytest.raises(IntegrityError):
                        db.flush()
                    db.rollback()
        finally:
            mig_engine.dispose()
    finally:
        if schema_name is not None and registry.is_owned(run_id, target, schema_name):
            with admin_engine.connect() as conn:
                drop_owned_test_schema(
                    conn, target=target, registry=registry, run_id=run_id, schema_name=schema_name
                )
        admin_engine.dispose()


def test_mathematical_reconciliation_monotone_quantiles_and_intermittent_decay() -> None:
    # 1. MinT-WLS exact cross-sectional coherence + non-negativity projection + integer Hamilton rounding
    # Hierarchy: TOTAL (row 0), 2 Categories (rows 1,2), 2 Stores (rows 3,4), 4 bottom cells (rows 5..8)
    S = np.array(
        [
            [1, 1, 1, 1],  # TOTAL
            [1, 1, 0, 0],  # Cat A
            [0, 0, 1, 1],  # Cat B
            [1, 0, 1, 0],  # Store 1
            [0, 1, 0, 1],  # Store 2
            [1, 0, 0, 0],  # b0: Cat A, Store 1
            [0, 1, 0, 0],  # b1: Cat A, Store 2
            [0, 0, 1, 0],  # b2: Cat B, Store 1
            [0, 0, 0, 1],  # b3: Cat B, Store 2
        ],
        dtype=float,
    )
    # Deliberately incoherent base forecasts across 3 steps (including near-zero bottom that could go negative)
    Y_hat = np.array(
        [
            [1000.0, 1205.0, 950.0],
            [700.0, 800.0, 600.0],
            [450.0, 500.0, 410.0],
            [620.0, 720.0, 580.0],
            [310.0, 400.0, 320.0],
            [610.0, 700.0, 590.0],
            [2.0, 5.0, 1.0],
            [20.0, 30.0, 10.0],
            [380.0, 430.0, 360.0],
        ],
        dtype=float,
    )
    variances = np.array([25.0, 16.0, 16.0, 20.0, 20.0, 9.0, 9.0, 9.0, 9.0], dtype=float)
    Y_tilde, B_tilde = mint_wls_reconcile_matrix(S, Y_hat, variances)

    assert np.all(B_tilde >= 0.0)
    assert np.all(Y_tilde >= 0.0)
    assert np.allclose(Y_tilde, S @ B_tilde, atol=0.0)
    # Exact category & store additivity at every step
    assert np.allclose(Y_tilde[0, :], Y_tilde[1, :] + Y_tilde[2, :], atol=0.0)
    assert np.allclose(Y_tilde[0, :], Y_tilde[3, :] + Y_tilde[4, :], atol=0.0)

    rounded_vec = hamilton_largest_remainder_round(np.array([33.33, 33.34, 33.33]), target_integer_total=100)
    assert int(np.sum(rounded_vec)) == 100
    assert list(rounded_vec.astype(int)) == [33, 34, 33]

    # 2. Quantile crossing guard & Pinball Loss weak improvement under monotone rearrangement
    y_true = np.array([[100.0, 120.0, 80.0], [90.0, 110.0, 70.0]])
    q10_bad = np.array([[130.0, -15.0, 95.0], [105.0, 120.0, 85.0]])
    q50_bad = np.array([[100.0, 110.0, 85.0], [95.0, 100.0, 75.0]])
    q90_bad = np.array([[80.0, 105.0, 70.0], [85.0, 90.0, 60.0]])

    q10_ok, q50_ok, q90_ok, cross_before, cross_after = enforce_monotone_non_crossing_quantiles(
        q10_bad, q50_bad, q90_bad
    )
    assert cross_before > 0
    assert cross_after == 0
    assert np.all(q10_ok >= 0.0)
    assert np.all(q10_ok <= q50_ok)
    assert np.all(q50_ok <= q90_ok)

    # Rearrangement theorem: average pinball loss after sorting non-negative quantiles <= raw clipped quantiles
    raw_loss = (
        compute_pinball_loss(y_true, np.maximum(0.0, q10_bad), 0.10)
        + compute_pinball_loss(y_true, np.maximum(0.0, q50_bad), 0.50)
        + compute_pinball_loss(y_true, np.maximum(0.0, q90_bad), 0.90)
    ) / 3.0
    fixed_loss = (
        compute_pinball_loss(y_true, q10_ok, 0.10)
        + compute_pinball_loss(y_true, q50_ok, 0.50)
        + compute_pinball_loss(y_true, q90_ok, 0.90)
    ) / 3.0
    assert fixed_loss <= raw_loss + 1e-6

    # 3. Simplex convex ensemble weights & TSB obsolescence probability decay
    y_val = np.array([[10.0, 20.0], [15.0, 25.0], [12.0, 22.0]])
    p_exact = y_val.copy()
    p_noisy = y_val + 40.0
    w = fit_convex_ensemble_weights([p_exact, p_noisy], y_val)
    assert np.all(w >= 0.0)
    assert abs(float(np.sum(w)) - 1.0) < 1e-7
    assert w[0] > 0.95

    obs_dying = np.array([12.0, 0.0, 10.0, 0.0, 14.0] + [0.0] * 20, dtype=float)
    croston_rate = compute_causal_croston_classic(obs_dying)
    tsb_rate = compute_causal_tsb_rate(obs_dying)
    assert 0.0 <= tsb_rate < croston_rate


def test_forecast_65_workspace_reconciliation_cold_start_attribution_rbac_and_org45_e2e(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _READONLY_WORKSPACE_CACHE.clear()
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

        ns = f"ns_f65_{run_id}"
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
                    username="f65_admin",
                    password_hash=hash_password("AdminPass#2026!"),
                    display_name="Quản trị F65",
                    role="admin",
                    is_admin=True,
                    is_active=True,
                    must_change_password=False,
                    location_access_mode="ALL_LOCATIONS",
                )
                u_viewer = AuthUser(
                    username="f65_viewer",
                    password_hash=hash_password("ViewerPass#2026!"),
                    display_name="Người xem F65",
                    role="viewer",
                    is_admin=False,
                    is_active=True,
                    must_change_password=False,
                    location_access_mode="ALL_LOCATIONS",
                )
                u_scoped = AuthUser(
                    username="f65_scoped_q1",
                    password_hash=hash_password("ScopedPass#2026!"),
                    display_name="Quản lý Quận 1",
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
                    business_name="Chuỗi Bán Lẻ F65",
                    default_timezone="Asia/Ho_Chi_Minh",
                    default_currency="VND",
                    reporting_calendar="RETAIL_7DAY",
                    fiscal_year_start_month=1,
                )
                loc_q1 = OrgLocation(
                    public_id="loc_f65q1_01234567",
                    source_namespace=ns,
                    location_code="CN-Q1",
                    location_name="Chi nhánh Quận 1",
                    location_type="STORE",
                    status="ACTIVE",
                    is_system_unknown=False,
                )
                loc_q3 = OrgLocation(
                    public_id="loc_f65q3_01234567",
                    source_namespace=ns,
                    location_code="CN-Q3",
                    location_name="Chi nhánh Quận 3",
                    location_type="STORE",
                    status="ACTIVE",
                    is_system_unknown=False,
                )
                db.add_all([org, loc_q1, loc_q3])
                db.flush()

                db.add_all(
                    [
                        OrgChannelLocationMapping(
                            public_id="map_f65q1_01234567",
                            source_namespace=ns,
                            legacy_channel="Quầy Q1",
                            location_id=int(loc_q1.id),
                            mapping_status="VERIFIED",
                            confidence_basis="MANUAL_VERIFIED",
                            updated_by_user_id=admin_id,
                        ),
                        OrgChannelLocationMapping(
                            public_id="map_f65q3_01234567",
                            source_namespace=ns,
                            legacy_channel="Quầy Q3",
                            location_id=int(loc_q3.id),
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

                cat_drink = ProductCategory(
                    public_id="cat_f65drk01234567",
                    source_namespace=ns,
                    name="Đồ uống",
                    normalized_name="đồ uống",
                    sort_order=1,
                    is_active=True,
                )
                cat_food = ProductCategory(
                    public_id="cat_f65fod01234567",
                    source_namespace=ns,
                    name="Thực phẩm khô",
                    normalized_name="thực phẩm khô",
                    sort_order=2,
                    is_active=True,
                )
                db.add_all([cat_drink, cat_food])
                db.flush()

                db.add(
                    Product(
                        public_id="prd_f65_cold000001",
                        source_namespace=ns,
                        external_product_id="SP-COLD-08",
                        product_name="Nước Ép Lựu Mới Mở Bán",
                        category_id=int(cat_drink.id),
                        unit="chai",
                        selling_price=Decimal("55000"),
                        cost_price=Decimal("32000"),
                        currency="VND",
                        reorder_point=8,
                        status="ACTIVE",
                        data_classification="DEMO_SYNTHETIC_DATA",
                        created_by_user_id=admin_id,
                        updated_by_user_id=admin_id,
                    )
                )
                db.commit()

                profile = resolve_sales_source_profile(test_settings, None)
                csv_140d = _build_multi_hierarchy_sales_csv(date(2026, 6, 15), num_days=140)
                _commit_canonical_csv_in_tx(
                    db,
                    settings=test_settings,
                    profile=profile,
                    csv_text=csv_140d,
                    source_filename="f65_hierarchy_140d.csv",
                    actor_user_id=admin_id,
                )
                db.commit()
        finally:
            seed_engine.dispose()

        sw = SalesImportWorker(lambda: test_settings)
        while sw.run_once(test_settings):
            pass

        app.dependency_overrides[get_settings] = lambda: test_settings
        try:
            with TestClient(app) as client:
                def _login(username: str, pwd: str) -> dict[str, str]:
                    resp = client.post("/api/v1/auth/login", json={"username": username, "password": pwd})
                    assert resp.status_code == 200, resp.text
                    tok = resp.json()["access_token"]
                    return {"Authorization": f"Bearer {tok}"}

                h_admin = _login("f65_admin", "AdminPass#2026!")
                h_viewer = _login("f65_viewer", "ViewerPass#2026!")
                h_scoped = _login("f65_scoped_q1", "ScopedPass#2026!")

                # 1. Read-only workspace for overall revenue H=7
                ws_res = client.get(
                    "/api/v1/forecast/research/workspace?scope_type=overall&target_metric=revenue&horizon=7",
                    headers=h_viewer,
                )
                assert ws_res.status_code == 200, ws_res.text
                ws = ws_res.json()
                assert ws["status"] == "READY"
                assert ws["persistence_state"] == "COMPUTED_LIVE_READONLY"
                assert ws["is_demo"] is True

                rec = ws["reconciliation"]
                assert rec is not None
                assert rec["validation_status"] == "VALIDATED"
                assert rec["additivity_status"] == "COHERENT_EXACT"
                assert rec["post_reconciliation_max_gap"] == 0.0
                assert rec["non_negative_verified"] is True
                assert rec["unmapped_channel_share"] > 0.0

                tot_node = next(n for n in rec["nodes"] if n["hierarchy_level"] == "TOTAL")
                cat_nodes = [n for n in rec["nodes"] if n["hierarchy_level"] == "CATEGORY"]
                store_nodes = [n for n in rec["nodes"] if n["hierarchy_level"] == "STORE"]
                assert abs(sum(n["reconciled_forecast_total"] for n in cat_nodes) - tot_node["reconciled_forecast_total"]) <= 1e-6
                assert abs(sum(n["reconciled_forecast_total"] for n in store_nodes) - tot_node["reconciled_forecast_total"]) <= 1e-6

                # Check all 4 separated experiments
                tracks = {e["track_code"]: e for e in ws["experiments"]}
                assert set(tracks.keys()) == {
                    "QUANTILE_PROBABILISTIC",
                    "INTERMITTENT_SPARSE",
                    "COLD_START_SHORT_HISTORY",
                    "VALIDATION_WEIGHTED_ENSEMBLE",
                }
                q_track = tracks["QUANTILE_PROBABILISTIC"]
                assert q_track["validation_status"] == "VALIDATED"
                assert q_track["quantile_crossing_after_count"] == 0
                for cand in q_track["candidates"]:
                    for pt in cand["sample_points"]:
                        assert 0.0 <= pt["q10"] <= pt["q50"] <= pt["q90"]

                i_track = tracks["INTERMITTENT_SPARSE"]
                assert i_track["validation_status"] == "VALIDATED"
                assert i_track["evaluated_series_count"] >= 2

                # Check non-causal feature attribution & 5-dim segment bias
                attr = ws["feature_attribution"]
                assert attr["is_causal_claim"] is False
                assert attr["validation_status"] == "VALIDATED"
                assert len(attr["items"]) >= 10

                bias_dims = {r["segment_dimension"] for r in ws["segment_bias"]["rows"]}
                assert bias_dims == {"category", "location", "demand_regime", "day_type", "horizon_step"}
                cold_regime_row = next(
                    r for r in ws["segment_bias"]["rows"]
                    if r["segment_dimension"] == "demand_regime" and r["segment_key"] == "cold_start"
                )
                assert cold_regime_row["validation_status"] == "NOT_VALIDATED"
                assert cold_regime_row["bias_status"] == "NOT_VALIDATED"

                # 2. Honest NOT_VALIDATED for H=30 (140 observed days < 231 required days!)
                ws_h30 = client.get(
                    "/api/v1/forecast/research/workspace?scope_type=overall&target_metric=revenue&horizon=30",
                    headers=h_admin,
                )
                assert ws_h30.status_code == 200
                d_h30 = ws_h30.json()
                assert d_h30["status"] == "INSUFFICIENT_DATA"
                assert d_h30["reconciliation"]["validation_status"] == "NOT_VALIDATED"
                for exp in d_h30["experiments"]:
                    assert exp["validation_status"] == "NOT_VALIDATED"
                assert d_h30["feature_attribution"]["validation_status"] == "NOT_VALIDATED"

                # 3. Honest NOT_VALIDATED for live Cold-Start SKU (12 days < 93 days for H=7)
                ws_cold = client.get(
                    "/api/v1/forecast/research/workspace?scope_type=product&product_id=SP-COLD-08&target_metric=quantity&horizon=7",
                    headers=h_admin,
                )
                assert ws_cold.status_code == 200
                d_cold = ws_cold.json()
                assert d_cold["status"] == "INSUFFICIENT_DATA"
                cold_tracks = {e["track_code"]: e for e in d_cold["experiments"]}
                assert cold_tracks["COLD_START_SHORT_HISTORY"]["validation_status"] == "NOT_VALIDATED"
                assert cold_tracks["QUANTILE_PROBABILISTIC"]["validation_status"] == "NOT_VALIDATED"

                # 4. Distinct order_count non-additivity honesty
                ws_orders = client.get(
                    "/api/v1/forecast/research/workspace?scope_type=overall&target_metric=order_count&horizon=7",
                    headers=h_admin,
                )
                assert ws_orders.status_code == 200
                assert ws_orders.json()["reconciliation"]["additivity_status"] == "NON_ADDITIVE_DISTINCT_ORDERS"

                # 5. RBAC & Persistence via POST /api/v1/forecast/research/run
                denied_viewer = client.post(
                    "/api/v1/forecast/research/run",
                    headers=h_viewer,
                    json={"scope_type": "overall", "target_metric": "revenue", "horizon": 7},
                )
                assert denied_viewer.status_code == 403

                saved_res = client.post(
                    "/api/v1/forecast/research/run",
                    headers=h_admin,
                    json={"scope_type": "overall", "target_metric": "revenue", "horizon": 7},
                )
                assert saved_res.status_code == 201, saved_res.text
                saved_body = saved_res.json()
                assert saved_body["status"] == "PERSISTED"
                assert saved_body["workspace"]["persistence_state"] == "PERSISTED_SNAPSHOT"

                # Verify canonical active_model.json & active_scoped_suite.json were NEVER created/touched
                assert not (models_dir / "active_model.json").exists()
                assert not (models_dir / "scoped" / "active_scoped_suite.json").exists()

                # Verify 3NF persistence in PostgreSQL
                verify_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
                try:
                    with Session(verify_engine) as vdb:
                        assert int(vdb.scalar(select(func.count()).select_from(MlHierarchyReconciliationRun)) or 0) == 1
                        assert int(vdb.scalar(select(func.count()).select_from(MlHierarchyReconciliationNode)) or 0) >= 6
                        assert int(vdb.scalar(select(func.count()).select_from(MlAdvancedExperimentRun)) or 0) == 4
                        assert int(vdb.scalar(select(func.count()).select_from(MlAdvancedExperimentCandidate)) or 0) >= 10
                        assert int(vdb.scalar(select(func.count()).select_from(MlFeatureAttributionRun)) or 0) == 1
                        assert int(vdb.scalar(select(func.count()).select_from(MlFeatureAttributionItem)) or 0) >= 10
                        assert int(vdb.scalar(select(func.count()).select_from(MlSegmentBiasRun)) or 0) == 1
                        assert int(vdb.scalar(select(func.count()).select_from(MlSegmentBiasRow)) or 0) >= 8
                finally:
                    verify_engine.dispose()

                # 6. Overview summary endpoint for D05/D06/D12
                ov_res = client.get(
                    "/api/v1/forecast/research/overview-summary?scope_type=overall&target_metric=revenue&horizon=7",
                    headers=h_viewer,
                )
                assert ov_res.status_code == 200, ov_res.text
                ov = ov_res.json()
                assert ov["coherence_status"] == "COHERENT_RECONCILED"
                assert ov["probabilistic_status"] == "QUANTILE_MONOTONE_VALIDATED"
                assert ov["quantile_crossing_after_count"] == 0
                assert ov["is_causal_claim"] is False

                # 7. ORG-45 Branch Isolation for scoped manager (assigned ONLY to loc_f65q1_01234567)
                assert (
                    client.get(
                        "/api/v1/forecast/research/workspace?scope_type=overall&target_metric=revenue&horizon=7",
                        headers=h_scoped,
                    ).status_code
                    == 403
                )
                assert (
                    client.get(
                        "/api/v1/forecast/research/workspace?scope_type=location&location_id=loc_f65q3_01234567&target_metric=revenue&horizon=7",
                        headers=h_scoped,
                    ).status_code
                    == 403
                )
                ok_scoped = client.get(
                    "/api/v1/forecast/research/workspace?scope_type=location&location_id=loc_f65q1_01234567&target_metric=revenue&horizon=7",
                    headers=h_scoped,
                )
                assert ok_scoped.status_code == 200, ok_scoped.text
                sc_ws = ok_scoped.json()
                assert sc_ws["location_access_mode"] == "SCOPED"
                assert sc_ws["reconciliation"] is None
                loc_bias_ids = [
                    r["location_id"]
                    for r in sc_ws["segment_bias"]["rows"]
                    if r["segment_dimension"] == "location"
                ]
                assert loc_bias_ids == ["loc_f65q1_01234567"]
        finally:
            app.dependency_overrides.pop(get_settings, None)
    finally:
        if schema_name is not None and registry.is_owned(run_id, target, schema_name):
            with admin_engine.connect() as conn:
                drop_owned_test_schema(
                    conn, target=target, registry=registry, run_id=run_id, schema_name=schema_name
                )
        admin_engine.dispose()
