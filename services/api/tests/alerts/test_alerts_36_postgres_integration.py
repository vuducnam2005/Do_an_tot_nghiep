from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from email.message import EmailMessage
from pathlib import Path
import re

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text

from app.core.config import Settings, get_settings
from app.db.session import session_scope
from app.main import app
from app.ml.registry_models import MlSuiteRun
from app.modules.alerts.models import AlertEvent
from app.modules.alerts.schemas import ChannelDispatchCheckRequest
from app.modules.alerts.service import (
    DEFAULT_ALERT_RULES,
    dispatch_alert_channel_check,
    sanitize_alert_text_vi,
)
from app.modules.anomalies.models import AnomalyDetectorRun, AnomalyEvent
from app.modules.auth.dependencies import get_current_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole
from app.modules.auth.service import hash_password
from app.modules.jobs.models import PlatformJob
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import InventoryItem, Product, ProductCategory
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

_LOC_Q1 = "loc_alrt36q100112233"
_LOC_Q3 = "loc_alrt36q300112244"

_BANNED_TERMS_RE = re.compile(
    r"\b(Bronze|Silver|Gold|DuckDB|Parquet|PostgreSQL|FastAPI|Backend|WAPE|MAE|RMSE|Holdout|SKU|AOV|KPI|pipeline|manifest|lineage|model|demo|synthetic|mock)\b|giả lập|dữ liệu mẫu|gian lận",
    re.IGNORECASE,
)


def test_sanitize_alert_text_and_rule_defaults_unit() -> None:
    cleaned = sanitize_alert_text_vi(
        "Backend FastAPI phát hiện Gold Parquet DuckDB có WAPE vượt ngưỡng trên Holdout Test cho Mã SKU (AOV) demo."
    )
    assert not _BANNED_TERMS_RE.search(cleaned), f"Leaked banned term in: {cleaned}"
    # A product name is never rewritten, even when it holds one of those words
    for name in ("Cà phê Nescafé Gold 100g", "Bánh Silver Model hộp 200g", "Trà Gold Model A"):
        assert name in sanitize_alert_text_vi(f"{name} tại Cơ sở Phố Xốm chỉ đủ bán ~2 ngày")

    available_codes = {r.rule_code for r in DEFAULT_ALERT_RULES if r.capability_status == "AVAILABLE"}
    awaiting_codes = {
        r.rule_code for r in DEFAULT_ALERT_RULES if r.capability_status == "AWAITING_SOURCE_MODULE"
    }
    assert "ANOMALY_HIGH_IMPACT" in available_codes
    assert "LOW_STOCK_PRIORITY" in available_codes
    assert "DATA_QUALITY_AND_PIPELINE" in available_codes
    assert "FORECAST_DRIFT_AND_REVIEW" in available_codes
    assert awaiting_codes == {"PURCHASE_ORDER_OVERDUE", "RETURN_SPIKE_ALERT"}
    for r in DEFAULT_ALERT_RULES:
        if r.capability_status == "AWAITING_SOURCE_MODULE":
            assert r.is_enabled is False


@pytest.mark.postgres_integration
def test_alembic_0019_upgrade_downgrade_roundtrip(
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
            command.upgrade(cfg, "20261125_0019")
            conn.commit()
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            expected_tables = {
                "alert_rule_configs",
                "alert_events",
                "alert_user_states",
                "alert_operational_tasks",
                "alert_operational_task_events",
                "alert_channel_preferences",
                "alert_channel_delivery_logs",
            }
            assert expected_tables.issubset(tables_up)

            command.downgrade(cfg, "20261125_0018")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.isdisjoint(tables_down)

            command.upgrade(cfg, "head")
            conn.commit()
            tables_head = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_head)
    finally:
        engine.dispose()


