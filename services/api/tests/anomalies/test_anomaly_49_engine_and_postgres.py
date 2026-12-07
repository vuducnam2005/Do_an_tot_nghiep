from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import hashlib
from pathlib import Path
import re
from typing import Iterator

from alembic import command
from fastapi.testclient import TestClient
import numpy as np
import pytest
from sqlalchemy import create_engine, inspect, pool, text

from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.anomalies.engine import (
    RawAnomalySeries,
    calibrate_and_benchmark_detectors,
    compute_causal_univariate_scores,
    fit_multivariate_ml_detector,
    run_evaluated_anomaly_scan,
    score_all_methods_on_series,
)
from app.modules.auth.dependencies import require_business_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole
from app.modules.auth.service import hash_password
from app.modules.organization.models import (
    OrgBusinessCalendarDay,
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.sources.models import DataSource, SourceSyncRun
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

_FORBIDDEN_FRAUD_OR_CAUSAL_RE = re.compile(
    r"gian\s*lận|\bfraud\b|lừa\s*đảo|biển\s*thủ|nguyên\s*nhân\s*nhân\s*quả|nguyên\s*nhân\s*chắc\s*chắn",
    re.IGNORECASE,
)

_LOC_Q1_PUB = "loc_anm49q1001122334"
_LOC_Q7_PUB = "loc_anm49q7001122335"


def _make_synthetic_series(n_days: int = 96) -> RawAnomalySeries:
    start = date(2026, 1, 1)
    dates = [start + timedelta(days=i) for i in range(n_days)]
    rng = np.random.default_rng(42)
    rev = np.zeros(n_days, dtype=float)
    ords = np.zeros(n_days, dtype=float)
    qty = np.zeros(n_days, dtype=float)
    for i, d in enumerate(dates):
        weekend_boost = 1.28 if d.weekday() >= 5 else 1.0
        noise = float(rng.normal(0.0, 0.04))
        base_orders = max(12.0, round(30.0 * weekend_boost * (1.0 + noise)))
        base_qty = max(24.0, round(base_orders * 2.2 * (1.0 + noise * 0.5)))
        base_rev = round(base_qty * 95_000.0)
        rev[i] = base_rev
        ords[i] = base_orders
        qty[i] = base_qty
    return RawAnomalySeries(
        scope_type="overall",
        segment_key="ALL",
        segment_label_vi="Toàn hệ thống",
        category_name=None,
        product_public_id=None,
        location_public_id=None,
        dates=dates,
        revenue=rev,
        order_count=ords,
        quantity=qty,
        is_missing_observation=np.zeros(n_days, dtype=bool),
        is_calendar_closed=np.zeros(n_days, dtype=bool),
    )


def test_causal_univariate_and_ml_detectors_have_zero_future_leakage_and_validation_only_tuning() -> None:
    base = _make_synthetic_series(96)
    mutated_future = RawAnomalySeries(
        **{
            **base.__dict__,
            "revenue": base.revenue.copy(),
            "order_count": base.order_count.copy(),
            "quantity": base.quantity.copy(),
        }
    )
    # Inject massive future shock at index 82 (inside Holdout Test split)
    mutated_future.revenue[82] = base.revenue[82] * 55.0
    mutated_future.order_count[82] = base.order_count[82] * 40.0
    mutated_future.quantity[82] = base.quantity[82] * 45.0
    mutated_future.revenue[90] = 0.0

    u_base = compute_causal_univariate_scores(
        base.dates,
        base.revenue,
        base.is_missing_observation,
        base.is_calendar_closed,
        min_scale_floor=5000.0,
    )
    u_mut = compute_causal_univariate_scores(
        mutated_future.dates,
        mutated_future.revenue,
        mutated_future.is_missing_observation,
        mutated_future.is_calendar_closed,
        min_scale_floor=5000.0,
    )

    # Every day strictly before index 82 MUST have identical expectation, scale, and scores!
    assert np.allclose(u_base.expected[:82], u_mut.expected[:82], atol=1e-12)
    assert np.allclose(u_base.scale[:82], u_mut.scale[:82], atol=1e-12)
    assert np.allclose(u_base.baseline_score[:82], u_mut.baseline_score[:82], atol=1e-12)
    assert np.allclose(u_base.cusum_score[:82], u_mut.cusum_score[:82], atol=1e-12)

    ml_base = fit_multivariate_ml_detector(base, train_end_exclusive=58)
    ml_mut = fit_multivariate_ml_detector(mutated_future, train_end_exclusive=58)
    assert ml_base is not None and ml_mut is not None
    sc_base = score_all_methods_on_series(base, ml_base)["revenue"][1]
    sc_mut = score_all_methods_on_series(mutated_future, ml_mut)["revenue"][1]
    for method_name in sc_base:
        assert np.allclose(sc_base[method_name][:82], sc_mut[method_name][:82], atol=1e-12)

    # Thresholds and champion selection MUST be calibrated strictly on Validation (invariant to Holdout Test shocks!)
    champ_1, taus_1, rows_1, _, splits_1, _ = calibrate_and_benchmark_detectors(base)
    champ_2, taus_2, rows_2, _, splits_2, _ = calibrate_and_benchmark_detectors(mutated_future)

    assert splits_1["validation_open_days"] >= 8
    assert splits_1["holdout_test_open_days"] >= 8
    assert splits_1 == splits_2
    assert champ_1 == champ_2
    assert taus_1 == taus_2

    champ_row = next(r for r in rows_1 if r.detector_method == champ_1)
    assert 0.5 <= champ_row.holdout_precision <= 1.0
    assert 0.0 <= champ_row.holdout_false_alert_rate <= 0.15
    assert 0.0 <= champ_row.holdout_detection_delay_days <= 2.0
    assert champ_row.outage_false_drop_rate == 0.0


def _write_benchmark_retail_csv(
    csv_path: Path,
    *,
    missing_dates: set[date],
    closed_dates: set[date],
    spike_date: date,
    drop_date: date,
    mismatch_date: date,
    tail_drop_date: date | None = None,
) -> tuple[date, date]:
    start = date(2026, 1, 1)
    end = start + timedelta(days=99)
    rng = np.random.default_rng(20261125)
    lines = [
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"
    ]
    oid_seq = 1
    cur = start
    while cur <= end:
        if cur in missing_dates or cur in closed_dates:
            cur += timedelta(days=1)
            continue

        mult = 1.25 if cur.weekday() >= 5 else 1.0
        if cur == spike_date:
            mult *= 2.85
        elif cur == drop_date:
            mult *= 0.22
        elif tail_drop_date is not None and cur == tail_drop_date:
            mult *= 0.18

        n_q1 = max(2, int(round(10 * mult + rng.integers(-1, 2))))
        n_q7 = max(2, int(round(8 * mult + rng.integers(-1, 2))))

        if cur == mismatch_date:
            # Multivariate price-volume mismatch: huge quantity at heavily discounted unit price so revenue stays near normal!
            for _ in range(10):
                lines.append(
                    f"OD-{oid_seq:05d},{cur.isoformat()},SKU-CF-01,Cà phê Hạt Rang,Đồ uống,18,18000,CH_Q1"
                )
                oid_seq += 1
            for _ in range(8):
                lines.append(
                    f"OD-{oid_seq:05d},{cur.isoformat()},SKU-BK-01,Bánh Hạnh Nhân,Bánh ngọt,14,15000,CH_Q7"
                )
                oid_seq += 1
            cur += timedelta(days=1)
            continue

        for _ in range(n_q1):
            lines.append(
                f"OD-{oid_seq:05d},{cur.isoformat()},SKU-CF-01,Cà phê Hạt Rang,Đồ uống,3,110000,CH_Q1"
            )
            oid_seq += 1
        for _ in range(n_q7):
            lines.append(
                f"OD-{oid_seq:05d},{cur.isoformat()},SKU-BK-01,Bánh Hạnh Nhân,Bánh ngọt,3,90000,CH_Q7"
            )
            oid_seq += 1
        cur += timedelta(days=1)

    csv_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return start, end


@pytest.mark.postgres_integration
def test_alembic_0018_upgrade_downgrade_roundtrip(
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
            command.upgrade(cfg, "20261125_0018")
            conn.commit()
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            expected_tables = {
                "anomaly_calibration_policies",
                "anomaly_detector_runs",
                "anomaly_events",
                "anomaly_feedback_labels",
            }
            assert expected_tables.issubset(tables_up)

            command.downgrade(cfg, "20261125_0017")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.isdisjoint(tables_down)

            command.upgrade(cfg, "head")
            conn.commit()
            tables_head = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_head)
    finally:
        engine.dispose()


def _seed_user_row(
    settings: Settings,
    *,
    username: str,
    role: UserRole,
    access_mode: str = "ALL_LOCATIONS",
) -> AuthUserPublic:
    with session_scope(settings) as session:
        user = AuthUser(
            username=username,
            display_name=username.replace("_", " ").title(),
            password_hash=hash_password("ValidPass#2026!"),
            role=role,
            is_admin=(role == "admin"),
            is_active=True,
            must_change_password=False,
            location_access_mode=access_mode,
        )
        session.add(user)
        session.commit()
        session.refresh(user)
        return AuthUserPublic(
            id=int(user.id),
            username=user.username,
            display_name=user.display_name,
            role=role,
            is_admin=(role == "admin"),
            is_active=True,
            must_change_password=False,
            location_access_mode=access_mode,  # type: ignore[arg-type]
            permissions=list(ROLE_PERMISSIONS[role]),
        )


@pytest.mark.postgres_integration
def test_anomaly_49_api_outage_gate_feedback_org45_isolation_and_dashboard_d13(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    missing_d1 = date(2026, 2, 18)
    missing_d2 = date(2026, 3, 5)
    holiday_d = date(2026, 2, 25)
    spike_d = date(2026, 3, 18)
    drop_d = date(2026, 3, 24)
    mismatch_d = date(2026, 3, 30)
    tail_drop_d = date(2026, 4, 10)  # last day of the 100-day series

    csv_path = tmp_path / "sales_anomaly_49.csv"
    _write_benchmark_retail_csv(
        csv_path,
        missing_dates={missing_d1, missing_d2},
        closed_dates={holiday_d},
        spike_date=spike_d,
        drop_date=drop_d,
        mismatch_date=mismatch_d,
        tail_drop_date=tail_drop_d,
    )

    ns = "ns_anomaly_49_pg"
    settings = Settings(
        data_source_path=csv_path,
        analytics_source_mode="gold",
        lakehouse_dir=tmp_path / "lakehouse",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace=ns,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        database_url=sales_pg_env.scoped_dsn,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=csv_path, paths=paths)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.5)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        source_namespace=ns,
        source_origin="postgresql_sales",
        snapshot_id="snap_anom49_v1",
        snapshot_version=1,
        min_forecasting_days=30,
    )

    with session_scope(settings) as session:
        loc_q1 = OrgLocation(
            public_id=_LOC_Q1_PUB,
            source_namespace=ns,
            location_code="CN-Q1",
            location_name="Chi nhánh Quận 1",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        loc_q7 = OrgLocation(
            public_id=_LOC_Q7_PUB,
            source_namespace=ns,
            location_code="CN-Q7",
            location_name="Chi nhánh Quận 7",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        session.add_all([loc_q1, loc_q7])
        session.flush()
        loc_q1_id = int(loc_q1.id)

        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_anm49q1001122334",
                    source_namespace=ns,
                    legacy_channel="CH_Q1",
                    location_id=int(loc_q1.id),
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_VERIFIED_STORE",
                ),
                OrgChannelLocationMapping(
                    public_id="map_anm49q7001122335",
                    source_namespace=ns,
                    legacy_channel="CH_Q7",
                    location_id=int(loc_q7.id),
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_VERIFIED_STORE",
                ),
                OrgBusinessCalendarDay(
                    public_id="cal_anm49hol00112233",
                    source_namespace=ns,
                    location_id=None,
                    calendar_date=holiday_d,
                    day_status="HOLIDAY",
                    label="Nghỉ kiểm kê toàn hệ thống",
                ),
            ]
        )
        session.commit()

    admin_user = _seed_user_row(settings, username="anom_admin", role="admin")
    viewer_user = _seed_user_row(settings, username="anom_viewer", role="viewer")
    scoped_analyst = _seed_user_row(
        settings, username="anom_q1_analyst", role="analyst", access_mode="SCOPED"
    )
    scoped_manager = _seed_user_row(
        settings, username="anom_q1_manager", role="manager", access_mode="SCOPED"
    )

    with session_scope(settings) as session:
        session.add_all(
            [
                UserLocationMembership(
                    user_id=scoped_analyst.id,
                    location_id=loc_q1_id,
                    source_namespace=ns,
                    is_active=True,
                ),
                UserLocationMembership(
                    user_id=scoped_manager.id,
                    location_id=loc_q1_id,
                    source_namespace=ns,
                    is_active=True,
                ),
            ]
        )
        session.commit()

    prev_overrides = app.dependency_overrides.copy()
    try:
        app.dependency_overrides[get_settings] = lambda: settings
        app.dependency_overrides[require_business_user] = lambda: admin_user

        with TestClient(app) as client:
            # 1. Initial overview auto-bootstraps detector run, isolates missing days & holidays, and detects genuine events
            ov_res = client.get("/api/v1/anomalies/overview")
            assert ov_res.status_code == 200, ov_res.text
            ov = ov_res.json()
            assert ov["protocol_version"] == "causal-anomaly-eval-v1"
            assert ov["detector_run_id"].startswith("arun_")
            assert ov["pipeline_gate"]["suppressed_missing_days_count"] == 2
            assert ov["pipeline_gate"]["suppressed_calendar_closed_days_count"] >= 1
            assert ov["counts"]["total_events"] >= 3

            # Missing days & closed holiday MUST NEVER be flagged as business anomalies!
            flagged_dates = {it["peak_date"] for it in ov["items"]}
            assert missing_d1.isoformat() not in flagged_dates
            assert missing_d2.isoformat() not in flagged_dates
            assert holiday_d.isoformat() not in flagged_dates

            # Genuine open-day spike, open-day drop, and tail drop ARE detected when pipeline is healthy
            overall_rev_dates = {
                it["peak_date"]: it
                for it in ov["items"]
                if it["scope_type"] == "overall" and it["metric_id"] == "revenue"
            }
            assert spike_d.isoformat() in overall_rev_dates
            assert overall_rev_dates[spike_d.isoformat()]["direction"] == "SPIKE"
            assert drop_d.isoformat() in overall_rev_dates
            assert overall_rev_dates[drop_d.isoformat()]["direction"] == "DROP"
            assert tail_drop_d.isoformat() in overall_rev_dates

            # Anti-fraud / anti-causality guardrail check across all items
            for item in ov["items"]:
                blob = " ".join(
                    [
                        item["headline_vi"],
                        item["summary_vi"],
                        item["guardrail_note_vi"],
                        *item["inspection_suggestions"],
                    ]
                )
                assert not _FORBIDDEN_FRAUD_OR_CAUSAL_RE.search(blob)

            # 2. Verify reference artifact checksum on disk & evaluation metrics
            ev_res = client.get("/api/v1/anomalies/evaluation")
            assert ev_res.status_code == 200
            ev_body = ev_res.json()
            run_id_1 = ev_body["active_run"]["detector_run_id"]
            sha_expected = ev_body["active_run"]["artifact_sha256"]
            ref_file = (
                settings.forecast_models_dir
                / ns
                / "anomalies"
                / "runs"
                / run_id_1
                / "detector_reference.json"
            )
            assert ref_file.is_file()
            assert hashlib.sha256(ref_file.read_bytes()).hexdigest() == sha_expected
            assert len(ev_body["method_comparisons"]) == 4
            assert ev_body["active_run"]["outage_false_drop_rate"] == 0.0

            # 3. Simulate pipeline sync outage -> trailing drop MUST be suppressed by pipeline health gate!
            with session_scope(settings) as session:
                ds = DataSource(
                    public_id="src_anm49out00112233",
                    source_namespace=ns,
                    name="Nguồn bán hàng POS",
                    connector_type="MANUAL_FILE",
                    status="ACTIVE",
                    data_classification="DEMO_SYNTHETIC_DATA",
                )
                session.add(ds)
                session.flush()
                failed_sync = SourceSyncRun(
                    public_id="srun_anm49fail011223",
                    source_id=int(ds.id),
                    source_namespace=ns,
                    trigger_type="SCHEDULED",
                    status="FAILED",
                    records_fetched=0,
                    records_committed=0,
                    error_message="Mất kết nối máy chủ đồng bộ cuối ngày",
                    started_at=datetime.now(timezone.utc),
                    finished_at=datetime.now(timezone.utc),
                )
                session.add(failed_sync)
                session.commit()

            ov_outage = client.get("/api/v1/anomalies/overview").json()
            assert ov_outage["pipeline_gate"]["gate_status"] == "OUTAGE_OR_HALTED"
            assert ov_outage["pipeline_gate"]["suppressed_pipeline_drop_count"] >= 1
            outage_overall_dates = {
                it["peak_date"]
                for it in ov_outage["items"]
                if it["scope_type"] == "overall" and it["metric_id"] == "revenue"
            }
            # Trailing drop suppressed during outage while historical open-day spike remains preserved!
            assert tail_drop_d.isoformat() not in outage_overall_dates
            assert spike_d.isoformat() in outage_overall_dates

            # Recover sync status -> healthy gate restored
            with session_scope(settings) as session:
                ds_id = session.scalar(
                    text(f'SELECT id FROM "{sales_pg_env.schema_name}".data_sources LIMIT 1')
                )
                ok_sync = SourceSyncRun(
                    public_id="srun_anm49succ011224",
                    source_id=int(ds_id),
                    source_namespace=ns,
                    trigger_type="MANUAL",
                    status="SUCCEEDED",
                    records_fetched=120,
                    records_committed=120,
                    started_at=datetime.now(timezone.utc) + timedelta(seconds=5),
                    finished_at=datetime.now(timezone.utc) + timedelta(seconds=6),
                )
                session.add(ok_sync)
                session.commit()

            ov_recovered = client.get("/api/v1/anomalies/overview").json()
            spike_event = next(
                it
                for it in ov_recovered["items"]
                if it["scope_type"] == "overall" and it["peak_date"] == spike_d.isoformat()
            )
            drop_event = next(
                it
                for it in ov_recovered["items"]
                if it["scope_type"] == "overall" and it["peak_date"] == drop_d.isoformat()
            )

            # 4. Event detail + Human feedback submission + durability across policy recalibration
            det_res = client.get(f"/api/v1/anomalies/events/{spike_event['event_id']}")
            assert det_res.status_code == 200
            assert len(det_res.json()["context_series"]) >= 5

            fb_res1 = client.post(
                f"/api/v1/anomalies/events/{spike_event['event_id']}/feedback",
                json={
                    "verdict": "CONFIRMED_ANOMALY",
                    "note": "Chiến dịch ưu đãi doanh nghiệp lớn trong ngày.",
                },
            )
            assert fb_res1.status_code == 200
            assert fb_res1.json()["feedback"]["verdict"] == "CONFIRMED_ANOMALY"

            fb_res2 = client.post(
                f"/api/v1/anomalies/events/{drop_event['event_id']}/feedback",
                json={
                    "verdict": "FALSE_ALARM",
                    "note": "Cửa hàng bảo trì hệ thống điện buổi sáng đã báo trước.",
                },
            )
            assert fb_res2.status_code == 200

            # FALSE_ALARM is excluded from trend_markers while CONFIRMED_ANOMALY stays!
            ov_after_fb = client.get(
                "/api/v1/anomalies/overview?scope_type=overall&metric_id=revenue"
            ).json()
            marker_dates = {m["date"] for m in ov_after_fb["trend_markers"]}
            assert spike_d.isoformat() in marker_dates
            assert drop_d.isoformat() not in marker_dates

            # Policy update triggers a new run, and human feedback survives via episode_fingerprint!
            pol_res = client.put(
                "/api/v1/anomalies/policy",
                json={
                    "sensitivity_mode": "SENSITIVE",
                    "max_validation_false_alert_rate": 0.06,
                },
            )
            assert pol_res.status_code == 200
            pol_body = pol_res.json()
            assert pol_body["policy"]["sensitivity_mode"] == "SENSITIVE"
            assert pol_body["empirical_feedback"]["reviewed_total"] == 2
            assert pol_body["empirical_feedback"]["confirmed_anomaly_count"] == 1
            assert pol_body["empirical_feedback"]["false_alarm_count"] == 1
            assert pol_body["empirical_feedback"]["empirical_precision"] == 0.5
            assert pol_body["empirical_feedback"]["empirical_false_alarm_rate"] == 0.5

            # 5. Dashboard D13 snapshot capture includes sanitized anomaly_summary
            snap_res = client.post(
                "/api/v1/dashboard/snapshots",
                json={
                    "snapshot_title": "Bản chụp điều hành kèm D13 bất thường",
                    "widgets": [
                        {"widget_id": "kpi_summary_strip", "visible": True, "size": "full"},
                        {"widget_id": "anomaly_summary", "visible": True, "size": "half"},
                    ],
                    "share_mode": "PRIVATE",
                },
            )
            assert snap_res.status_code == 201, snap_res.text
            assert "anomaly_summary" in snap_res.json()["captured_widgets"]
            assert snap_res.json()["captured_widgets"]["anomaly_summary"]["total_events"] >= 1

            # 6. Viewer RBAC: read allowed, feedback/scan/policy forbidden (403)
            app.dependency_overrides[require_business_user] = lambda: viewer_user
            assert client.get("/api/v1/anomalies/overview").status_code == 200
            assert client.get("/api/v1/anomalies/evaluation").status_code == 200
            assert (
                client.post(
                    f"/api/v1/anomalies/events/{spike_event['event_id']}/feedback",
                    json={"verdict": "CONFIRMED_ANOMALY"},
                ).status_code
                == 403
            )
            assert client.post("/api/v1/anomalies/runs/scan", json={}).status_code == 403
            assert (
                client.put(
                    "/api/v1/anomalies/policy", json={"sensitivity_mode": "BALANCED"}
                ).status_code
                == 403
            )

            # 7. ORG-45 SCOPED analyst (Q1 only): isolated to Q1 location events, 403 on overall/category/product/Q7!
            app.dependency_overrides[require_business_user] = lambda: scoped_analyst
            sc_ov = client.get("/api/v1/anomalies/overview")
            assert sc_ov.status_code == 200
            sc_items = sc_ov.json()["items"]
            assert len(sc_items) >= 1
            assert all(
                it["scope_type"] == "location" and it["location_id"] == _LOC_Q1_PUB
                for it in sc_items
            )

            assert (
                client.get("/api/v1/anomalies/overview?scope_type=overall").status_code
                == 403
            )
            assert (
                client.get("/api/v1/anomalies/overview?scope_type=category").status_code
                == 403
            )
            assert (
                client.get("/api/v1/anomalies/overview?scope_type=product").status_code
                == 403
            )
            assert (
                client.get(
                    f"/api/v1/anomalies/overview?location_id={_LOC_Q7_PUB}"
                ).status_code
                == 403
            )
            # Accessing or labelling an overall event is strictly denied for SCOPED analyst
            assert (
                client.get(f"/api/v1/anomalies/events/{spike_event['event_id']}").status_code
                == 403
            )
            assert (
                client.post(
                    f"/api/v1/anomalies/events/{spike_event['event_id']}/feedback",
                    json={"verdict": "CONFIRMED_ANOMALY"},
                ).status_code
                == 403
            )
            # Labelling a permitted Q1 location event succeeds!
            q1_ev_id = sc_items[0]["event_id"]
            q1_fb = client.post(
                f"/api/v1/anomalies/events/{q1_ev_id}/feedback",
                json={"verdict": "KNOWN_BUSINESS_EVENT", "note": "Khuyến mãi khai trương quầy Q1."},
            )
            assert q1_fb.status_code == 200

            # 8. SCOPED manager cannot recalibrate or change org-wide policy (403 LOCATION_ACCESS_DENIED)
            app.dependency_overrides[require_business_user] = lambda: scoped_manager
            assert client.post("/api/v1/anomalies/runs/scan", json={}).status_code == 403
            assert (
                client.put(
                    "/api/v1/anomalies/policy", json={"sensitivity_mode": "CONSERVATIVE"}
                ).status_code
                == 403
            )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev_overrides)
