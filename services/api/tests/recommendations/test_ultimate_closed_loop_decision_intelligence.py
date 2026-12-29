"""End-to-end PostgreSQL integration test covering ALL 6 pillars of Ultimate Closed-Loop Decision Intelligence."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
import secrets

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app.core.config import Settings
from app.data_pipeline.config import PipelinePaths
from app.db.session import session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.commerce.models import (
    CommerceBackInStockAlert,
    CommerceExpiryMarkdownOffer,
    CommerceProductProfile,
)
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.marketing.models import MarketingCampaign
from app.modules.messaging.models import MsgPolicyDirective
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.products.models import InventoryItem, Product, ProductCategory, ProductPriceAudit
from app.modules.purchasing.models import Supplier, SupplierProductTerm
from tests.replenishment.test_replenish_34_plans_allocation_and_drafts import (
    _login_headers,
    _override_settings,
    _publish_gold_batch,
)
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401

pytestmark = pytest.mark.postgres_integration

NS = "ns_ultimate_closed_loop"
BOARD = "/api/v1/decisions/policy-board"
WH = "loc_ultwh00000000001"
STA = "loc_ultsta0000000002"
STB = "loc_ultstb0000000003"
PW = "UltimateLoop#2026!"


def _seed_six_pillars(tmp_path: Path, env: SalesPgTestContext) -> Settings:
    csv_path = tmp_path / "sales_ult.csv"
    settings = Settings(
        api_env="development",
        data_source_path=csv_path,
        analytics_source_mode="gold",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace=NS,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        database_url=env.scoped_dsn,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    today = business_today_vn()
    rows: list[str] = []
    # Loss-selling SKU (sold at 25,000 VND while cost is 30,000 VND)
    for back in (1, 2, 3, 4):
        day = today - timedelta(days=back)
        rows.append(f"O{len(rows):05d},{day},ULT-LOSS-05,Trà túi lọc bán lỗ,Bánh kẹo,4,25000,CH_STA,VND")
    # Surge SKU: previous 7d = 2 units (1 order), current 7d = 15 units (5 orders -> +650% surge!)
    rows.append(f"O{len(rows):05d},{today - timedelta(days=10)},ULT-SURGE-07,Nước ép dưa hấu tăng mạnh,Bánh kẹo,2,35000,CH_STA,VND")
    for back in (1, 2, 3, 4, 5):
        day = today - timedelta(days=back)
        rows.append(f"O{len(rows):05d},{day},ULT-SURGE-07,Nước ép dưa hấu tăng mạnh,Bánh kẹo,3,35000,CH_STA,VND")
    # Steady sales at Store A for BUY SKUs & Peer SKU
    for back in range(14, 0, -1):
        day = today - timedelta(days=back)
        rows.append(f"O{len(rows):05d},{day},ULT-BUY-03,Sô-cô-la cao cấp,Bánh kẹo,2,120000,CH_STA,VND")
        rows.append(f"O{len(rows):05d},{day},ULT-BUY-04,Hộp quà Tết cao cấp,Bánh kẹo,2,350000,CH_STA,VND")
        rows.append(f"O{len(rows):05d},{day},ULT-PEER-02,Kẹo dẻo trái cây,Bánh kẹo,2,40000,CH_STA,VND")
    # Slow sales at Store B for ULT-PEER-02 (1 unit in 20d -> huge >1000d cover surplus!)
    rows.append(f"O{len(rows):05d},{today - timedelta(days=20)},ULT-PEER-02,Kẹo dẻo trái cây,Bánh kẹo,1,40000,CH_STB,VND")

    _publish_gold_batch(
        csv_path,
        paths=PipelinePaths.from_settings(settings),
        rows=rows,
        source_namespace=NS,
        snapshot_id="snap_ult_v1",
        snapshot_version=1,
    )

    now = datetime.now(timezone.utc)
    with session_scope(settings) as session:
        u_admin = AuthUser(
            username="ult_admin",
            display_name="Chủ hệ thống",
            password_hash=hash_password(PW),
            role="admin",
            is_admin=True,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_viewer = AuthUser(
            username="ult_viewer",
            display_name="Nhân viên xem",
            password_hash=hash_password(PW),
            role="viewer",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add_all([u_admin, u_viewer])

        wh = OrgLocation(
            public_id=WH,
            source_namespace=NS,
            location_code="KHO-TONG",
            location_name="Kho tổng Hà Nội",
            location_type="WAREHOUSE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        sta = OrgLocation(
            public_id=STA,
            source_namespace=NS,
            location_code="CS-A",
            location_name="Cơ sở A (Thiếu hàng)",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        stb = OrgLocation(
            public_id=STB,
            source_namespace=NS,
            location_code="CS-B",
            location_name="Cơ sở B (Đang dư lớn)",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        session.add_all([wh, sta, stb])
        session.flush()

        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="cmap_ult_sta",
                    source_namespace=NS,
                    legacy_channel="CH_STA",
                    location_id=sta.id,
                    mapping_status="VERIFIED",
                ),
                OrgChannelLocationMapping(
                    public_id="cmap_ult_stb",
                    source_namespace=NS,
                    legacy_channel="CH_STB",
                    location_id=stb.id,
                    mapping_status="VERIFIED",
                ),
            ]
        )

        cat = ProductCategory(
            source_namespace=NS,
            name="Bánh kẹo",
            normalized_name="banh keo",
            is_active=True,
        )
        sup = Supplier(
            public_id="sup_ult_01",
            source_namespace=NS,
            supplier_code="NCC-ULT",
            supplier_name="Nhà cung cấp Toàn Cầu",
            status="ACTIVE",
        )
        session.add_all([cat, sup])
        session.flush()

        # (ext_id, code, name, sell, cost, min_stock, wh_qty, sta_qty, stb_qty)
        specs = [
            ("ULT-CENTRAL-01", "SP9101", "Bánh quy bơ Kho tổng sẵn", 50_000, 32_000, 15, 300, 2, 20),
            ("ULT-PEER-02", "SP9102", "Kẹo dẻo trái cây", 40_000, 24_000, 12, 0, 1, 200),
            ("ULT-BUY-03", "SP9103", "Sô-cô-la cao cấp", 120_000, 60_000, 15, 0, 0, 10),
            ("ULT-BUY-04", "SP9104", "Hộp quà Tết cao cấp", 350_000, 300_000, 20, 0, 0, 5),
            ("ULT-LOSS-05", "SP9105", "Trà túi lọc bán lỗ", 25_000, 30_000, 10, 50, 40, 40),
            ("ULT-EXP-06", "SP9106", "Sữa chua uống cận hạn", 30_000, 18_000, 10, 20, 35, 25),
            ("ULT-SURGE-07", "SP9107", "Nước ép dưa hấu tăng mạnh", 35_000, 20_000, 8, 100, 45, 40),
        ]
        prods: dict[str, Product] = {}
        for ext_id, pcode, pname, sell, cost, min_s, q_wh, q_a, q_b in specs:
            prod = Product(
                public_id=f"prd_ult_{pcode.lower()}",
                source_namespace=NS,
                external_product_id=ext_id,
                product_code=pcode,
                product_name=pname,
                category_id=cat.id,
                unit="gói",
                purchase_unit="gói",
                unit_conversion_factor=Decimal("1"),
                selling_price=Decimal(sell),
                cost_price=Decimal(cost),
                currency="VND",
                reorder_point=min_s,
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            session.add(prod)
            session.flush()
            prods[ext_id] = prod

            session.add(
                InventoryItem(
                    source_namespace=NS,
                    product_id=prod.id,
                    on_hand_quantity=q_wh + q_a + q_b,
                )
            )
            session.add(
                CommerceProductProfile(
                    source_namespace=NS,
                    product_id=prod.id,
                    slug=f"slug-{pcode.lower()}",
                    is_published_online=True,
                    is_featured=False,
                    created_at=now,
                    updated_at=now,
                )
            )
            session.add(
                SupplierProductTerm(
                    public_id=f"spt_{pcode.lower()}",
                    source_namespace=NS,
                    supplier_id=sup.id,
                    product_id=prod.id,
                    purchase_unit="gói",
                    base_stock_unit="gói",
                    unit_conversion_factor=1,
                    contract_unit_price=Decimal(cost),
                    lead_time_days=2,
                    moq_purchase_units=1,
                    order_multiple_purchase_units=1,
                    is_preferred=True,
                    is_active=True,
                )
            )
            for loc_obj, qty in ((wh, q_wh), (sta, q_a), (stb, q_b)):
                session.add(
                    StockBalance(
                        source_namespace=NS,
                        location_id=loc_obj.id,
                        product_id=prod.id,
                        opening_quantity=qty,
                        posted_movements_net=0,
                        on_hand_quantity=qty,
                        reserved_quantity=0,
                        reorder_level=min_s,
                        inbound_in_transit_quantity=0,
                        outbound_in_transit_quantity=0,
                        pending_po_inbound_quantity=0,
                        latest_verified_unit_cost=Decimal(cost),
                        verified_costed_quantity=qty,
                        verified_cost_pool_amount=Decimal(qty * cost),
                    )
                )

        # Near-expiry lot on ULT-EXP-06 at Store A
        session.add(
            InventoryLot(
                public_id="lot_ult_exp_06",
                source_namespace=NS,
                location_id=sta.id,
                product_id=prods["ULT-EXP-06"].id,
                lot_code="LOT-EXP-9106",
                expiry_date=today + timedelta(days=5),
                received_date=today - timedelta(days=10),
                initial_quantity=35,
                remaining_quantity=35,
            )
        )
        # Online waiting alert on ULT-BUY-03 at Store A
        session.add(
            CommerceBackInStockAlert(
                public_id=f"bis_{secrets.token_hex(8)}",
                source_namespace=NS,
                product_id=prods["ULT-BUY-03"].id,
                location_id=sta.id,
                session_hash=secrets.token_hex(16),
                status="WAITING",
                created_at=now,
            )
        )
        # Inventory cutover applied
        session.add(
            StockCutoverRun(
                public_id="scut_ult_1",
                source_namespace=NS,
                cutover_code="CUT-ULT-1",
                status="APPLIED",
                reconcile_status="RECONCILED_OK",
                locations_count=3,
                products_count=len(specs),
                total_snapshot_qty=0,
                total_inventory_item_qty=0,
                staged_by_user_id=u_admin.id,
                applied_by_user_id=u_admin.id,
                applied_at=now,
            )
        )
        session.commit()
    return settings


def test_ultimate_six_pillar_decision_intelligence_end_to_end(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    settings = _seed_six_pillars(tmp_path, sales_pg_env)
    with _override_settings(settings):
        client = TestClient(app)
        admin_hdr = _login_headers(client, "ult_admin", PW)
        viewer_hdr = _login_headers(client, "ult_viewer", PW)

        # -------------------------------------------------------------------
        # PILLAR 1: 3-Tier Waterfall + VND Impact + Online Signal + 100% Velocity
        # -------------------------------------------------------------------
        board_resp = client.get(f"{BOARD}?location_id={STA}&page_size=50", headers=admin_hdr)
        assert board_resp.status_code == 200, board_resp.text
        board = board_resp.json()
        cards = board["cards"]
        by_pid = {(c["kind"], c["product_id"]): c for c in cards}

        for c in cards:
            if c["lane"] in ("RESTOCK", "TRANSFER"):
                assert c["daily_units"] is not None and c["daily_units"] > 0
                assert c["days_of_cover"] is not None

        c_central = by_pid[("RESTOCK", "ULT-CENTRAL-01")]
        assert c_central["fulfillment_plan"]["mode"] == "TRANSFER_FROM_CENTRAL"
        assert c_central["fulfillment_plan"]["buy_qty"] == 0
        assert c_central["fulfillment_plan"]["estimated_buy_cost_vnd"] == 0
        assert c_central["fulfillment_plan"]["central_transfer_qty"] > 0
        assert c_central["lane"] == "TRANSFER"
        assert c_central["capital_saved_vnd"] > 0
        assert c_central["financial_impact_vnd"] > 0

        c_peer = by_pid[("RESTOCK", "ULT-PEER-02")]
        assert c_peer["fulfillment_plan"]["mode"] == "TRANSFER_FROM_PEER_STORE"
        assert c_peer["fulfillment_plan"]["peer_location_id"] == STB
        assert c_peer["fulfillment_plan"]["peer_transfer_qty"] > 0
        assert c_peer["fulfillment_plan"]["buy_qty"] == 0
        assert c_peer["fulfillment_plan"]["estimated_buy_cost_vnd"] == 0
        assert c_peer["lane"] == "TRANSFER"
        assert c_peer["capital_saved_vnd"] > 0

        c_buy1 = by_pid[("RESTOCK", "ULT-BUY-03")]
        assert c_buy1["fulfillment_plan"]["mode"] == "BUY_FROM_SUPPLIER"
        assert c_buy1["fulfillment_plan"]["buy_qty"] > 0
        assert c_buy1["fulfillment_plan"]["estimated_buy_cost_vnd"] > 0
        assert c_buy1["online_waiting_customers"] == 1
        assert c_buy1["lane"] == "RESTOCK"

        # Viewer cost-hiding RBAC
        v_board = client.get(f"{BOARD}?location_id={STA}&page_size=50", headers=viewer_hdr).json()
        assert v_board["cost_visible"] is False
        for vc in v_board["cards"]:
            assert vc["unit_cost_vnd"] is None
            assert vc["capital_saved_vnd"] is None
            if vc["fulfillment_plan"]:
                assert vc["fulfillment_plan"]["estimated_buy_cost_vnd"] is None
                assert vc["fulfillment_plan"]["estimated_savings_vnd"] is None

        # -------------------------------------------------------------------
        # PILLAR 2: True Closed-Loop Execution (Price + Revert, Clearance -> Shop, Min-Stock)
        # -------------------------------------------------------------------
        price_exec = client.post(
            f"{BOARD}/approve",
            headers=admin_hdr,
            json={
                "kind": "REVIEW_PRICE",
                "product_id": "ULT-LOSS-05",
                "location_id": STA,
                "new_selling_price_vnd": 38000,
                "notify_branch_managers": True,
                "idempotency_key": f"prc_{secrets.token_hex(8)}",
            },
        )
        assert price_exec.status_code == 200, price_exec.text
        p_data = price_exec.json()
        assert p_data["applied_selling_price_vnd"] == 38000
        assert p_data["previous_selling_price_vnd"] == 25000
        assert p_data["price_audit_id"]
        with session_scope(settings) as session:
            refreshed = session.scalar(
                select(Product).where(Product.source_namespace == NS, Product.external_product_id == "ULT-LOSS-05")
            )
            assert int(refreshed.selling_price) == 38000
            audit = session.scalar(
                select(ProductPriceAudit).where(ProductPriceAudit.public_id == p_data["price_audit_id"])
            )
            assert audit is not None and int(audit.new_price) == 38000

        rev_resp = client.post(
            f"{BOARD}/revert-price",
            headers=admin_hdr,
            json={"price_audit_id": p_data["price_audit_id"]},
        )
        assert rev_resp.status_code == 200, rev_resp.text
        assert rev_resp.json()["restored_price_vnd"] == 25000
        with session_scope(settings) as session:
            refreshed = session.scalar(
                select(Product).where(Product.source_namespace == NS, Product.external_product_id == "ULT-LOSS-05")
            )
            assert int(refreshed.selling_price) == 25000

        clr_exec = client.post(
            f"{BOARD}/approve",
            headers=admin_hdr,
            json={
                "kind": "CLEAR_STOCK",
                "product_id": "ULT-EXP-06",
                "location_id": STA,
                "discount_pct": 30,
                "publish_to_shop": True,
                "notify_branch_managers": True,
                "idempotency_key": f"clr_{secrets.token_hex(8)}",
            },
        )
        assert clr_exec.status_code == 200, clr_exec.text
        clr_data = clr_exec.json()
        assert clr_data["campaign_code"]
        assert clr_data["expiry_offer_id"]
        with session_scope(settings) as session:
            offer = session.scalar(
                select(CommerceExpiryMarkdownOffer).where(
                    CommerceExpiryMarkdownOffer.public_id == clr_data["expiry_offer_id"]
                )
            )
            assert offer is not None and offer.status == "ACTIVE"
            camp = session.scalar(
                select(MarketingCampaign).where(MarketingCampaign.campaign_code == clr_data["campaign_code"])
            )
            assert camp is not None and camp.status == "ACTIVE" and camp.exposure_channel == "ONLINE_STOREFRONT"

        min_exec = client.post(
            f"{BOARD}/approve",
            headers=admin_hdr,
            json={
                "kind": "RAISE_MIN_STOCK",
                "product_id": "ULT-SURGE-07",
                "location_id": STA,
                "new_reorder_level": 28,
                "idempotency_key": f"min_{secrets.token_hex(8)}",
            },
        )
        assert min_exec.status_code == 200, min_exec.text
        assert min_exec.json()["applied_reorder_level"] == 28
        with session_scope(settings) as session:
            bal = session.scalar(
                select(StockBalance)
                .join(Product, Product.id == StockBalance.product_id)
                .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
                .where(
                    StockBalance.source_namespace == NS,
                    Product.external_product_id == "ULT-SURGE-07",
                    OrgLocation.public_id == STA,
                )
            )
            assert bal is not None and bal.reorder_level == 28

        # -------------------------------------------------------------------
        # PILLAR 3: Smart Budget-Constrained Batch Optimizer & Batch Execution
        # -------------------------------------------------------------------
        opt_resp = client.post(
            f"{BOARD}/optimize-batch",
            headers=admin_hdr,
            json={
                "budget_vnd": 2_000_000,
                "location_id": STA,
                "horizon_days": 7,
                "include_zero_cost_actions": True,
            },
        )
        assert opt_resp.status_code == 200, opt_resp.text
        opt = opt_resp.json()
        assert opt["total_buy_cost_vnd"] <= 2_000_000
        zero_types = {it["action_type"] for it in opt["zero_cost_items"]}
        assert "TRANSFER_CENTRAL" in zero_types
        assert "TRANSFER_PEER" in zero_types
        assert opt["selected_buy_count"] >= 1
        assert opt["deferred_buy_count"] >= 1

        cf_before = client.get("/api/v1/purchasing/cashflow-summary?preset=30d", headers=admin_hdr).json()
        net_before = int(round(float(Decimal(str(cf_before["net_operating_cashflow_vnd"])))))

        chosen_items = [
            {
                "item_key": it["item_key"],
                "action_type": it["action_type"],
                "kind": it["kind"],
                "product_id": it["product_id"],
                "location_id": it["location_id"],
                "source_location_id": it["source_location_id"],
                "supplier_id": it["supplier_id"],
                "quantity": it["quantity"],
                "unit_cost_vnd": it["unit_cost_vnd"],
            }
            for it in [
                *[x for x in opt["zero_cost_items"] if x["action_type"] in ("TRANSFER_CENTRAL", "TRANSFER_PEER")],
                *opt["selected_buy_items"],
            ]
        ]
        exec_resp = client.post(
            f"{BOARD}/execute-batch",
            headers=admin_hdr,
            json={
                "items": chosen_items,
                "horizon_days": 7,
                "payment_mode": "PAY_FULL",
                "idempotency_key": f"execb_{secrets.token_hex(8)}",
            },
        )
        assert exec_resp.status_code == 200, exec_resp.text
        exec_data = exec_resp.json()
        assert exec_data["failed_count"] == 0, exec_data
        assert len(exec_data["created_transfer_codes"]) == 2
        assert len(exec_data["created_receipt_codes"]) >= 1
        assert exec_data["total_cash_deducted_vnd"] > 0
        assert exec_data["total_capital_saved_vnd"] > 0

        cf_after = client.get("/api/v1/purchasing/cashflow-summary?preset=30d", headers=admin_hdr).json()
        net_after = int(round(float(Decimal(str(cf_after["net_operating_cashflow_vnd"])))))
        assert net_before - net_after == exec_data["total_cash_deducted_vnd"]

        with session_scope(settings) as session:
            directives_cnt = len(
                session.scalars(select(MsgPolicyDirective).where(MsgPolicyDirective.source_namespace == NS)).all()
            )
            assert directives_cnt >= 2

        # -------------------------------------------------------------------
        # PILLAR 4: Streaming Grounded AI Decision Advisor SSE Endpoint
        # -------------------------------------------------------------------
        stream_resp = client.post(
            f"{BOARD}/ai-advise/stream",
            headers=admin_hdr,
            json={
                "kind": "RESTOCK",
                "product_id": "ULT-BUY-04",
                "location_id": STA,
                "horizon_days": 7,
                "what_if_qty": 12,
            },
        )
        assert stream_resp.status_code == 200
        assert "text/event-stream" in stream_resp.headers["content-type"]
        body = stream_resp.text
        assert "event: delta" in body
        assert "event: done" in body
        assert "Chẩn đoán cốt lõi" in body

        # -------------------------------------------------------------------
        # PILLAR 5: Auto-ROI Outcome Scoreboard (Admin & Viewer RBAC)
        # -------------------------------------------------------------------
        roi_resp = client.get(f"{BOARD}/auto-outcomes?window_days=30&location_id={STA}", headers=admin_hdr)
        assert roi_resp.status_code == 200, roi_resp.text
        roi = roi_resp.json()
        assert roi["total_executed_count"] >= 4
        assert roi["transfer_count"] >= 2
        assert roi["purchase_count"] >= 1
        assert roi["clearance_count"] >= 1
        assert roi["total_capital_saved_vnd"] > 0
        assert roi["rescued_items_count"] >= 1

        v_roi = client.get(f"{BOARD}/auto-outcomes?window_days=30&location_id={STA}", headers=viewer_hdr).json()
        assert v_roi["cost_visible"] is False
        assert v_roi["total_capital_saved_vnd"] is None
