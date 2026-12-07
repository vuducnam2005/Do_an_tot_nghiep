from __future__ import annotations

from dataclasses import replace
from email.message import EmailMessage
import os
from pathlib import Path
import secrets
from typing import Iterator

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings, get_settings
from app.core.errors import ReportDeliveryBlockedError
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.analytics.models import ReportDeliveryLog, ReportExportRun
from app.modules.analytics.reports_governance import attempt_report_email_delivery
from app.modules.analytics.reports_schemas import TriggerReportDeliveryRequest
from app.modules.analytics.xlsx_writer import XLSX_MEDIA_TYPE
from app.modules.auth.dependencies import require_business_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS
from app.modules.auth.service import hash_password
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.sales.xlsx_parser import parse_xlsx_workbook
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration

_LOC_Q1_PUB = "loc_aabbccddeeff00112233"
_LOC_Q7_PUB = "loc_aabbccddeeff00112244"


@pytest.fixture()
def pg_report46_env(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> Iterator[tuple[Settings, str]]:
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
            command.downgrade(cfg, "20261125_0014")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "report_templates" not in tables_down
            assert "report_export_runs" not in tables_down

            command.upgrade(cfg, "head")
            conn.commit()
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "report_templates" in tables_up
            assert "report_export_runs" in tables_up
            assert "report_delivery_logs" in tables_up
    finally:
        engine.dispose()

    csv_path = tmp_path / "sales_r46.csv"
    csv_path.write_text(
        "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel",
                "O-1,2026-02-01,P-1,Cà phê Arabica,Đồ uống,3,150000,CH_Q1",
                "O-2,2026-02-02,P-2,Trà Sen Vàng,Đồ uống,4,95000,CH_Q7",
                "O-3,2026-02-03,P-1,Cà phê Arabica,Đồ uống,2,150000,CH_Q1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    settings = Settings(
        data_source_path=csv_path,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        analytics_source_mode="gold",
        database_url=sales_pg_env.scoped_dsn,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
        report_email_delivery_enabled=False,
    )
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(source_path=csv_path, paths=paths)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.5)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        source_namespace=settings.sales_default_namespace,
        source_origin="postgresql_sales",
        snapshot_id="snap_r46_pg",
        snapshot_version=1,
        min_forecasting_days=1,
    )
    yield settings, sales_pg_env.scoped_dsn


def _seed_users_and_org(settings: Settings) -> dict[str, AuthUserPublic]:
    with session_scope(settings) as session:
        pw = hash_password("StrongPass#2026")
        u_admin = AuthUser(
            username="admin_r46",
            display_name="Admin R46",
            password_hash=pw,
            role="admin",
            is_admin=True,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
        )
        u_mgr_scoped = AuthUser(
            username="mgr_q1",
            display_name="Manager Q1",
            password_hash=pw,
            role="manager",
            is_admin=False,
            is_active=True,
            location_access_mode="SCOPED",
        )
        u_analyst = AuthUser(
            username="analyst_r46",
            display_name="Analyst R46",
            password_hash=pw,
            role="analyst",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add_all([u_admin, u_mgr_scoped, u_analyst])
        session.flush()

        loc_q1 = OrgLocation(
            public_id=_LOC_Q1_PUB,
            source_namespace=settings.sales_default_namespace,
            location_code="STORE_Q1",
            location_name="Cửa hàng Quận 1",
            location_type="STORE",
            status="ACTIVE",
        )
        loc_q7 = OrgLocation(
            public_id=_LOC_Q7_PUB,
            source_namespace=settings.sales_default_namespace,
            location_code="STORE_Q7",
            location_name="Cửa hàng Quận 7",
            location_type="STORE",
            status="ACTIVE",
        )
        session.add_all([loc_q1, loc_q7])
        session.flush()

        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_aabbccddeeff00112233",
                    source_namespace=settings.sales_default_namespace,
                    legacy_channel="CH_Q1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                ),
                OrgChannelLocationMapping(
                    public_id="map_aabbccddeeff00112244",
                    source_namespace=settings.sales_default_namespace,
                    legacy_channel="CH_Q7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                ),
                UserLocationMembership(
                    user_id=u_mgr_scoped.id,
                    location_id=loc_q1.id,
                    source_namespace=settings.sales_default_namespace,
                    is_active=True,
                ),
            ]
        )
        session.commit()

        def _pub(u: AuthUser) -> AuthUserPublic:
            return AuthUserPublic(
                id=int(u.id),
                username=u.username,
                display_name=u.display_name,
                is_admin=bool(u.is_admin),
                role=u.role,  # type: ignore[arg-type]
                location_access_mode=u.location_access_mode,  # type: ignore[arg-type]
                must_change_password=False,
                permissions=list(ROLE_PERMISSIONS[u.role]),  # type: ignore[index]
            )

        return {
            "admin": _pub(u_admin),
            "mgr_q1": _pub(u_mgr_scoped),
            "analyst": _pub(u_analyst),
        }


