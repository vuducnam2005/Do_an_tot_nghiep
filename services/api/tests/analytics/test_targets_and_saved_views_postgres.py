from __future__ import annotations

from datetime import date, timedelta

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.main import app
from app.modules.analytics.models import BusinessTarget
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.worker import SalesImportWorker
from app.modules.sources.service import _commit_canonical_csv_in_tx
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration


def _login_hdrs(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def test_migration_0014_downgrade_upgrade_and_constraints(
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
            command.downgrade(cfg, "20261125_0013")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "business_targets" not in tables_down
            assert "analytics_saved_views" not in tables_down

            command.upgrade(cfg, "head")
            conn.commit()
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "business_targets" in tables_up
            assert "analytics_saved_views" in tables_up

        # Verify DB CHECK constraints reject invalid date order or non-positive target revenue
        with Session(engine) as s:
            s.add(
                BusinessTarget(
                    public_id="btgt_0123456789abcdef0123",
                    source_namespace="ns_chk",
                    title="Chỉ tiêu sai ngày",
                    period_type="MONTH",
                    period_start=date(2026, 10, 31),
                    period_end=date(2026, 10, 1),
                    target_revenue_vnd=1_000_000,
                    status="ACTIVE",
                )
            )
            with pytest.raises(IntegrityError):
                s.commit()
            s.rollback()
    finally:
        engine.dispose()


def test_targets_saved_views_rbac_and_location_scope_isolation(
    sales_pg_env: SalesPgTestContext,
) -> None:
    settings = sales_pg_env.settings
    profile = resolve_sales_source_profile(settings)
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)

    try:
        with Session(engine) as s:
            admin = AuthUser(
                username="bi_admin",
                display_name="BI Admin",
                password_hash=hash_password("BiAdminPass#2026"),
                is_active=True,
                is_admin=True,
                role="admin",
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            scoped_mgr = AuthUser(
                username="mgr_q1",
                display_name="Manager Q1",
                password_hash=hash_password("MgrQ1Pass#2026"),
                is_active=True,
                is_admin=False,
                role="manager",
                location_access_mode="SCOPED",
                must_change_password=False,
            )
            analyst = AuthUser(
                username="bi_analyst",
                display_name="BI Analyst",
                password_hash=hash_password("BiAnalystPass#2026"),
                is_active=True,
                is_admin=False,
                role="analyst",
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
            )
            s.add_all([admin, scoped_mgr, analyst])
            s.flush()

            loc_q1 = OrgLocation(
                public_id="loc_1111111111111111",
                source_namespace=profile.source_namespace,
                location_code="CN-Q1",
                location_name="Chi nhánh Quận 1",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            loc_q3 = OrgLocation(
                public_id="loc_3333333333333333",
                source_namespace=profile.source_namespace,
                location_code="CN-Q3",
                location_name="Chi nhánh Quận 3",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            s.add_all([loc_q1, loc_q3])
            s.flush()

            # Map "Quầy Q1" -> loc_q1; leave loc_q3 unmapped to test UNMAPPED_LOCATION pacing!
            s.add(
                OrgChannelLocationMapping(
                    public_id="map_1111111111111111",
                    source_namespace=profile.source_namespace,
                    legacy_channel="Quầy Q1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                )
            )
            s.add(
                UserLocationMembership(
                    user_id=scoped_mgr.id,
                    location_id=loc_q1.id,
                    source_namespace=profile.source_namespace,
                    is_active=True,
                )
            )

            # Seed 35 days of sales in October–November 2026 across "Quầy Q1" and "Online"
            csv_lines = ["order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"]
            base_d = date(2026, 10, 1)
            for idx in range(35):
                ds = (base_d + timedelta(days=idx)).isoformat()
                csv_lines.append(
                    f"Q1-{idx:03d},{ds},SP-01,Cà phê Đen,Đồ uống,2,50000,Quầy Q1"
                )
                csv_lines.append(
                    f"ON-{idx:03d},{ds},SP-02,Trà Sữa,Đồ uống,1,60000,Online"
                )
            _commit_canonical_csv_in_tx(
                s,
                settings=settings,
                profile=profile,
                actor_user_id=int(admin.id),
                csv_text="\n".join(csv_lines) + "\n",
                source_filename="bi_seed.csv",
            )
            s.commit()

        SalesImportWorker(lambda: settings).run_once(settings)

        with TestClient(app) as client:
            admin_h = _login_hdrs(client, "bi_admin", "BiAdminPass#2026")
            mgr_q1_h = _login_hdrs(client, "mgr_q1", "MgrQ1Pass#2026")
            analyst_h = _login_hdrs(client, "bi_analyst", "BiAnalystPass#2026")

            # 1. Deep-dive enforces location scope: mgr_q1 only sees "Quầy Q1" (35 * 100,000 = 3,500,000)
            dd_admin = client.get("/api/v1/analytics/deep-dive", headers=admin_h)
            assert dd_admin.status_code == 200, dd_admin.text
            assert dd_admin.json()["totals"]["total_revenue"] == 35 * 160000
            assert dd_admin.json()["store_drilldown"]["reconciles_with_scope_total"] is True

            dd_mgr = client.get("/api/v1/analytics/deep-dive", headers=mgr_q1_h)
            assert dd_mgr.status_code == 200, dd_mgr.text
            assert dd_mgr.json()["totals"]["total_revenue"] == 35 * 100000
            assert dd_mgr.json()["available_channels"] == ["Quầy Q1"]

            # mgr_q1 blocked from querying CN-Q3
            dd_forbidden = client.get(
                "/api/v1/analytics/deep-dive?location_id=loc_3333333333333333",
                headers=mgr_q1_h,
            )
            assert dd_forbidden.status_code == 403

            # 2. Business Targets: analyst cannot create -> 403; admin creates October global target
            r_analyst_tgt = client.post(
                "/api/v1/analytics/targets",
                headers=analyst_h,
                json={
                    "title": "Chỉ tiêu tháng 10",
                    "period_type": "MONTH",
                    "period_start": "2026-10-01",
                    "period_end": "2026-10-31",
                    "target_revenue_vnd": 4_000_000,
                },
            )
            assert r_analyst_tgt.status_code == 403

            # Oct 1..31 has 31 days * 160,000 = 4,960,000 >= 4,000,000 -> ACHIEVED (124.0%)!
            r_create = client.post(
                "/api/v1/analytics/targets",
                headers=admin_h,
                json={
                    "title": "Chỉ tiêu toàn hệ thống tháng 10/2026",
                    "period_type": "MONTH",
                    "period_start": "2026-10-01",
                    "period_end": "2026-10-31",
                    "target_revenue_vnd": 4_000_000,
                },
            )
            assert r_create.status_code == 201, r_create.text
            tgt = r_create.json()
            assert tgt["achieved_revenue_vnd"] == 31 * 160000
            assert tgt["attainment_pct"] == 124.0
            assert tgt["pacing_status"] == "ACHIEVED"

            # Overlapping active target on same scope -> 409 BUSINESS_TARGET_CONFLICT
            r_dup = client.post(
                "/api/v1/analytics/targets",
                headers=admin_h,
                json={
                    "title": "Chỉ tiêu trùng tháng 10",
                    "period_type": "CUSTOM",
                    "period_start": "2026-10-15",
                    "period_end": "2026-11-05",
                    "target_revenue_vnd": 5_000_000,
                },
            )
            assert r_dup.status_code == 409

            # Unmapped branch CN-Q3 target returns honest UNMAPPED_LOCATION status
            r_unmapped = client.post(
                "/api/v1/analytics/targets",
                headers=admin_h,
                json={
                    "title": "Chỉ tiêu CN Quận 3 tháng 10",
                    "period_type": "MONTH",
                    "period_start": "2026-10-01",
                    "period_end": "2026-10-31",
                    "location_id": "loc_3333333333333333",
                    "target_revenue_vnd": 2_000_000,
                },
            )
            assert r_unmapped.status_code == 201
            assert r_unmapped.json()["pacing_status"] == "UNMAPPED_LOCATION"

            # Scoped manager can create target ONLY for CN-Q1, NOT global or CN-Q3
            assert (
                client.post(
                    "/api/v1/analytics/targets",
                    headers=mgr_q1_h,
                    json={
                        "title": "Chỉ tiêu toàn chuỗi trái phép",
                        "period_type": "MONTH",
                        "period_start": "2026-11-01",
                        "period_end": "2026-11-30",
                        "target_revenue_vnd": 3_000_000,
                    },
                ).status_code
                == 403
            )
            r_mgr_q1 = client.post(
                "/api/v1/analytics/targets",
                headers=mgr_q1_h,
                json={
                    "title": "Chỉ tiêu Quận 1 tháng 10",
                    "period_type": "MONTH",
                    "period_start": "2026-10-01",
                    "period_end": "2026-10-31",
                    "location_id": "loc_1111111111111111",
                    "target_revenue_vnd": 3_100_000,
                },
            )
            assert r_mgr_q1.status_code == 201, r_mgr_q1.text
            assert r_mgr_q1.json()["achieved_revenue_vnd"] == 31 * 100000
            assert r_mgr_q1.json()["attainment_pct"] == 100.0

            # Scoped manager GET /targets only sees CN-Q1 target (never global or CN-Q3!)
            mgr_list = client.get("/api/v1/analytics/targets", headers=mgr_q1_h)
            assert mgr_list.status_code == 200
            assert [it["location_id"] for it in mgr_list.json()["items"]] == [
                "loc_1111111111111111"
            ]

            # Archive target via PATCH
            r_arch = client.patch(
                f"/api/v1/analytics/targets/{tgt['target_id']}",
                headers=admin_h,
                json={"status": "ARCHIVED"},
            )
            assert r_arch.status_code == 200
            assert r_arch.json()["status"] == "ARCHIVED"

            # 3. Saved Views: personal vs shared + RBAC + scope hiding
            # Analyst can save personal view, cannot save is_shared=True
            assert (
                client.post(
                    "/api/v1/analytics/saved-views",
                    headers=analyst_h,
                    json={
                        "view_name": "Góc nhìn chia sẻ trái phép",
                        "is_shared": True,
                        "config": {"grain": "week", "compare_mode": "previous_period"},
                    },
                ).status_code
                == 403
            )
            r_av_personal = client.post(
                "/api/v1/analytics/saved-views",
                headers=analyst_h,
                json={
                    "view_name": "Theo dõi tuần Đồ uống",
                    "is_shared": False,
                    "config": {
                        "category": "Đồ uống",
                        "grain": "week",
                        "compare_mode": "previous_period",
                        "active_tab": "decomposition",
                    },
                },
            )
            assert r_av_personal.status_code == 201, r_av_personal.text
            personal_vid = r_av_personal.json()["view_id"]

            # Admin creates a shared view pinned to CN-Q3 -> mgr_q1 MUST NOT see it!
            r_av_shared_q3 = client.post(
                "/api/v1/analytics/saved-views",
                headers=admin_h,
                json={
                    "view_name": "Báo cáo riêng Quận 3",
                    "is_shared": True,
                    "config": {
                        "location_id": "loc_3333333333333333",
                        "grain": "day",
                        "compare_mode": "none",
                        "active_tab": "overview",
                    },
                },
            )
            assert r_av_shared_q3.status_code == 201
            shared_q3_vid = r_av_shared_q3.json()["view_id"]

            mgr_views = client.get("/api/v1/analytics/saved-views", headers=mgr_q1_h).json()["items"]
            assert all(v["view_id"] != shared_q3_vid for v in mgr_views)

            analyst_views = client.get("/api/v1/analytics/saved-views", headers=analyst_h).json()["items"]
            assert {v["view_id"] for v in analyst_views} == {personal_vid, shared_q3_vid}

            # Analyst cannot delete admin's shared view -> 403, can delete own personal view -> 204
            assert (
                client.delete(
                    f"/api/v1/analytics/saved-views/{shared_q3_vid}",
                    headers=analyst_h,
                ).status_code
                == 403
            )
            assert (
                client.delete(
                    f"/api/v1/analytics/saved-views/{personal_vid}",
                    headers=analyst_h,
                ).status_code
                == 204
            )
    finally:
        engine.dispose()
