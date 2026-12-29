"""Tests for Decisions UX Redesign backend enhancements: scope RBAC, deduplicated work counts, linked proposals, expiry, cost gating, daily trends, and limit."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from typing import Iterator

from fastapi.testclient import TestClient
import pytest

from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import (
    InventoryItem,
    InventoryLocationStock,
    Product,
    ProductCategory,
)
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration

_LOC_CG = "loc_uxredcg001122"
_LOC_TDH = "loc_uxredtdh00112"
_LOC_ARC = "loc_uxredarc00112"


@contextmanager
def _override_settings(settings: Settings) -> Iterator[None]:
    prev = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        yield
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev)


def _login(client: TestClient, username: str, password: str) -> dict[str, str]:
    res = client.post("/api/v1/auth/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _publish_gold(
    csv_path: Path,
    *,
    paths: PipelinePaths,
    rows: list[str],
    expected_totals: tuple[int, int, int],
    ns: str,
    snap_id: str,
) -> None:
    csv_path.write_text(
        "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,currency\n"
        + "\n".join(rows)
        + "\n",
        encoding="utf-8",
    )
    bronze = ingest_csv_to_bronze(source_path=csv_path, paths=paths, force_new_batch=True)
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        expected_totals=expected_totals,
        source_namespace=ns,
        snapshot_id=snap_id,
        snapshot_version=1,
        source_origin="postgresql_sales",
    )


def test_decisions_ux_redesign_overview_rbac_dedupe_expiry_and_limit(
    tmp_path: Path, sales_pg_env: SalesPgTestContext
) -> None:
    ns = "ns_decisions_ux_redesign"
    csv_path = tmp_path / "sales_ux.csv"
    settings = Settings(
        api_env="development",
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

    # 14 days (previous 7d: 2026-12-05..11, current 7d: 2026-12-12..18, intentionally skip 2026-12-14)
    rows: list[str] = []
    tot_rev = 0
    tot_units = 0
    ord_n = 0
    for off in range(14):
        d = date(2026, 12, 5) + timedelta(days=off)
        if d == date(2026, 12, 14):
            continue
        ord_n += 1
        qty = 4 if off < 7 else 2
        rows.append(f"ORD-{ord_n:03d},{d.isoformat()},SKU-MILK,Sữa tươi 1L,Sữa,{qty},40000,CH_CG,VND")
        tot_rev += qty * 40000
        tot_units += qty

        ord_n += 1
        rows.append(f"ORD-{ord_n:03d},{d.isoformat()},SKU-OIL,Dầu ăn 1L,Gia vị,2,60000,CH_TDH,VND")
        tot_rev += 2 * 60000
        tot_units += 2

    _publish_gold(
        csv_path,
        paths=paths,
        rows=rows,
        expected_totals=(tot_rev, ord_n, tot_units),
        ns=ns,
        snap_id="snap_ux_v1",
    )

    now = datetime.now(timezone.utc)
    with session_scope(settings) as session:
        u_admin = AuthUser(
            username="uxr_admin",
            display_name="Admin UX",
            password_hash=hash_password("AdminPass#2026!"),
            role="admin",
            is_admin=True,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_bm_cg = AuthUser(
            username="uxr_bm_cg",
            display_name="Quản lý Cầu Giấy",
            password_hash=hash_password("ManagerPass#2026!"),
            role="branch_manager",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="SCOPED",
        )
        u_viewer = AuthUser(
            username="uxr_viewer",
            display_name="Người xem UX",
            password_hash=hash_password("ViewerPass#2026!"),
            role="viewer",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add_all([u_admin, u_bm_cg, u_viewer])
        session.flush()

        loc_cg = OrgLocation(
            public_id=_LOC_CG,
            source_namespace=ns,
            location_code="CG",
            location_name="Cơ sở Cầu Giấy",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Cơ sở Cầu Giấy",
        )
        loc_tdh = OrgLocation(
            public_id=_LOC_TDH,
            source_namespace=ns,
            location_code="TDH",
            location_name="Cơ sở Trần Duy Hưng",
            location_type="STORE",
            status="ACTIVE",
            legacy_inventory_location="Cơ sở Trần Duy Hưng",
        )
        loc_arc = OrgLocation(
            public_id=_LOC_ARC,
            source_namespace=ns,
            location_code="ARC",
            location_name="Chi nhánh đã đóng",
            location_type="STORE",
            status="ARCHIVED",
            legacy_inventory_location="Chi nhánh đã đóng",
        )
        session.add_all([loc_cg, loc_tdh, loc_arc])
        session.flush()

        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_uxr_cg",
                    source_namespace=ns,
                    legacy_channel="CH_CG",
                    location_id=loc_cg.id,
                    mapping_status="VERIFIED",
                ),
                OrgChannelLocationMapping(
                    public_id="map_uxr_tdh",
                    source_namespace=ns,
                    legacy_channel="CH_TDH",
                    location_id=loc_tdh.id,
                    mapping_status="VERIFIED",
                ),
                UserLocationMembership(
                    source_namespace=ns,
                    user_id=u_bm_cg.id,
                    location_id=loc_cg.id,
                    is_active=True,
                ),
            ]
        )

        cat_milk = ProductCategory(
            public_id="cat_uxr_1", source_namespace=ns, name="Sữa", normalized_name="sữa"
        )
        cat_oil = ProductCategory(
            public_id="cat_uxr_2", source_namespace=ns, name="Gia vị", normalized_name="gia vị"
        )
        session.add_all([cat_milk, cat_oil])
        session.flush()

        session.add(
            StockCutoverRun(
                public_id="cut_uxr_1",
                source_namespace=ns,
                cutover_code="CUT-UXR-1",
                status="APPLIED",
                reconcile_status="RECONCILED_OK",
                snapshot_date=date(2026, 12, 18),
                locations_count=2,
                products_count=3,
                total_snapshot_qty=185,
                total_inventory_item_qty=185,
                applied_by_user_id=u_admin.id,
                applied_at=now,
                reconcile_summary_json="{}",
            )
        )

        p_milk = Product(
            public_id="prod_uxr_milk",
            source_namespace=ns,
            external_product_id="SKU-MILK",
            product_name="Sữa tươi 1L",
            category_id=cat_milk.id,
            unit="hộp",
            selling_price=Decimal("40000"),
            cost_price=Decimal("30000"),
            currency="VND",
            reorder_point=20,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_oil = Product(
            public_id="prod_uxr_oil",
            source_namespace=ns,
            external_product_id="SKU-OIL",
            product_name="Dầu ăn 1L",
            category_id=cat_oil.id,
            unit="chai",
            selling_price=Decimal("60000"),
            cost_price=Decimal("48000"),
            currency="VND",
            reorder_point=15,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_slow = Product(
            public_id="prod_uxr_slow",
            source_namespace=ns,
            external_product_id="SKU-SLOW",
            product_name="Trà xanh đóng chai",
            category_id=cat_milk.id,
            unit="chai",
            selling_price=Decimal("12000"),
            cost_price=None,
            currency="VND",
            reorder_point=10,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add_all([p_milk, p_oil, p_slow])
        session.flush()

        for prod, cg_qty, tdh_qty in [
            (p_milk, 0, 50),  # out of stock in CG, surplus in TDH -> transfer candidate!
            (p_oil, 5, 4),  # low stock in both
            (p_slow, 80, 60),  # slow moving high stock
        ]:
            session.add(
                InventoryItem(
                    product_id=prod.id,
                    source_namespace=ns,
                    on_hand_quantity=cg_qty + tdh_qty,
                    last_adjusted_at=now,
                )
            )
            for loc_obj, qty in [(loc_cg, cg_qty), (loc_tdh, tdh_qty), (loc_arc, 0)]:
                session.add(
                    StockBalance(
                        source_namespace=ns,
                        product_id=prod.id,
                        location_id=loc_obj.id,
                        opening_quantity=qty,
                        posted_movements_net=0,
                        on_hand_quantity=qty,
                        reserved_quantity=0,
                    )
                )
                session.add(
                    InventoryLocationStock(
                        source_namespace=ns,
                        product_id=prod.id,
                        location=loc_obj.location_name,
                        snapshot_date=date(2026, 12, 18),
                        quantity_on_hand=qty,
                    )
                )
        session.commit()

    with _override_settings(settings), TestClient(app) as client:
        admin_h = _login(client, "uxr_admin", "AdminPass#2026!")
        bm_h = _login(client, "uxr_bm_cg", "ManagerPass#2026!")
        viewer_h = _login(client, "uxr_viewer", "ViewerPass#2026!")

        # 1. Admin overview before lots or proposals: has_lot_data=False, archived loc excluded
        r_admin = client.get("/api/v1/recommendations/overview?window_days=7", headers=admin_h)
        assert r_admin.status_code == 200, r_admin.text
        ov = r_admin.json()
        assert ov["has_sales_in_period"] is True
        assert ov["expiry_context"]["has_lot_data"] is False
        assert ov["expiry_context"]["items"] == []
        loc_ids = [loc["location_id"] for loc in ov["available_locations"]]
        assert _LOC_CG in loc_ids and _LOC_TDH in loc_ids and _LOC_ARC not in loc_ids
        assert len(ov["current_daily_trend"]) == 6  # missing 2026-12-14 preserved as gap!
        assert len(ov["previous_daily_trend"]) == 7
        assert ov["profitability_context"]["can_view_cost"] is True
        assert ov["profitability_context"]["products_with_cost_count"] == 2
        assert ov["profitability_context"]["products_missing_cost_count"] == 1

        # 2. Viewer cannot see cost_price or gross margin
        r_viewer = client.get("/api/v1/recommendations/overview?window_days=7", headers=viewer_h)
        assert r_viewer.status_code == 200
        v_ov = r_viewer.json()
        assert v_ov["profitability_context"]["can_view_cost"] is False
        for item in v_ov["product_alerts"]:
            assert item["cost_price"] is None
            assert item["estimated_gross_margin_pct"] is None

        # 3. Admin filters to Cầu Giấy -> SKU-MILK has 0 stock & transfer suggestion from TDH
        r_cg = client.get(
            f"/api/v1/recommendations/overview?window_days=7&location_id={_LOC_CG}",
            headers=admin_h,
        )
        assert r_cg.status_code == 200
        cg_ov = r_cg.json()
        assert cg_ov["scope_location_id"] == _LOC_CG
        assert cg_ov["scope_location_name"] == "Cơ sở Cầu Giấy"
        by_id_cg = {i["product_id"]: i for i in cg_ov["product_alerts"]}
        assert by_id_cg["SKU-MILK"]["alert_type"] == "OUT_OF_STOCK_WITH_DEMAND"
        assert by_id_cg["SKU-MILK"]["recommended_action_type"] == "TRANSFER"
        assert by_id_cg["SKU-MILK"]["suggested_transfer_source_branch"] == "Cơ sở Trần Duy Hưng"

        # 4. Limit truncates list while keeping exact counts
        r_lim = client.get("/api/v1/recommendations/overview?limit=1", headers=admin_h)
        assert r_lim.status_code == 200
        lim_ov = r_lim.json()
        assert len(lim_ov["product_alerts"]) == 1
        assert lim_ov["product_alerts_truncated"] is True
        assert lim_ov["total_product_alerts"] == 3

        # 5. Cross-branch RBAC denial for SCOPED branch manager on both overview and workspace
        r_bm_tdh_ov = client.get(
            f"/api/v1/recommendations/overview?location_id={_LOC_TDH}", headers=bm_h
        )
        assert r_bm_tdh_ov.status_code == 403
        r_bm_tdh_ws = client.get(
            f"/api/v1/decisions/workspace?location_id={_LOC_TDH}", headers=bm_h
        )
        assert r_bm_tdh_ws.status_code == 403

        # 6. Create proposal for SKU-MILK in CG -> linked_proposal attaches & deduplicates priority count
        before_unaddressed = cg_ov["work_summary"]["priority_unaddressed_count"]
        create_res = client.post(
            "/api/v1/decisions/proposals",
            headers=admin_h,
            json={
                "title": "Xử lý thiếu Sữa tươi 1L tại Cầu Giấy",
                "proposal_type": "ASSORTMENT_FOCUS",
                "scope_filters": {
                    "location_id": _LOC_CG,
                    "category": "Sữa",
                    "external_product_id": "SKU-MILK",
                    "window_days": 7,
                },
                "source_alert_target_key": "PRODUCT:SKU-MILK",
                "action_summary_vi": "Điều phối nguồn hàng về Cơ sở Cầu Giấy trong ngày.",
                "submit_immediately": True,
            },
        )
        assert create_res.status_code == 201, create_res.text
        prop_id = create_res.json()["proposal"]["proposal_id"]

        r_cg_after = client.get(
            f"/api/v1/recommendations/overview?window_days=7&location_id={_LOC_CG}",
            headers=admin_h,
        )
        assert r_cg_after.status_code == 200
        cg_after = r_cg_after.json()
        milk_after = next(i for i in cg_after["product_alerts"] if i["product_id"] == "SKU-MILK")
        assert milk_after["linked_proposal"]["proposal_id"] == prop_id
        assert milk_after["linked_proposal"]["status"] == "PENDING_APPROVAL"
        assert milk_after["recommended_action_type"] == "OPEN_PROPOSAL"
        assert cg_after["work_summary"]["pending_approval_count"] == 1
        assert cg_after["work_summary"]["priority_with_proposal_count"] == 1
        assert cg_after["work_summary"]["priority_unaddressed_count"] == before_unaddressed - 1

        # 7. Approve with operational task -> proposal + linked task counted ONCE in in_progress_count
        app_res = client.post(
            f"/api/v1/decisions/proposals/{prop_id}/approve",
            headers=admin_h,
            json={
                "expected_version": 1,
                "idempotency_key": "idem-uxr-001",
                "decision_reason": "Đồng ý triển khai ngay.",
                "create_operational_task": True,
            },
        )
        assert app_res.status_code == 200, app_res.text
        assert app_res.json()["proposal"]["linked_task_id"] is not None
        assert app_res.json()["proposal"]["linked_task_title"] is not None

        r_cg_approved = client.get(
            f"/api/v1/recommendations/overview?window_days=7&location_id={_LOC_CG}",
            headers=admin_h,
        )
        ws_after_app = r_cg_approved.json()["work_summary"]
        assert ws_after_app["pending_approval_count"] == 0
        assert ws_after_app["in_progress_count"] == 1  # NOT 2 (deduplicated!)

        # 8. Seed expiring lots in CG and TDH -> BM in CG only sees CG lot!
        with session_scope(settings) as session:
            loc_cg_row = session.query(OrgLocation).filter_by(public_id=_LOC_CG).one()
            loc_tdh_row = session.query(OrgLocation).filter_by(public_id=_LOC_TDH).one()
            p_milk_row = session.query(Product).filter_by(external_product_id="SKU-MILK").one()
            today_d = date.today()
            session.add_all(
                [
                    InventoryLot(
                        public_id="lot_uxr_cg_1",
                        source_namespace=ns,
                        product_id=p_milk_row.id,
                        location_id=loc_cg_row.id,
                        lot_code="LOT-CG-EXP5",
                        expiry_date=today_d + timedelta(days=5),
                        expiry_date_type="EXPIRY",
                        received_date=today_d - timedelta(days=10),
                        initial_quantity=20,
                        remaining_quantity=8,
                        quarantined_quantity=0,
                        status="ACTIVE",
                        source_type="OPENING_ASSIGNMENT",
                    ),
                    InventoryLot(
                        public_id="lot_uxr_tdh_1",
                        source_namespace=ns,
                        product_id=p_milk_row.id,
                        location_id=loc_tdh_row.id,
                        lot_code="LOT-TDH-EXP3",
                        expiry_date=today_d + timedelta(days=3),
                        expiry_date_type="EXPIRY",
                        received_date=today_d - timedelta(days=10),
                        initial_quantity=30,
                        remaining_quantity=12,
                        quarantined_quantity=0,
                        status="ACTIVE",
                        source_type="OPENING_ASSIGNMENT",
                    ),
                ]
            )
            session.commit()

        r_bm_cg = client.get("/api/v1/recommendations/overview?window_days=7", headers=bm_h)
        assert r_bm_cg.status_code == 200
        bm_exp = r_bm_cg.json()["expiry_context"]
        assert bm_exp["has_lot_data"] is True
        assert len(bm_exp["items"]) == 1
        assert bm_exp["items"][0]["lot_code"] == "LOT-CG-EXP5"
        assert bm_exp["items"][0]["location_id"] == _LOC_CG

        # 9. Workspace location_id filter hides CG proposal when filtering TDH
        r_ws_tdh = client.get(
            f"/api/v1/decisions/workspace?location_id={_LOC_TDH}", headers=admin_h
        )
        assert r_ws_tdh.status_code == 200
        assert r_ws_tdh.json()["proposals"] == []
        r_ws_cg = client.get(
            f"/api/v1/decisions/workspace?location_id={_LOC_CG}", headers=admin_h
        )
        assert r_ws_cg.status_code == 200
        assert len(r_ws_cg.json()["proposals"]) == 1
        assert r_ws_cg.json()["proposals"][0]["source_alert_target_key"] == "PRODUCT:SKU-MILK"

        # 10. Direct approval on creation: non-approver gets 403, admin approves & creates task in 1 step
        bm_direct_res = client.post(
            "/api/v1/decisions/proposals",
            headers=bm_h,
            json={
                "title": "Quản lý chi nhánh thử tự phê duyệt trực tiếp",
                "proposal_type": "ASSORTMENT_FOCUS",
                "scope_filters": {
                    "location_id": _LOC_CG,
                    "category": "Gia vị",
                    "external_product_id": "SKU-OIL",
                    "window_days": 7,
                },
                "source_alert_target_key": "PRODUCT:SKU-OIL",
                "action_summary_vi": "Thử ban hành trực tiếp không có quyền phê duyệt.",
                "approve_immediately": True,
            },
        )
        assert bm_direct_res.status_code == 403, bm_direct_res.text

        admin_direct_res = client.post(
            "/api/v1/decisions/proposals",
            headers=admin_h,
            json={
                "title": "Admin ban hành trực tiếp xử lý Dầu ăn 1L",
                "proposal_type": "ASSORTMENT_FOCUS",
                "scope_filters": {
                    "location_id": _LOC_CG,
                    "category": "Gia vị",
                    "external_product_id": "SKU-OIL",
                    "window_days": 7,
                },
                "source_alert_target_key": "PRODUCT:SKU-OIL",
                "action_summary_vi": "Bổ sung trưng bày và kiểm tra tồn Dầu ăn 1L tại Cơ sở Cầu Giấy.",
                "approve_immediately": True,
                "create_operational_task": True,
            },
        )
        assert admin_direct_res.status_code == 201, admin_direct_res.text
        direct_body = admin_direct_res.json()
        assert direct_body["proposal"]["status"] == "APPROVED"
        assert direct_body["proposal"]["decided_by_display_name"] == "Admin UX"
        assert direct_body["proposal"]["linked_task_id"] is not None
        direct_event_types = {e["event_type"] for e in direct_body["audit_events"]}
        assert "CREATED" in direct_event_types
        assert "APPROVED" in direct_event_types
        assert "ACTION_EXECUTED" in direct_event_types
