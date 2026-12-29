"""End-to-end verification of Transfer-First Waterfall, Multi-Tier Velocity, 1-Click Quick-Execute Transfer, and Cash Deduction."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
import secrets

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import func, select

from app.core.config import Settings
from app.data_pipeline.config import PipelinePaths
from app.db.session import session_scope
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.purchasing.cost_sync import ensure_supplier_terms_coverage
from app.modules.purchasing.models import (
    Supplier,
    SupplierPaymentDisbursement,
    SupplierProductTerm,
)
from tests.replenishment.test_replenish_34_plans_allocation_and_drafts import (
    _login_headers,
    _override_settings,
    _publish_gold_batch,
)
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401

pytestmark = pytest.mark.postgres_integration

NS = "ns_smart_waterfall"
BOARD = "/api/v1/decisions/policy-board"
WH = "loc_wfwh000000000001"
ST1 = "loc_wfst100000000002"
ST2 = "loc_wfst200000000003"
PW = "SmartWaterfall#2026!"


def _seed_waterfall(tmp_path: Path, env: SalesPgTestContext) -> Settings:
    csv_path = tmp_path / "sales_wf.csv"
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
    # 1. SKU-PARTIAL & SKU-EMPTY have 20 days of steady sales (2 units/day -> 7d+2d+safety ~ 20 units required)
    for back in range(20, 0, -1):
        day = today - timedelta(days=back)
        rows.append(f"O{len(rows):05d},{day},SKU-PARTIAL,Cà phê hòa tan G7 hộp 21 gói,Trà & Cà phê,2,65000,CH_ST1,VND")
        rows.append(f"O{len(rows):05d},{day},SKU-EMPTY,Sữa đậu nành Fami lốc 6,Sữa,2,32000,CH_ST1,VND")
    # 2. SKU-NEW-SHORT has ONLY 3 days of sales (fails ML 14-day requirement, tests Tier-2 recent_days_used=7!)
    for back in range(3, 0, -1):
        day = today - timedelta(days=back)
        rows.append(f"O{len(rows):05d},{day},SKU-NEW-SHORT,Bánh quy Cosy gói 336g,Bánh kẹo,4,45000,CH_ST1,VND")

    _publish_gold_batch(
        csv_path,
        paths=PipelinePaths.from_settings(settings),
        rows=rows,
        source_namespace=NS,
        snapshot_id="snap_wf_v1",
        snapshot_version=1,
    )

    with session_scope(settings) as session:
        u_admin = AuthUser(
            username="wf_admin",
            display_name="Chủ hệ thống",
            password_hash=hash_password(PW),
            role="admin",
            is_admin=True,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_viewer = AuthUser(
            username="wf_viewer",
            display_name="Nhân viên xem",
            password_hash=hash_password(PW),
            role="viewer",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_branch = AuthUser(
            username="wf_st1",
            display_name="Quản lý Cơ sở 1",
            password_hash=hash_password(PW),
            role="branch_manager",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="SCOPED",
        )
        session.add_all([u_admin, u_viewer, u_branch])
        wh = OrgLocation(
            public_id=WH,
            source_namespace=NS,
            location_code="KHO-TONG",
            location_name="Kho tổng Hà Nội",
            location_type="WAREHOUSE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        st1 = OrgLocation(
            public_id=ST1,
            source_namespace=NS,
            location_code="CS1",
            location_name="Cơ sở Cầu Giấy",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        st2 = OrgLocation(
            public_id=ST2,
            source_namespace=NS,
            location_code="CS2",
            location_name="Cơ sở Đống Đa",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        cat = ProductCategory(
            public_id="cat_wf_1",
            source_namespace=NS,
            name="Hàng tiêu dùng",
            normalized_name="hàng tiêu dùng",
        )
        sup = Supplier(
            public_id="sup_wf_main",
            source_namespace=NS,
            supplier_code="NCC-WF",
            supplier_name="Tổng kho Phân phối Miền Bắc",
            status="ACTIVE",
            default_lead_time_days=2,
        )
        session.add_all([wh, st1, st2, cat, sup])
        session.flush()

        session.add(
            UserLocationMembership(
                user_id=u_branch.id,
                location_id=st1.id,
                source_namespace=NS,
                is_active=True,
            )
        )
        session.add(
            OrgChannelLocationMapping(
                public_id="cmap_wf_st1",
                source_namespace=NS,
                legacy_channel="CH_ST1",
                location_id=st1.id,
                mapping_status="VERIFIED",
            )
        )

        # Products:
        # 1) SKU-CENTRAL-FULL: brand new product (0 sales, NO SupplierProductTerm yet!), ST1=5 (< min 25), WH=740!
        # 2) SKU-NEW-SHORT: 3 days of sales (12 sold -> ~1.71/day), ST1=2 (< min 15), WH=500!
        # 3) SKU-PARTIAL: 2/day sales -> needs ~20 units, ST1=0, WH=8 (partial central -> HYBRID!)
        # 4) SKU-EMPTY: 2/day sales -> needs ~20 units, ST1=0, WH=0 (empty central -> BUY!)
        specs = [
            ("SKU-CENTRAL-FULL", "Bánh gạo One One gói 150g", "gói", Decimal("32000"), Decimal("22000"), 25, 5, 740, False),
            ("SKU-NEW-SHORT", "Bánh quy Cosy gói 336g", "gói", Decimal("45000"), Decimal("33000"), 15, 2, 500, False),
            ("SKU-PARTIAL", "Cà phê hòa tan G7 hộp 21 gói", "hộp", Decimal("65000"), Decimal("48000"), 10, 0, 8, True),
            ("SKU-EMPTY", "Sữa đậu nành Fami lốc 6", "lốc", Decimal("32000"), Decimal("24000"), 10, 0, 0, True),
        ]
        for sku, name, unit, sell, cost, reorder, st1_qty, wh_qty, add_term in specs:
            prod = Product(
                public_id=f"prod_wf_{sku.lower().replace('-', '_')}",
                source_namespace=NS,
                external_product_id=sku,
                product_name=name,
                category_id=cat.id,
                unit=unit,
                status="ACTIVE",
                selling_price=sell,
                cost_price=cost,
                reorder_point=reorder,
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            session.add(prod)
            session.flush()
            session.add(InventoryItem(product_id=prod.id, source_namespace=NS, on_hand_quantity=st1_qty + wh_qty))
            session.add(
                StockBalance(
                    source_namespace=NS,
                    location_id=st1.id,
                    product_id=prod.id,
                    opening_quantity=st1_qty,
                    on_hand_quantity=st1_qty,
                    reorder_level=reorder,
                )
            )
            if wh_qty > 0:
                session.add(
                    StockBalance(
                        source_namespace=NS,
                        location_id=wh.id,
                        product_id=prod.id,
                        opening_quantity=wh_qty,
                        on_hand_quantity=wh_qty,
                        reorder_level=0,
                    )
                )
            if sku == "SKU-CENTRAL-FULL":
                # Two FEFO lots at Kho tổng to verify earliest-expiry lot leaves first!
                session.add_all(
                    [
                        InventoryLot(
                            public_id="lot_wf_early",
                            source_namespace=NS,
                            location_id=wh.id,
                            product_id=prod.id,
                            lot_code="LOT-FEFO-EARLY",
                            expiry_date=today + timedelta(days=45),
                            received_date=today - timedelta(days=10),
                            initial_quantity=100,
                            remaining_quantity=100,
                        ),
                        InventoryLot(
                            public_id="lot_wf_late",
                            source_namespace=NS,
                            location_id=wh.id,
                            product_id=prod.id,
                            lot_code="LOT-FEFO-LATE",
                            expiry_date=today + timedelta(days=180),
                            received_date=today - timedelta(days=5),
                            initial_quantity=640,
                            remaining_quantity=640,
                        ),
                    ]
                )
            if add_term:
                session.add(
                    SupplierProductTerm(
                        public_id=f"spt_wf_{sku.lower().replace('-', '_')}",
                        source_namespace=NS,
                        supplier_id=sup.id,
                        product_id=prod.id,
                        purchase_unit=unit,
                        base_stock_unit=unit,
                        unit_conversion_factor=1,
                        contract_unit_price=cost,
                        lead_time_days=2,
                        moq_purchase_units=1,
                        order_multiple_purchase_units=1,
                        is_preferred=True,
                        is_active=True,
                    )
                )

        session.add(
            StockCutoverRun(
                public_id="scut_wf_1",
                source_namespace=NS,
                cutover_code="CUT-WF-1",
                status="APPLIED",
                reconcile_status="RECONCILED_OK",
                locations_count=3,
                products_count=len(specs),
                total_snapshot_qty=0,
                total_inventory_item_qty=0,
                staged_by_user_id=u_admin.id,
                applied_by_user_id=u_admin.id,
            )
        )
        session.commit()
    return settings


def test_waterfall_three_modes_velocity_zero_gaps_quick_execute_and_cash_deduction(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    settings = _seed_waterfall(tmp_path, sales_pg_env)

    # 0. Verify idempotent supplier terms coverage helper
    with session_scope(settings) as session:
        rep1 = ensure_supplier_terms_coverage(session, source_namespace=NS)
        assert rep1.terms_created == 2
        rep2 = ensure_supplier_terms_coverage(session, source_namespace=NS)
        assert rep2.terms_created == 0 and rep2.products_cost_updated == 0

    with _override_settings(settings), TestClient(app) as client:
        admin_h = _login_headers(client, "wf_admin", PW)
        viewer_h = _login_headers(client, "wf_viewer", PW)
        branch_h = _login_headers(client, "wf_st1", PW)

        res = client.get(BOARD, params={"location_id": ST1, "page_size": 50}, headers=admin_h)
        assert res.status_code == 200, res.text
        by_sku = {c["product_id"]: c for c in res.json()["cards"]}
        assert {"SKU-CENTRAL-FULL", "SKU-NEW-SHORT", "SKU-PARTIAL", "SKU-EMPTY"} <= set(by_sku)

        # Scenario 1: Kho tổng còn 740 gói (brand new product with 0 sales) -> Tier 3 BENCHMARK + TRANSFER_FROM_CENTRAL (0 đ)
        c_full = by_sku["SKU-CENTRAL-FULL"]
        assert c_full["daily_units"] is not None and c_full["daily_units"] > 0
        assert c_full["daily_basis"] == "BENCHMARK"
        assert c_full["days_of_cover"] is not None and c_full["days_of_cover"] > 0
        assert c_full["lane"] == "TRANSFER"
        assert c_full["central_units"] == 740
        fp_full = c_full["fulfillment_plan"]
        assert fp_full is not None
        assert fp_full["mode"] == "TRANSFER_FROM_CENTRAL"
        assert fp_full["transfer_qty"] == fp_full["required_units"] and fp_full["transfer_qty"] > 0
        assert fp_full["buy_qty"] == 0
        assert fp_full["estimated_buy_cost_vnd"] == 0
        assert fp_full["estimated_savings_vnd"] == fp_full["transfer_qty"] * 22000
        assert fp_full["central_available_before"] == 740
        assert fp_full["central_remaining_after"] == 740 - fp_full["transfer_qty"]
        assert "Chưa đủ lịch sử bán" not in (c_full["state_note_vi"] or "")

        # Also verify Tier-2 RECENT_SALES (3 days sold -> divided by min 7 days, NOT diluted by 30!)
        c_new = by_sku["SKU-NEW-SHORT"]
        assert c_new["daily_basis"] == "RECENT_SALES"
        assert c_new["daily_units"] is not None and c_new["daily_units"] >= 1.7  # 12 / 7 = 1.714
        assert c_new["days_of_cover"] is not None
        assert c_new["fulfillment_plan"]["mode"] == "TRANSFER_FROM_CENTRAL"
        assert c_new["lane"] == "TRANSFER"

        # Scenario 2: Kho tổng còn 8 hộp, cơ sở thiếu > 8 -> HYBRID_TRANSFER_AND_BUY
        c_part = by_sku["SKU-PARTIAL"]
        assert c_part["lane"] == "RESTOCK"
        fp_part = c_part["fulfillment_plan"]
        assert fp_part["mode"] == "HYBRID_TRANSFER_AND_BUY"
        assert fp_part["transfer_qty"] == 8
        assert fp_part["buy_qty"] == fp_part["required_units"] - 8 and fp_part["buy_qty"] > 0
        assert fp_part["estimated_buy_cost_vnd"] == fp_part["buy_qty"] * 48000
        assert fp_part["estimated_savings_vnd"] == 8 * 48000
        assert "1) Điều chuyển" in fp_part["summary_vi"] and "2) Nhập mua thêm" in fp_part["summary_vi"]

        # Scenario 3: Kho tổng đã hết (0) -> BUY_FROM_SUPPLIER with clear cost & margin
        c_empty = by_sku["SKU-EMPTY"]
        assert c_empty["lane"] == "RESTOCK"
        assert c_empty["days_of_cover"] == 0
        fp_empty = c_empty["fulfillment_plan"]
        assert fp_empty["mode"] == "BUY_FROM_SUPPLIER"
        assert fp_empty["transfer_qty"] == 0
        assert fp_empty["buy_qty"] >= fp_empty["required_units"] and fp_empty["buy_qty"] >= 18
        assert fp_empty["unit_cost_vnd"] == 24000
        assert fp_empty["estimated_buy_cost_vnd"] == fp_empty["buy_qty"] * 24000
        assert fp_empty["expected_gross_margin_pct"] == 25.0
        assert "Kho tổng Hà Nội đã hết (0 lốc)" in fp_empty["summary_vi"]

        # Cost-permission isolation for viewer
        res_v = client.get(BOARD, params={"location_id": ST1, "page_size": 50}, headers=viewer_h)
        assert res_v.status_code == 200
        for card in res_v.json()["cards"]:
            fp = card.get("fulfillment_plan")
            if fp:
                assert fp["unit_cost_vnd"] is None
                assert fp["estimated_buy_cost_vnd"] is None
                assert fp["estimated_savings_vnd"] is None
                assert fp["expected_gross_margin_pct"] is None
                assert "₫" not in fp["summary_vi"]

        # Scenario 4A: 1-Click Quick-Execute Transfer (FEFO + 0 VND cash outflow + RBAC + idempotency + card disappears!)
        transfer_qty = fp_full["transfer_qty"]
        # Branch manager (SCOPED to ST1) must NOT be allowed to pull stock from Kho tổng directly
        denied = client.post(
            "/api/v1/inventory/transfers/quick-execute",
            headers=branch_h,
            json={
                "source_location_id": WH,
                "destination_location_id": ST1,
                "mode": "EXECUTE_IMMEDIATELY",
                "idempotency_key": f"qtrf_deny_{secrets.token_hex(6)}",
                "lines": [{"product_id": "SKU-CENTRAL-FULL", "quantity": transfer_qty}],
            },
        )
        assert denied.status_code == 403

        idem_trf = f"qtrf_ok_{secrets.token_hex(6)}"
        exec_res = client.post(
            "/api/v1/inventory/transfers/quick-execute",
            headers=admin_h,
            json={
                "source_location_id": WH,
                "destination_location_id": ST1,
                "mode": "EXECUTE_IMMEDIATELY",
                "note": "Điều chuyển 1 chạm từ Kho tổng",
                "idempotency_key": idem_trf,
                "lines": [{"product_id": "SKU-CENTRAL-FULL", "quantity": transfer_qty}],
            },
        )
        assert exec_res.status_code == 201, exec_res.text
        exec_body = exec_res.json()
        assert exec_body["cash_outflow_vnd"] == "0"
        assert exec_body["transfer"]["status"] == "RECEIVED"
        assert exec_body["transfer"]["total_received_units"] == transfer_qty
        assert exec_body["transfer"]["total_in_transit_units"] == 0
        # FEFO lot verification: LOT-FEFO-EARLY was picked first
        moved_lots = exec_body["transfer"]["lines"][0]["lots"]
        assert moved_lots[0]["lot_code"] == "LOT-FEFO-EARLY"

        # Idempotent replay returns same transfer without moving stock twice
        replay_res = client.post(
            "/api/v1/inventory/transfers/quick-execute",
            headers=admin_h,
            json={
                "source_location_id": WH,
                "destination_location_id": ST1,
                "mode": "EXECUTE_IMMEDIATELY",
                "idempotency_key": idem_trf,
                "lines": [{"product_id": "SKU-CENTRAL-FULL", "quantity": transfer_qty}],
            },
        )
        assert replay_res.status_code == 201
        assert replay_res.json()["idempotent_replay"] is True
        assert replay_res.json()["transfer"]["transfer_id"] == exec_body["transfer"]["transfer_id"]

        # Verify exact balances, 0 supplier disbursements, balanced stock equation, and card cleared from /decisions
        with session_scope(settings) as session:
            wh_id = session.scalar(select(OrgLocation.id).where(OrgLocation.public_id == WH))
            st1_id = session.scalar(select(OrgLocation.id).where(OrgLocation.public_id == ST1))
            prod_id = session.scalar(select(Product.id).where(Product.external_product_id == "SKU-CENTRAL-FULL"))
            wh_bal = session.scalar(
                select(StockBalance).where(StockBalance.location_id == wh_id, StockBalance.product_id == prod_id)
            )
            st1_bal = session.scalar(
                select(StockBalance).where(StockBalance.location_id == st1_id, StockBalance.product_id == prod_id)
            )
            assert wh_bal is not None and wh_bal.on_hand_quantity == 740 - transfer_qty
            assert st1_bal is not None and st1_bal.on_hand_quantity == 5 + transfer_qty
            disb_cnt = session.scalar(
                select(func.count(SupplierPaymentDisbursement.id)).where(
                    SupplierPaymentDisbursement.source_namespace == NS
                )
            )
            assert int(disb_cnt or 0) == 0

        reconcile = client.get("/api/v1/inventory/reconcile", headers=admin_h)
        assert reconcile.status_code == 200
        assert reconcile.json()["equation_all_balanced"] is True
        assert reconcile.json()["in_transit_symmetrical"] is True

        after_trf_board = client.get(BOARD, params={"location_id": ST1, "page_size": 50}, headers=admin_h).json()
        assert "SKU-CENTRAL-FULL" not in {c["product_id"] for c in after_trf_board["cards"]}

        # Scenario 4B: Quick-Receipt (PAY_FULL) for SKU-EMPTY -> Stock increases + exact VND deducted from Operating Cashflow!
        cf_before = client.get(
            "/api/v1/purchasing/cashflow-summary",
            params={"preset": "today", "location_id": ST1},
            headers=admin_h,
        ).json()
        out_before = Decimal(cf_before["purchase_cash_out_vnd"])
        net_before = Decimal(cf_before["net_operating_cashflow_vnd"])

        buy_qty = max(25, fp_empty["buy_qty"])
        expected_spend = Decimal(buy_qty) * Decimal("24000")
        qr_res = client.post(
            "/api/v1/purchasing/quick-receipts",
            headers=admin_h,
            json={
                "destination_location_id": ST1,
                "supplier_id": fp_empty["supplier_id"],
                "settlement_mode": "PAY_FULL",
                "payment_method": "BANK_TRANSFER",
                "note": "Nhập bổ sung từ Hỗ trợ quyết định",
                "idempotency_key": f"qr_wf_{secrets.token_hex(6)}",
                "lines": [
                    {
                        "product_id": "SKU-EMPTY",
                        "quantity": buy_qty,
                        "unit_cost_vnd": "24000",
                    }
                ],
            },
        )
        assert qr_res.status_code == 201, qr_res.text
        qr_body = qr_res.json()
        assert qr_body["disbursement"] is not None
        assert Decimal(qr_body["disbursement"]["amount_vnd"]) == expected_spend

        cf_after = client.get(
            "/api/v1/purchasing/cashflow-summary",
            params={"preset": "today", "location_id": ST1},
            headers=admin_h,
        ).json()
        assert Decimal(cf_after["purchase_cash_out_vnd"]) == out_before + expected_spend
        assert Decimal(cf_after["net_operating_cashflow_vnd"]) == net_before - expected_spend

        after_buy_board = client.get(BOARD, params={"location_id": ST1, "page_size": 50}, headers=admin_h).json()
        assert "SKU-EMPTY" not in {c["product_id"] for c in after_buy_board["cards"]}
