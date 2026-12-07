from __future__ import annotations

import json
from pathlib import Path
from typing import Iterator

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text

from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.analytics.models import DashboardSnapshot
from app.modules.auth.dependencies import require_business_user
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole
from app.modules.auth.service import hash_password
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration

_LOC_Q1_PUB = "loc_d47q100011122233"
_LOC_Q7_PUB = "loc_d47q700011122244"


@pytest.fixture()
def pg_dash47_env(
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
            command.downgrade(cfg, "20261125_0015")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "dashboard_layouts" not in tables_down
            assert "dashboard_snapshots" not in tables_down

            command.upgrade(cfg, "head")
            conn.commit()
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert "dashboard_layouts" in tables_up
            assert "dashboard_layout_versions" in tables_up
            assert "user_dashboard_preferences" in tables_up
            assert "dashboard_snapshots" in tables_up
    finally:
        engine.dispose()

    csv_path = tmp_path / "sales_d47.csv"
    csv_path.write_text(
        "\n".join(
            [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel",
                "OD-1,2026-03-01,P-1,Cà phê Đặc Sản,Đồ uống,4,120000,CH_Q1",
                "OD-2,2026-03-02,P-2,Trà Hoa Cúc,Đồ uống,5,80000,CH_Q7",
                "OD-3,2026-03-03,P-1,Cà phê Đặc Sản,Đồ uống,2,120000,CH_Q1",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    ns = "ns_dash47_pg"
    settings = Settings(
        data_source_path=csv_path,
        analytics_source_mode="gold",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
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
        source_namespace=settings.sales_default_namespace,
        source_origin="postgresql_sales",
        snapshot_id="snap_dash47_pg",
        snapshot_version=1,
        min_forecasting_days=1,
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
        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_d47q100011122233",
                    source_namespace=ns,
                    legacy_channel="CH_Q1",
                    location_id=int(loc_q1.id),
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_VERIFIED_STORE",
                ),
                OrgChannelLocationMapping(
                    public_id="map_d47q700011122244",
                    source_namespace=ns,
                    legacy_channel="CH_Q7",
                    location_id=int(loc_q7.id),
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL_VERIFIED_STORE",
                ),
            ]
        )
        session.commit()

    yield settings, ns


def _seed_user(
    settings: Settings,
    *,
    username: str,
    role: UserRole,
    access_mode: str = "ALL_LOCATIONS",
    loc_public_ids: tuple[str, ...] = (),
) -> AuthUserPublic:
    with session_scope(settings) as session:
        u = AuthUser(
            username=username,
            display_name=username.replace("_", " ").title(),
            password_hash=hash_password("Dash47Safe#2026"),
            is_active=True,
            is_admin=(role == "admin"),
            role=role,
            location_access_mode=access_mode,
            must_change_password=False,
        )
        session.add(u)
        session.flush()
        if access_mode == "SCOPED" and loc_public_ids:
            locs = session.scalars(
                select(OrgLocation).where(OrgLocation.public_id.in_(loc_public_ids))
            ).all()
            for loc in locs:
                session.add(
                    UserLocationMembership(
                        user_id=int(u.id),
                        location_id=int(loc.id),
                        source_namespace=settings.sales_default_namespace,
                        is_active=True,
                    )
                )
        uid = int(u.id)
        session.commit()

    return AuthUserPublic(
        id=uid,
        username=username,
        display_name=username.replace("_", " ").title(),
        role=role,
        is_admin=(role == "admin"),
        is_active=True,
        location_access_mode=access_mode,  # type: ignore[arg-type]
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS[role]),
    )


def test_dashboard_unauthenticated_blocked_and_layout_version_reset_preserves_data(
    pg_dash47_env: tuple[Settings, str],
) -> None:
    settings, _ = pg_dash47_env
    admin = _seed_user(settings, username="d47_admin", role="admin")

    prev_overrides = app.dependency_overrides.copy()
    try:
        app.dependency_overrides[get_settings] = lambda: settings
        # 1. Without auth override, workspace & snapshots MUST reject unauthenticated requests (401)
        with TestClient(app) as anon_client:
            r_ws = anon_client.get("/api/v1/dashboard/workspace")
            assert r_ws.status_code == 401
            r_sn = anon_client.get("/api/v1/dashboard/snapshots/dsnp_0123456789abcdef0123")
            assert r_sn.status_code == 401

        # 2. Authenticated layout v1 -> v2 -> delete widget -> reset without losing business data
        app.dependency_overrides[require_business_user] = lambda: admin
        with TestClient(app) as client:
            ws0 = client.get("/api/v1/dashboard/workspace")
            assert ws0.status_code == 200
            assert ws0.headers.get("Cache-Control") == "private, no-store"
            body0 = ws0.json()
            assert body0["active_layout_code"] == "preset_executive_default"
            assert len(body0["widget_catalog"]) == 17

            # Create custom layout v1 hiding top_products_table
            c_res = client.post(
                "/api/v1/dashboard/layouts",
                json={
                    "layout_name": "Bàn điều hành cá nhân",
                    "description": "Ẩn bảng sản phẩm, phóng rộng biểu đồ",
                    "widgets": [
                        {"widget_id": "kpi_summary_strip", "visible": True, "size": "full"},
                        {"widget_id": "revenue_trend_chart", "visible": True, "size": "full"},
                        {"widget_id": "top_products_table", "visible": False, "size": "narrow"},
                    ],
                    "filters": {"compare_mode": "previous_period"},
                    "change_note": "Khởi tạo v1",
                },
            )
            assert c_res.status_code == 201
            created = c_res.json()
            layout_id = created["layout_id"]
            assert created["current_version"] == 1

            # Update layout -> v2
            u_res = client.patch(
                f"/api/v1/dashboard/layouts/{layout_id}",
                json={
                    "widgets": [
                        {"widget_id": "branch_performance", "visible": True, "size": "full"},
                        {"widget_id": "kpi_summary_strip", "visible": True, "size": "full"},
                    ],
                    "change_note": "Đưa chi nhánh lên đầu ở v2",
                },
            )
            assert u_res.status_code == 200
            updated = u_res.json()
            assert updated["current_version"] == 2
            assert [v["version_number"] for v in updated["versions"]] == [2, 1]

            # Underlying business sales data is 100% intact even when widgets are hidden or layout deleted!
            ov_before = client.get("/api/v1/analytics/overview").json()
            assert ov_before["total_revenue"] == 1_120_000
            assert ov_before["total_orders"] == 3

            # Reset preference back to executive default
            rst = client.post("/api/v1/dashboard/preferences/reset")
            assert rst.status_code == 200
            assert rst.json()["active_layout_code"] == "preset_executive_default"

            # Delete layout -> 204, business data still 1,120,000 VND
            del_res = client.delete(f"/api/v1/dashboard/layouts/{layout_id}")
            assert del_res.status_code == 204
            ov_after = client.get("/api/v1/analytics/overview").json()
            assert ov_after["total_revenue"] == 1_120_000
    finally:
        app.dependency_overrides = prev_overrides


def test_snapshot_acl_sharing_strips_unauthorized_widgets_blocks_cross_branch_and_has_no_secrets(
    pg_dash47_env: tuple[Settings, str],
) -> None:
    settings, _ = pg_dash47_env
    admin = _seed_user(settings, username="d47_adm2", role="admin")
    analyst = _seed_user(settings, username="d47_ana2", role="analyst")
    viewer_q1 = _seed_user(
        settings,
        username="d47_view_q1",
        role="viewer",
        access_mode="SCOPED",
        loc_public_ids=(_LOC_Q1_PUB,),
    )
    viewer_q7 = _seed_user(
        settings,
        username="d47_view_q7",
        role="viewer",
        access_mode="SCOPED",
        loc_public_ids=(_LOC_Q7_PUB,),
    )

    active_actor = {"user": analyst}
    prev_overrides = app.dependency_overrides.copy()
    try:
        app.dependency_overrides[get_settings] = lambda: settings
        app.dependency_overrides[require_business_user] = lambda: active_actor["user"]

        with TestClient(app) as client:
            # 1. Analyst lacks dashboard:share -> sharing snapshot with ROLES rejected (403)
            forbid_share = client.post(
                "/api/v1/dashboard/snapshots",
                json={
                    "snapshot_title": "Thử chia sẻ trái quyền",
                    "widgets": [
                        {"widget_id": "kpi_summary_strip", "visible": True, "size": "full"}
                    ],
                    "share_mode": "ROLES",
                    "shared_roles": ["viewer"],
                },
            )
            assert forbid_share.status_code == 403

            # 2. Admin seeds a target & captures snapshot for Q1 across ALL 11 widgets, shared with ROLES=['viewer']
            active_actor["user"] = admin
            t_res = client.post(
                "/api/v1/analytics/targets",
                json={
                    "title": "Chỉ tiêu tháng 10 Quận 1",
                    "period_type": "MONTH",
                    "period_start": "2026-10-01",
                    "period_end": "2026-10-31",
                    "location_id": _LOC_Q1_PUB,
                    "target_revenue_vnd": 1_000_000,
                },
            )
            assert t_res.status_code == 201
            full_ws = client.get("/api/v1/dashboard/workspace").json()
            snap_res = client.post(
                "/api/v1/dashboard/snapshots",
                json={
                    "snapshot_title": "Bản chụp giao ban Quận 1",
                    "note": "Đối chiếu số liệu Quận 1",
                    "widgets": full_ws["effective_widgets"],
                    "filters": {"location_id": _LOC_Q1_PUB},
                    "share_mode": "ROLES",
                    "shared_roles": ["viewer"],
                },
            )
            assert snap_res.status_code == 201
            snap_data = snap_res.json()
            snap_id = snap_data["snapshot_id"]
            assert len(snap_data["captured_widgets"]) == 17
            assert "inventory_operations" in snap_data["captured_widgets"]
            assert "customer_analytics" in snap_data["captured_widgets"]
            assert "marketing_campaigns" in snap_data["captured_widgets"]
            assert "product_recommendations" in snap_data["captured_widgets"]
            assert "assistant_workspace" in snap_data["captured_widgets"]
            assert "data_quality_summary" in snap_data["captured_widgets"]
            assert snap_data["captured_widgets"]["data_quality_summary"]["valid_row_count"] == 3
            assert snap_data["captured_widgets"]["data_quality_summary"]["overall_score_pct"] is not None
            assert "category_breakdown" in snap_data["captured_widgets"]
            assert "target_progress" in snap_data["captured_widgets"]
            assert "variance_drivers" in snap_data["captured_widgets"]
            assert snap_data["captured_widgets"]["kpi_summary_strip"]["gross_revenue"] == 720_000

            # Verify stored DB payload contains zero secrets/tokens/sessions
            with session_scope(settings) as session:
                db_row = session.scalar(
                    select(DashboardSnapshot).where(DashboardSnapshot.public_id == snap_id)
                )
                assert db_row is not None
                raw_lower = db_row.payload_json.lower()
                for forbidden in ("password", "token", "session", "cookie", "secret", "dsn"):
                    assert forbidden not in raw_lower

            # 3. Scoped viewer for Q1 CAN open snapshot, BUT unauthorized widgets (data_quality_summary, source_sync_status) are STRIPPED!
            active_actor["user"] = viewer_q1
            v_q1_res = client.get(f"/api/v1/dashboard/snapshots/{snap_id}")
            assert v_q1_res.status_code == 200
            v_q1_body = v_q1_res.json()
            v_q1_wids = {w["widget_id"] for w in v_q1_body["widgets"]}
            assert "kpi_summary_strip" in v_q1_wids
            assert "top_products_table" in v_q1_wids
            assert "data_quality_summary" not in v_q1_wids
            assert "source_sync_status" not in v_q1_wids
            assert "assistant_workspace" not in v_q1_wids
            assert "data_quality_summary" not in v_q1_body["captured_widgets"]
            assert "source_sync_status" not in v_q1_body["captured_widgets"]
            assert "customer_analytics" not in v_q1_body["captured_widgets"]
            assert "marketing_campaigns" not in v_q1_body["captured_widgets"]
            assert "assistant_workspace" not in v_q1_body["captured_widgets"]

            # 4. Scoped viewer for Q7 (wrong branch!) is BLOCKED with 403 LOCATION_ACCESS_DENIED!
            active_actor["user"] = viewer_q7
            v_q7_res = client.get(f"/api/v1/dashboard/snapshots/{snap_id}")
            assert v_q7_res.status_code == 403
            assert v_q7_res.json()["error_code"] == "LOCATION_ACCESS_DENIED"

            # 5. Unshared analyst (not in shared_roles=['viewer']) is BLOCKED with 403 DASHBOARD_ACCESS_DENIED!
            active_actor["user"] = analyst
            ana_res = client.get(f"/api/v1/dashboard/snapshots/{snap_id}")
            assert ana_res.status_code == 403
            assert ana_res.json()["error_code"] == "DASHBOARD_ACCESS_DENIED"

            # 6. Role downgrade changes scope_cache_key and strips unauthorized widgets from workspace immediately
            active_actor["user"] = admin
            shared_lay = client.post(
                "/api/v1/dashboard/layouts",
                json={
                    "layout_name": "Bố cục dùng chung toàn chuỗi",
                    "widgets": [
                        {"widget_id": "kpi_summary_strip", "visible": True, "size": "full"},
                        {"widget_id": "data_quality_summary", "visible": True, "size": "third"},
                    ],
                    "share_mode": "ROLES",
                    "shared_roles": ["analyst", "viewer"],
                },
            ).json()

            active_actor["user"] = analyst
            client.put(
                "/api/v1/dashboard/preferences",
                json={"active_layout_code": shared_lay["layout_id"]},
            )
            ws_as_analyst = client.get("/api/v1/dashboard/workspace").json()
            assert any(
                w["widget_id"] == "data_quality_summary"
                for w in ws_as_analyst["effective_widgets"]
            )

            # Simulate role downgrade of same user_id from analyst -> viewer
            downgraded_user = AuthUserPublic(
                id=analyst.id,
                username=analyst.username,
                display_name=analyst.display_name,
                role="viewer",
                is_admin=False,
                is_active=True,
                location_access_mode="ALL_LOCATIONS",
                must_change_password=False,
                permissions=list(ROLE_PERMISSIONS["viewer"]),
            )
            active_actor["user"] = downgraded_user
            ws_after_downgrade = client.get("/api/v1/dashboard/workspace").json()
            assert ws_after_downgrade["scope_cache_key"] != ws_as_analyst["scope_cache_key"]
            assert all(
                w["widget_id"] != "data_quality_summary"
                for w in ws_after_downgrade["effective_widgets"]
            )
    finally:
        app.dependency_overrides = prev_overrides