@pytest.mark.postgres_integration
def test_templates_versioning_queued_xlsx_job_and_scope_revocation(
    pg_report46_env: tuple[Settings, str],
) -> None:
    settings, _ = pg_report46_env
    users = _seed_users_and_org(settings)
    active_user_ref: list[AuthUserPublic] = [users["admin"]]

    prev = app.dependency_overrides.copy()
    app.dependency_overrides[require_business_user] = lambda: active_user_ref[0]
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            # 1) Create template v1 -> update to v2 -> verify immutable version trail
            r_tpl = client.post(
                "/api/v1/reports/templates",
                json={
                    "template_name": "Doanh thu tháng theo kỳ",
                    "description": "Mẫu kiểm soát doanh thu tháng",
                    "report_type": "period_revenue",
                    "default_format": "xlsx",
                    "is_shared": True,
                    "filters": {
                        "grain": "month",
                        "compare_mode": "previous_period",
                    },
                    "change_note": "Khởi tạo mẫu v1",
                },
            )
            assert r_tpl.status_code == 201, r_tpl.text
            tpl_v1 = r_tpl.json()
            assert tpl_v1["current_version"] == 1
            assert len(tpl_v1["versions"]) == 1
            tpl_id = tpl_v1["template_id"]

            r_tpl_v2 = client.patch(
                f"/api/v1/reports/templates/{tpl_id}",
                json={
                    "filters": {
                        "grain": "week",
                        "compare_mode": "previous_period",
                    },
                    "change_note": "Đổi sang gộp theo tuần ở v2",
                },
            )
            assert r_tpl_v2.status_code == 200, r_tpl_v2.text
            tpl_v2 = r_tpl_v2.json()
            assert tpl_v2["current_version"] == 2
            assert [v["version_number"] for v in tpl_v2["versions"]] == [2, 1]
            assert tpl_v2["versions"][0]["filters"]["grain"] == "week"
            assert tpl_v2["versions"][1]["filters"]["grain"] == "month"

            # Analyst cannot create shared template (lacks reports:manage)
            active_user_ref[0] = users["analyst"]
            r_analyst_shared = client.post(
                "/api/v1/reports/templates",
                json={
                    "template_name": "Mẫu trái quyền",
                    "report_type": "daily_revenue",
                    "is_shared": True,
                },
            )
            assert r_analyst_shared.status_code == 403

            # 2) Scoped manager (Q1) enqueues XLSX report export job -> worker generates XLSX -> downloadable
            active_user_ref[0] = users["mgr_q1"]
            r_enq = client.post(
                "/api/v1/reports/exports",
                json={
                    "report_type": "daily_revenue",
                    "export_format": "xlsx",
                    "filters": {"start_date": "2026-02-01", "end_date": "2026-02-03"},
                },
            )
            assert r_enq.status_code == 201, r_enq.text
            enq_data = r_enq.json()
            assert enq_data["status"] == "QUEUED"
            assert enq_data["location_id"] == _LOC_Q1_PUB
            export_id = enq_data["export_id"]
            job_id = enq_data["job_id"]

            worker = PlatformJobWorker(lambda: settings)
            assert worker.run_once(settings) is True

            r_ws = client.get("/api/v1/reports/workspace")
            assert r_ws.status_code == 200
            ws = r_ws.json()
            done_run = next(r for r in ws["export_runs"] if r["export_id"] == export_id)
            assert done_run["status"] == "SUCCEEDED"
            assert done_run["has_download"] is True

            r_dl = client.get(f"/api/v1/reports/exports/{export_id}/download")
            assert r_dl.status_code == 200
            assert r_dl.headers["content-type"] == XLSX_MEDIA_TYPE
            wb = parse_xlsx_workbook(raw_bytes=r_dl.content, filename="q1.xlsx")
            # Q1 only had orders on 2026-02-01 (450k) and 2026-02-03 (300k), never Q7 (2026-02-02)
            assert len(wb.rows) == 2

            # Also downloadable from /api/v1/jobs/{job_id}/artifact with XLSX media type
            r_job_art = client.get(f"/api/v1/jobs/{job_id}/artifact")
            assert r_job_art.status_code == 200
            assert r_job_art.headers["content-type"] == XLSX_MEDIA_TYPE

            # 3) Revoke Q1 location membership from mgr_q1 -> re-downloading previously generated Q1 artifact MUST return 403!
            with session_scope(settings) as session:
                mem = session.scalar(
                    select(UserLocationMembership).where(
                        UserLocationMembership.user_id == users["mgr_q1"].id
                    )
                )
                assert mem is not None
                mem.is_active = False
                session.commit()

            r_dl_revoked = client.get(f"/api/v1/reports/exports/{export_id}/download")
            assert r_dl_revoked.status_code == 403
            assert r_dl_revoked.json()["error_code"] == "LOCATION_ACCESS_DENIED"

            # 4) Permission revocation BEFORE queued worker runs:
            # Analyst enqueues data_quality_governance job, then gets downgraded to viewer before worker executes
            active_user_ref[0] = users["analyst"]
            r_dq_enq = client.post(
                "/api/v1/reports/exports",
                json={
                    "report_type": "data_quality_governance",
                    "export_format": "xlsx",
                },
            )
            assert r_dq_enq.status_code == 201, r_dq_enq.text
            dq_exp_id = r_dq_enq.json()["export_id"]

            with session_scope(settings) as session:
                u_an = session.scalar(
                    select(AuthUser).where(AuthUser.id == users["analyst"].id)
                )
                assert u_an is not None
                u_an.role = "viewer"
                session.commit()

            assert worker.run_once(settings) is True
            with session_scope(settings) as session:
                failed_run = session.scalar(
                    select(ReportExportRun).where(ReportExportRun.public_id == dq_exp_id)
                )
                assert failed_run is not None
                assert failed_run.status == "FAILED"
                assert failed_run.error_code == "ROLE_PERMISSION_DENIED"
                assert failed_run.artifact_relpath is None
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