def _seed_user(
    settings: Settings,
    *,
    username: str,
    role: UserRole,
    access_mode: str = "ALL_LOCATIONS",
) -> AuthUserPublic:
    with session_scope(settings) as session:
        u = AuthUser(
            username=username,
            display_name=username.replace(".", " ").title(),
            password_hash=hash_password("ValidPass#2026!"),
            role=role,
            is_admin=(role == "admin"),
            is_active=True,
            must_change_password=False,
            location_access_mode=access_mode,
        )
        session.add(u)
        session.commit()
        session.refresh(u)
        return AuthUserPublic(
            id=int(u.id),
            username=u.username,
            display_name=u.display_name,
            role=role,
            is_admin=(role == "admin"),
            is_active=True,
            must_change_password=False,
            location_access_mode=access_mode,  # type: ignore[arg-type]
            permissions=list(ROLE_PERMISSIONS[role]),
        )


@pytest.mark.postgres_integration
def test_alerts_36_inbox_dedupe_snooze_ack_vs_resolved_tasks_worker_channels_and_org45(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    ns = "ns_alerts_36_pg"
    settings = Settings(
        data_source_path=tmp_path / "empty.csv",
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
        report_email_delivery_enabled=False,
        report_smtp_host="",
        report_smtp_sender="",
    )

    admin_user = _seed_user(settings, username="admin.alerts", role="admin")
    manager_all = _seed_user(settings, username="manager.all", role="manager")
    manager_q1 = _seed_user(
        settings, username="manager.q1", role="manager", access_mode="SCOPED"
    )
    analyst_q1 = _seed_user(
        settings, username="analyst.q1", role="analyst", access_mode="SCOPED"
    )
    analyst_q3 = _seed_user(
        settings, username="analyst.q3", role="analyst", access_mode="SCOPED"
    )
    viewer_user = _seed_user(settings, username="viewer.alerts", role="viewer")

    now = datetime.now(timezone.utc)

    with session_scope(settings) as session:
        loc_q1 = OrgLocation(
            public_id=_LOC_Q1,
            source_namespace=ns,
            location_code="CN-Q1",
            location_name="Chi nhánh Quận 1",
            location_type="STORE",
            status="ACTIVE",
        )
        loc_q3 = OrgLocation(
            public_id=_LOC_Q3,
            source_namespace=ns,
            location_code="CN-Q3",
            location_name="Chi nhánh Quận 3",
            location_type="STORE",
            status="ACTIVE",
        )
        session.add_all([loc_q1, loc_q3])
        session.flush()

        session.add_all(
            [
                UserLocationMembership(
                    user_id=manager_q1.id,
                    location_id=loc_q1.id,
                    source_namespace=ns,
                    is_active=True,
                ),
                UserLocationMembership(
                    user_id=analyst_q1.id,
                    location_id=loc_q1.id,
                    source_namespace=ns,
                    is_active=True,
                ),
                UserLocationMembership(
                    user_id=analyst_q3.id,
                    location_id=loc_q3.id,
                    source_namespace=ns,
                    is_active=True,
                ),
            ]
        )

        # Seed active AnomalyDetectorRun + 3 AnomalyEvents (overall, CN-Q1, CN-Q3)
        arun = AnomalyDetectorRun(
            public_id="arun_0123456789abcdef0001",
            source_namespace=ns,
            detector_run_id="arun_test_alerts_36",
            protocol_version="causal-anomaly-eval-v1",
            detector_version="anomaly-ensemble-v1.0",
            lifecycle_status="ACTIVE",
            trigger_type="MANUAL",
            snapshot_id="snap_alrt_36",
            gold_run_id="gold_alrt_36",
            data_fingerprint="fp_alrt_36",
            data_classification="DEMO_SYNTHETIC_DATA",
            currency="VND",
            champion_detector="hybrid_calibrated_champion",
            baseline_detector="seasonal_mad_baseline",
            sensitivity_mode="BALANCED",
            validation_threshold=2.2,
            baseline_validation_threshold=2.5,
            holdout_precision=0.88,
            holdout_recall=0.82,
            holdout_f1=0.85,
            holdout_false_alert_rate=0.02,
            holdout_detection_delay_days=0.0,
            outage_false_drop_rate=0.0,
            pipeline_gate_status="HEALTHY",
            detected_events_count=3,
            benchmark_json="{}",
            gate_diagnostics_json="{}",
        )
        session.add(arun)
        session.flush()

        session.add_all(
            [
                AnomalyEvent(
                    public_id="aevt_0123456789abcdef0101",
                    source_namespace=ns,
                    detector_run_pk=arun.id,
                    detector_run_id=arun.detector_run_id,
                    snapshot_id="snap_alrt_36",
                    episode_fingerprint="ep_overall_rev_drop_01",
                    scope_type="overall",
                    segment_key="ALL",
                    segment_label_vi="Toàn hệ thống",
                    metric_id="revenue",
                    unit_code="VND",
                    anomaly_kind="SEASONAL_DROP",
                    direction="DROP",
                    severity="HIGH",
                    detector_method="hybrid_calibrated_champion",
                    start_date=date(2026, 4, 8),
                    end_date=date(2026, 4, 8),
                    peak_date=date(2026, 4, 8),
                    duration_days=1,
                    observed_value=12_000_000.0,
                    expected_value=32_000_000.0,
                    expected_lower=26_000_000.0,
                    expected_upper=38_000_000.0,
                    impact_delta=-20_000_000.0,
                    cumulative_impact_delta=-20_000_000.0,
                    impact_pct=-62.5,
                    anomaly_score=4.8,
                    calibrated_threshold=2.2,
                    headline_vi="Doanh thu toàn hệ thống giảm mạnh so với kỳ vọng mùa vụ",
                    summary_vi="Cần kiểm tra lưu lượng đơn hàng và quầy thu ngân.",
                    guardrail_note_vi="Gợi ý vận hành, không kết luận nguyên nhân.",
                    evidence_json="{}",
                    inspection_suggestions_json="[]",
                    context_series_json="[]",
                ),
                AnomalyEvent(
                    public_id="aevt_0123456789abcdef0102",
                    source_namespace=ns,
                    detector_run_pk=arun.id,
                    detector_run_id=arun.detector_run_id,
                    snapshot_id="snap_alrt_36",
                    episode_fingerprint="ep_loc_q1_spike_02",
                    scope_type="location",
                    segment_key=_LOC_Q1,
                    segment_label_vi="Chi nhánh Quận 1",
                    location_public_id=_LOC_Q1,
                    metric_id="order_count",
                    unit_code="ORDERS",
                    anomaly_kind="SEASONAL_SPIKE",
                    direction="SPIKE",
                    severity="HIGH",
                    detector_method="hybrid_calibrated_champion",
                    start_date=date(2026, 4, 9),
                    end_date=date(2026, 4, 9),
                    peak_date=date(2026, 4, 9),
                    duration_days=1,
                    observed_value=240.0,
                    expected_value=95.0,
                    expected_lower=75.0,
                    expected_upper=115.0,
                    impact_delta=145.0,
                    cumulative_impact_delta=145.0,
                    impact_pct=152.6,
                    anomaly_score=5.1,
                    calibrated_threshold=2.2,
                    headline_vi="Số đơn hàng tại Chi nhánh Quận 1 tăng vọt bất thường",
                    summary_vi="Kiểm tra tồn kho tại quầy Quận 1 để tránh đứt hàng.",
                    guardrail_note_vi="Gợi ý vận hành.",
                    evidence_json="{}",
                    inspection_suggestions_json="[]",
                    context_series_json="[]",
                ),
                AnomalyEvent(
                    public_id="aevt_0123456789abcdef0103",
                    source_namespace=ns,
                    detector_run_pk=arun.id,
                    detector_run_id=arun.detector_run_id,
                    snapshot_id="snap_alrt_36",
                    episode_fingerprint="ep_loc_q3_drop_03",
                    scope_type="location",
                    segment_key=_LOC_Q3,
                    segment_label_vi="Chi nhánh Quận 3",
                    location_public_id=_LOC_Q3,
                    metric_id="revenue",
                    unit_code="VND",
                    anomaly_kind="SEASONAL_DROP",
                    direction="DROP",
                    severity="MEDIUM",
                    detector_method="hybrid_calibrated_champion",
                    start_date=date(2026, 4, 9),
                    end_date=date(2026, 4, 9),
                    peak_date=date(2026, 4, 9),
                    duration_days=1,
                    observed_value=8_500_000.0,
                    expected_value=19_000_000.0,
                    expected_lower=15_000_000.0,
                    expected_upper=23_000_000.0,
                    impact_delta=-10_500_000.0,
                    cumulative_impact_delta=-10_500_000.0,
                    impact_pct=-55.2,
                    anomaly_score=3.4,
                    calibrated_threshold=2.2,
                    headline_vi="Doanh thu tại Chi nhánh Quận 3 giảm sâu",
                    summary_vi="Rà soát ca bán hàng tại Quận 3.",
                    guardrail_note_vi="Gợi ý vận hành.",
                    evidence_json="{}",
                    inspection_suggestions_json="[]",
                    context_series_json="[]",
                ),
            ]
        )

        # Seed low-stock ProductCategory + Product + InventoryItem
        cat = ProductCategory(
            public_id="cat_0123456789abcdef",
            source_namespace=ns,
            name="Thực phẩm",
            normalized_name="thuc pham",
            is_active=True,
        )
        session.add(cat)
        session.flush()
        prod = Product(
            public_id="prd_0123456789abcdef01",
            source_namespace=ns,
            external_product_id="SP-GAO-01",
            product_name="Gạo thơm túi 5kg",
            category_id=cat.id,
            selling_price=Decimal("145000.00"),
            cost_price=Decimal("112000.00"),
            currency="VND",
            unit="túi",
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

        # Seed failed PlatformJob (DATA_QUALITY_AND_PIPELINE -> data_quality:view)
        session.add(
            PlatformJob(
                public_id="pjob_0123456789abcdef9999",
                source_namespace=ns,
                job_type="REPORT_SNAPSHOT",
                trigger_type="SCHEDULED",
                target_ref="daily_revenue",
                status="FAILED",
                checkpoint="EXECUTING",
                attempt_count=3,
                max_attempts=3,
                error_code="REPORT_FAILED",
                error_message="Không thể tạo bản chụp báo cáo do thiếu nguồn dữ liệu.",
                created_at=now - timedelta(hours=2),
            )
        )

        # Seed pending candidate MlSuiteRun (FORECAST_DRIFT_AND_REVIEW -> forecasting:view)
        session.add(
            MlSuiteRun(
                public_id="mlrn_0123456789abcdef01",
                source_namespace=ns,
                suite_run_id="suite_cand_alrt_36",
                run_kind="SCOPED_SUITE",
                lifecycle_status="CANDIDATE",
                approval_status="PENDING_REVIEW",
                trigger_type="SCHEDULED",
                snapshot_id="snap_alrt_36",
                data_fingerprint="fp_alrt_36",
                data_classification="DEMO_SYNTHETIC_DATA",
                currency="VND",
                manifest_relpath="scoped/runs/suite_cand_alrt_36/suite_manifest.json",
                manifest_sha256="a" * 64,
                ready_slots_count=12,
                insufficient_slots_count=0,
                trained_at=now - timedelta(hours=1),
            )
        )
        session.commit()

    active_actor: dict[str, AuthUserPublic] = {"user": admin_user}
    previous_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    app.dependency_overrides[get_current_user] = lambda: active_actor["user"]

    try:
        with TestClient(app) as client:
            # 1. Initial bootstrap via D01 inbox/summary & workspace
            sum_res = client.get("/api/v1/alerts/inbox/summary")
            assert sum_res.status_code == 200, sum_res.text
            assert sum_res.headers.get("cache-control") == "no-store"
            sum_data = sum_res.json()
            # 3 anomalies + 1 low-stock + 1 failed job + 1 candidate suite = 6 alerts
            assert sum_data["unread_count"] == 6
            assert sum_data["active_open_count"] == 6
            assert sum_data["snoozed_count"] == 0
            for item in sum_data["items"]:
                assert not _BANNED_TERMS_RE.search(item["headline_vi"])
                assert not _BANNED_TERMS_RE.search(item["summary_vi"])

            ws_res = client.get("/api/v1/alerts/workspace")
            assert ws_res.status_code == 200
            ws_data = ws_res.json()
            assert len(ws_data["rules"]) == 9

            # 2. Unbuilt-module guard: cannot enable PURCHASE_ORDER_OVERDUE or RETURN_SPIKE_ALERT
            unbuilt_res = client.put(
                "/api/v1/alerts/rules/PURCHASE_ORDER_OVERDUE",
                json={"is_enabled": True},
            )
            assert unbuilt_res.status_code == 409
            assert unbuilt_res.json()["error_code"] == "ALERT_SOURCE_NOT_IMPLEMENTED"

            # Valid rule config update works
            upd_rule = client.put(
                "/api/v1/alerts/rules/ANOMALY_HIGH_IMPACT",
                json={"cooldown_minutes": 180, "dedupe_window_hours": 48},
            )
            assert upd_rule.status_code == 200
            assert upd_rule.json()["cooldown_minutes"] == 180

            # 3. Idempotent re-evaluation (direct API + PlatformJobWorker ALERT_EVALUATION)
            ev1 = client.post("/api/v1/alerts/evaluate", json={})
            assert ev1.status_code == 200
            ev1_data = ev1.json()
            assert ev1_data["created_events_count"] == 0
            assert ev1_data["deduplicated_existing_count"] == 6
            assert ev1_data["skipped_unbuilt_rules_count"] == 2

            enq_job = client.post(
                "/api/v1/jobs",
                json={"job_type": "ALERT_EVALUATION", "idempotency_key": "alrt-eval-job-1"},
            )
            assert enq_job.status_code == 201, enq_job.text
            worker = PlatformJobWorker(lambda: settings)
            assert worker.run_once(settings) is True

            # Verify unread_count did NOT inflate after 2 repeated scans!
            sum_after_scans = client.get("/api/v1/alerts/inbox/summary").json()
            assert sum_after_scans["unread_count"] == 6
            q1_alert = next(
                a for a in ws_data["alerts"] if a["location_public_id"] == _LOC_Q1
            )
            q3_alert = next(
                a for a in ws_data["alerts"] if a["location_public_id"] == _LOC_Q3
            )
            dq_alert = next(
                a for a in ws_data["alerts"] if a["source_domain"] == "DATA_QUALITY"
            )

            # 4. Per-user READ & SNOOZE are isolated from other users and from ACK/RESOLVED
            read_res = client.post(
                f"/api/v1/alerts/events/{q1_alert['alert_id']}/read",
                json={"is_read": True},
            )
            assert read_res.status_code == 200
            assert read_res.json()["is_read"] is True
            assert client.get("/api/v1/alerts/inbox/summary").json()["unread_count"] == 5

            # Manager still sees all 6 unread!
            active_actor["user"] = manager_all
            assert client.get("/api/v1/alerts/inbox/summary").json()["unread_count"] == 6
            active_actor["user"] = admin_user

            # Snooze unread q3_alert -> unread_count drops to 4, snoozed_count == 1
            snooze_res = client.post(
                f"/api/v1/alerts/events/{q3_alert['alert_id']}/snooze",
                json={"snooze_minutes": 120, "reason": "Đợi chốt ca chiều"},
            )
            assert snooze_res.status_code == 200
            assert snooze_res.json()["is_snoozed"] is True
            sum_snoozed = client.get("/api/v1/alerts/inbox/summary").json()
            assert sum_snoozed["unread_count"] == 4
            assert sum_snoozed["snoozed_count"] == 1

            # Unsnooze (snooze_minutes = 0) restores it immediately
            unsnooze_res = client.post(
                f"/api/v1/alerts/events/{q3_alert['alert_id']}/snooze",
                json={"snooze_minutes": 0},
            )
            assert unsnooze_res.status_code == 200
            assert unsnooze_res.json()["is_snoozed"] is False
            assert client.get("/api/v1/alerts/inbox/summary").json()["unread_count"] == 5

            # 5. ACK != RESOLVED + Cooldown after RESOLVE
            active_actor["user"] = analyst_q1
            ack_res = client.post(
                f"/api/v1/alerts/events/{q1_alert['alert_id']}/triage",
                json={"action": "ACKNOWLEDGE", "note": "Đang kiểm tra quầy thu ngân Quận 1"},
            )
            assert ack_res.status_code == 200
            assert ack_res.json()["lifecycle_status"] == "ACKNOWLEDGED"
            # Analyst cannot RESOLVE (requires alerts:manage)
            forbid_res = client.post(
                f"/api/v1/alerts/events/{q1_alert['alert_id']}/triage",
                json={"action": "RESOLVE", "note": "Thử đóng"},
            )
            assert forbid_res.status_code == 403

            # Admin resolves dq_alert -> suppressed during cooldown on immediate rescan!
            active_actor["user"] = admin_user
            resolve_dq = client.post(
                f"/api/v1/alerts/events/{dq_alert['alert_id']}/triage",
                json={"action": "RESOLVE", "note": "Đã kiểm tra lại lịch chụp báo cáo"},
            )
            assert resolve_dq.status_code == 200
            assert resolve_dq.json()["lifecycle_status"] == "RESOLVED"

            rescan_cooldown = client.post("/api/v1/alerts/evaluate", json={}).json()
            assert rescan_cooldown["created_events_count"] == 0
            assert rescan_cooldown["suppressed_cooldown_count"] >= 1

            # Age the resolved alert past dedupe_window_hours + cooldown_minutes -> episode 2 opens!
            with session_scope(settings) as session:
                dq_row = session.scalar(
                    select(AlertEvent).where(AlertEvent.public_id == dq_alert["alert_id"])
                )
                assert dq_row is not None
                past_ts = now - timedelta(hours=36)
                dq_row.first_seen_at = past_ts
                dq_row.resolved_at = past_ts
                dq_row.updated_at = past_ts
                session.commit()

            rescan_after_window = client.post("/api/v1/alerts/evaluate", json={}).json()
            assert rescan_after_window["created_events_count"] == 1

            # 6. Task creation, assignee branch validation, OPEN -> IN_PROGRESS -> RESOLVED & history
            # Reject assigning viewer
            bad_viewer_task = client.post(
                "/api/v1/alerts/tasks",
                json={
                    "title": "Kiểm kê kho Quận 1",
                    "assignee_user_id": viewer_user.id,
                    "alert_id": q1_alert["alert_id"],
                },
            )
            assert bad_viewer_task.status_code == 422

            # Reject assigning analyst_q3 to CN Quận 1 task!
            bad_branch_task = client.post(
                "/api/v1/alerts/tasks",
                json={
                    "title": "Kiểm kê kho Quận 1",
                    "assignee_user_id": analyst_q3.id,
                    "alert_id": q1_alert["alert_id"],
                },
            )
            assert bad_branch_task.status_code == 422

            # Valid task creation assigned to analyst_q1 on q3_alert? Wait: q1_alert!
            create_task_res = client.post(
                "/api/v1/alerts/tasks",
                json={
                    "title": "Điều phối bổ sung quầy thu ngân Quận 1",
                    "description": "Kiểm tra số đơn tăng cao và bổ sung hàng kệ chính.",
                    "priority": "CRITICAL",
                    "assignee_user_id": analyst_q1.id,
                    "due_date": (now.date() - timedelta(days=1)).isoformat(),  # overdue!
                    "alert_id": q1_alert["alert_id"],
                },
            )
            assert create_task_res.status_code == 201, create_task_res.text
            task_item = create_task_res.json()
            task_id = task_item["task_id"]
            assert task_item["status"] == "OPEN"
            assert task_item["is_overdue"] is True
            assert task_item["source_link_path"] == "/anomalies?event_id=aevt_0123456789abcdef0102"
            assert len(task_item["events"]) == 1
            assert task_item["events"][0]["event_type"] == "CREATED"

            # Assigned analyst_q1 progresses task OPEN -> IN_PROGRESS -> adds note -> RESOLVED
            active_actor["user"] = analyst_q1
            prog_res = client.patch(
                f"/api/v1/alerts/tasks/{task_id}",
                json={"status": "IN_PROGRESS", "note": "Đã mở thêm 1 quầy thu ngân phụ"},
            )
            assert prog_res.status_code == 200
            assert prog_res.json()["status"] == "IN_PROGRESS"

            note_res = client.post(
                f"/api/v1/alerts/tasks/{task_id}/notes",
                json={"note": "Tồn kho gạo và nước uống tại kệ Quận 1 vẫn đủ bán hết ca tối"},
            )
            assert note_res.status_code == 200
            assert len(note_res.json()["events"]) == 3

            done_res = client.patch(
                f"/api/v1/alerts/tasks/{task_id}",
                json={"status": "RESOLVED", "note": "Đã cân bằng lưu lượng đơn hàng ổn định"},
            )
            assert done_res.status_code == 200
            done_data = done_res.json()
            assert done_data["status"] == "RESOLVED"
            assert done_data["is_overdue"] is False
            assert [e["event_type"] for e in done_data["events"]] == [
                "CREATED",
                "STATUS_CHANGED",
                "NOTE_ADDED",
                "STATUS_CHANGED",
            ]
            # Notice linked alert is STILL ACKNOWLEDGED (not silently resolved until manager closes alert!)
            assert done_data["alert_lifecycle_status"] == "ACKNOWLEDGED"

            # 7. ORG-45 SCOPED branch isolation (manager_q1 only sees CN Quận 1!)
            active_actor["user"] = manager_q1
            q1_ws = client.get("/api/v1/alerts/workspace")
            assert q1_ws.status_code == 200
            q1_ws_data = q1_ws.json()
            assert len(q1_ws_data["alerts"]) == 1
            assert q1_ws_data["alerts"][0]["location_public_id"] == _LOC_Q1
            assert len(q1_ws_data["tasks"]) == 1
            assert q1_ws_data["tasks"][0]["location_public_id"] == _LOC_Q1

            # Cross-branch filter/triage/task/global-rule all return 403 LOCATION_ACCESS_DENIED
            assert (
                client.get(f"/api/v1/alerts/workspace?location_id={_LOC_Q3}").status_code == 403
            )
            assert (
                client.post(
                    f"/api/v1/alerts/events/{q3_alert['alert_id']}/triage",
                    json={"action": "ACKNOWLEDGE"},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/alerts/tasks",
                    json={"title": "Việc ngoài phạm vi", "location_public_id": _LOC_Q3},
                ).status_code
                == 403
            )
            assert (
                client.put(
                    "/api/v1/alerts/rules/ANOMALY_HIGH_IMPACT",
                    json={"cooldown_minutes": 30},
                ).status_code
                == 403
            )

            # 8. Viewer RBAC: sees permitted alerts (no DATA_QUALITY!), can mark own read, cannot mutate shared tasks/alerts
            active_actor["user"] = viewer_user
            v_ws = client.get("/api/v1/alerts/workspace")
            assert v_ws.status_code == 200
            v_domains = {a["source_domain"] for a in v_ws.json()["alerts"]}
            assert "DATA_QUALITY" not in v_domains
            assert (
                client.post(f"/api/v1/alerts/inbox/read-all").status_code == 200
            )
            assert client.get("/api/v1/alerts/inbox/summary").json()["unread_count"] == 0
            assert (
                client.post(
                    f"/api/v1/alerts/events/{q1_alert['alert_id']}/triage",
                    json={"action": "ACKNOWLEDGE"},
                ).status_code
                == 403
            )
            assert (
                client.post("/api/v1/alerts/tasks", json={"title": "Không đủ quyền"}).status_code
                == 403
            )

            # 9. Fail-closed Email & Mobile delivery adapters (never fake notification sent!)
            active_actor["user"] = admin_user
            web_disp = client.post(
                "/api/v1/alerts/channels/test-dispatch",
                json={"channel": "WEB_INBOX", "alert_id": q1_alert["alert_id"]},
            )
            assert web_disp.status_code == 200
            assert web_disp.json()["delivery_status"] == "DELIVERED_IN_APP"

            mob_pref = client.put(
                "/api/v1/alerts/channels/preferences",
                json={"mobile_push_enabled": True},
            )
            assert mob_pref.status_code == 409
            assert mob_pref.json()["error_code"] == "MOBILE_DEVICE_NOT_REGISTERED"

            mob_disp = client.post(
                "/api/v1/alerts/channels/test-dispatch",
                json={"channel": "MOBILE_PUSH"},
            )
            assert mob_disp.status_code == 200
            assert mob_disp.json()["delivery_status"] == "BLOCKED_NO_DEVICE_TOKEN"

            email_unopted = client.post(
                "/api/v1/alerts/channels/test-dispatch",
                json={"channel": "EMAIL_SMTP"},
            )
            assert email_unopted.status_code == 200
            assert email_unopted.json()["delivery_status"] == "SKIPPED_NOT_OPTED_IN"

            opt_in_res = client.put(
                "/api/v1/alerts/channels/preferences",
                json={
                    "email_address": "ops.lead@retail.local",
                    "email_enabled": True,
                    "email_min_severity": "WARNING",
                },
            )
            assert opt_in_res.status_code == 200
            assert opt_in_res.json()["email_enabled"] is True

            email_blocked = client.post(
                "/api/v1/alerts/channels/test-dispatch",
                json={"channel": "EMAIL_SMTP", "alert_id": q1_alert["alert_id"]},
            )
            assert email_blocked.status_code == 200
            assert email_blocked.json()["delivery_status"] == "BLOCKED_PROVIDER_DISABLED"

            # Verify injected SMTP adapter contract when SMTP config is explicitly enabled
            sent_messages: list[EmailMessage] = []
            smtp_enabled_settings = Settings(
                **{
                    **settings.__dict__,
                    "report_email_delivery_enabled": True,
                    "report_smtp_host": "smtp.internal.local",
                    "report_smtp_sender": "alerts@retail.local",
                }
            )
            with session_scope(smtp_enabled_settings) as smtp_session:
                sent_log = dispatch_alert_channel_check(
                    smtp_session,
                    settings=smtp_enabled_settings,
                    current_user=admin_user,
                    payload=ChannelDispatchCheckRequest(
                        channel="EMAIL_SMTP",
                        alert_id=q1_alert["alert_id"],
                    ),
                    smtp_sender=lambda _s, msg: sent_messages.append(msg),
                )
                assert sent_log.delivery_status == "SENT_SMTP"
                assert sent_log.recipient_redacted == "op***@retail.local"
                assert len(sent_messages) == 1
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)


@pytest.mark.postgres_integration
def test_alerts_36_with_published_gold_snapshot_evaluates_revenue_decline_and_product_alerts(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    from app.data_pipeline.aggregation.gold import build_and_publish_gold
    from app.data_pipeline.config import PipelinePaths
    from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
    from app.data_pipeline.transformation.silver import transform_bronze_to_silver
    from app.modules.alerts.service import run_alert_evaluation_scan

    csv_path = tmp_path / "sales_decline.csv"
    rows = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
    start_d = date(2026, 3, 1)
    for offset in range(14):
        d = start_d + timedelta(days=offset)
        # First 7 days high revenue (qty=10), next 7 days -50% drop (qty=5)
        qty = 10 if offset < 7 else 5
        rows.append(
            f"ORD-{offset:03d},{d.isoformat()},SP-01,Gạo ST25,Thực phẩm,{qty},150000,CH_Q1"
        )
    csv_path.write_text("\n".join(rows) + "\n", encoding="utf-8")

    ns = "ns_alerts_36_gold"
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
        snapshot_id="snap_alrt36_gold_01",
        snapshot_version=1,
        min_forecasting_days=7,
    )

    with session_scope(settings) as session:
        cat = ProductCategory(
            public_id="cat_alrt36_gold01",
            source_namespace=ns,
            name="Thực phẩm",
            normalized_name="thuc pham",
            is_active=True,
        )
        session.add(cat)
        session.flush()
        prod = Product(
            public_id="prd_alrt36_gold01",
            source_namespace=ns,
            external_product_id="SP-01",
            product_name="Gạo ST25",
            category_id=cat.id,
            selling_price=Decimal("150000.00"),
            cost_price=Decimal("110000.00"),
            currency="VND",
            unit="túi",
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add(prod)
        session.flush()
        session.add(InventoryItem(product_id=prod.id, source_namespace=ns, on_hand_quantity=0))
        session.commit()

        scan_res = run_alert_evaluation_scan(session, settings=settings, source_namespace=ns)
        assert scan_res.created_events_count >= 2
        ev_codes = set(
            session.scalars(
                select(AlertEvent.rule_code).where(AlertEvent.source_namespace == ns)
            ).all()
        )
        assert "REVENUE_DECLINE_RULE" in ev_codes
        assert "LOW_STOCK_PRIORITY" in ev_codes