@pytest.mark.postgres_integration
def test_email_delivery_fail_closed_and_provider_error_never_marks_delivered(
    pg_report46_env: tuple[Settings, str],
) -> None:
    base_settings, _ = pg_report46_env
    users = _seed_users_and_org(base_settings)
    current_settings_ref: list[Settings] = [base_settings]

    prev = app.dependency_overrides.copy()
    app.dependency_overrides[require_business_user] = lambda: users["admin"]
    app.dependency_overrides[get_settings] = lambda: current_settings_ref[0]
    try:
        with TestClient(app) as client:
            # Generate an interactive XLSX export recorded in history
            r_xlsx = client.get(
                "/api/v1/reports/export.xlsx",
                params={"report_type": "daily_revenue", "record_history": "true"},
            )
            assert r_xlsx.status_code == 200
            ws = client.get("/api/v1/reports/workspace").json()
            assert ws["delivery_policy"]["provider_status"] == "NOT_CONFIGURED"
            export_id = ws["export_runs"][0]["export_id"]

            # Case 1: Service not configured/disabled -> 422 BLOCKED_SERVICE_DISABLED
            r_blocked_svc = client.post(
                f"/api/v1/reports/exports/{export_id}/deliver",
                json={"recipients": ["director@retail.vn"]},
            )
            assert r_blocked_svc.status_code == 422
            assert r_blocked_svc.json()["error_code"] == "BLOCKED_SERVICE_DISABLED"

            # Enable SMTP settings in memory, keep policy disabled -> 422 BLOCKED_POLICY_DISABLED
            smtp_ready_settings = replace(
                base_settings,
                report_email_delivery_enabled=True,
                report_smtp_host="smtp.internal.local",
                report_smtp_sender="noreply@retail.vn",
            )
            current_settings_ref[0] = smtp_ready_settings
            r_blocked_pol = client.post(
                f"/api/v1/reports/exports/{export_id}/deliver",
                json={"recipients": ["director@retail.vn"]},
            )
            assert r_blocked_pol.status_code == 422
            assert r_blocked_pol.json()["error_code"] == "BLOCKED_POLICY_DISABLED"

            # Enable policy with strict allowlist ["director@retail.vn"]
            r_pol = client.put(
                "/api/v1/reports/delivery-policy",
                json={
                    "is_enabled": True,
                    "authorized_recipients": ["director@retail.vn"],
                    "require_non_empty_rows": True,
                    "notes": "Chỉ gửi cho Ban giám đốc nội bộ",
                },
            )
            assert r_pol.status_code == 200
            assert r_pol.json()["provider_status"] == "READY"

            # Case 3: Unauthorized recipient -> 422 BLOCKED_RECIPIENT_NOT_AUTHORIZED
            r_unauth = client.post(
                f"/api/v1/reports/exports/{export_id}/deliver",
                json={"recipients": ["external@stranger.org"]},
            )
            assert r_unauth.status_code == 422
            assert r_unauth.json()["error_code"] == "BLOCKED_RECIPIENT_NOT_AUTHORIZED"

            # Case 4: Authorized recipient, but SMTP provider raises -> FAILED_PROVIDER, NEVER DELIVERED
            def _failing_smtp(_s: Settings, _m: EmailMessage) -> None:
                raise ConnectionRefusedError("SMTP upstream down")

            with session_scope(smtp_ready_settings) as session:
                with pytest.raises(ReportDeliveryBlockedError) as exc_info:
                    attempt_report_email_delivery(
                        session,
                        settings=smtp_ready_settings,
                        current_user=users["admin"],
                        export_public_id=export_id,
                        payload=TriggerReportDeliveryRequest(recipients=["director@retail.vn"]),
                        smtp_sender=_failing_smtp,
                    )
                assert exc_info.value.status_code == 502
                assert exc_info.value.error_code == "FAILED_PROVIDER"

            with session_scope(smtp_ready_settings) as session:
                latest_log = session.scalar(
                    select(ReportDeliveryLog).order_by(ReportDeliveryLog.id.desc()).limit(1)
                )
                assert latest_log is not None
                assert latest_log.delivery_status == "FAILED_PROVIDER"
                assert latest_log.delivered_at is None

                # DB check constraint ck_report_delivery_logs_delivered_ts must forbid DELIVERED with NULL delivered_at
                exp_row = session.scalar(
                    select(ReportExportRun).where(ReportExportRun.public_id == export_id)
                )
                assert exp_row is not None
                session.add(
                    ReportDeliveryLog(
                        public_id="rdlv_badconstraint0001",
                        source_namespace=smtp_ready_settings.sales_default_namespace,
                        export_run_id=exp_row.id,
                        recipient_email="director@retail.vn",
                        subject="Test",
                        delivery_status="DELIVERED",
                        status_reason="Invalid null delivered_at",
                        delivered_at=None,
                    )
                )
                with pytest.raises(IntegrityError):
                    session.flush()
                session.rollback()

            # Case 5: Authorized recipient + healthy fake SMTP -> DELIVERED with genuine .xlsx attachment
            sent_messages: list[EmailMessage] = []

            def _recording_smtp(_s: Settings, msg: EmailMessage) -> None:
                sent_messages.append(msg)

            with session_scope(smtp_ready_settings) as session:
                logs = attempt_report_email_delivery(
                    session,
                    settings=smtp_ready_settings,
                    current_user=users["admin"],
                    export_public_id=export_id,
                    payload=TriggerReportDeliveryRequest(recipients=["director@retail.vn"]),
                    smtp_sender=_recording_smtp,
                )
                assert len(logs) == 1
                assert logs[0].delivery_status == "DELIVERED"
                assert logs[0].delivered_at is not None

            assert len(sent_messages) == 1
            attachments = list(sent_messages[0].iter_attachments())
            assert len(attachments) == 1
            att_bytes = attachments[0].get_payload(decode=True)
            assert isinstance(att_bytes, bytes)
            wb_att = parse_xlsx_workbook(raw_bytes=att_bytes, filename="attached.xlsx")
            assert len(wb_att.rows) == 3
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)
