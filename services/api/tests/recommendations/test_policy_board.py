"""Policy board: what each branch needs, one-tap approval into drafts, and the alerts that lead there.

Runs on real PostgreSQL and a real Gold snapshot. Nothing here calls an AI provider.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import secrets
import threading
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete, func, select

from app.core.config import Settings
from app.data_pipeline.config import PipelinePaths
from app.db.session import session_scope
from app.main import app
from app.modules.advisor import service as advisor_service
from app.modules.alerts.models import AlertEvent, AlertOperationalTask, AlertRuleConfig
from app.modules.alerts.service import _best_of_each_kind_first, run_alert_evaluation_scan
from app.modules.audit.models import CentralAuditEvent
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.models import StockBalance, StockCutoverRun, StockTransfer, StockTransferLine
from app.modules.jobs.models import PlatformJob
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation, UserLocationMembership
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.purchasing.models import PurchaseOrder, PurchaseOrderLine, Supplier, SupplierProductTerm
from app.modules.recommendations import policy_rows
from app.modules.recommendations.models import DecisionProposal
from app.modules.recommendations.policy_cards import conflicts_of, num
from app.modules.recommendations.policy_rows import (
    OVERSTOCK_DECISIONS_PER_STORE,
    PolicyRow,
    clearance_discount,
    suggested_price,
)
from app.modules.recommendations import policy_warmer
from app.modules.recommendations.policy_warmer import PolicyBoardWarmer, note_visit, warm_once
from app.modules.replenishment import ready as replenishment_ready
from app.modules.replenishment.models import ReplenishmentPlan
from tests.replenishment.test_replenish_34_plans_allocation_and_drafts import (
    _login_headers,
    _override_settings,
    _publish_gold_batch,
)
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401

NS = "ns_policy_board"
BOARD = "/api/v1/decisions/policy-board"
WH, Q1, Q7 = "loc_pbwh000000000001", "loc_pbq1000000000002", "loc_pbq7000000000003"
PASSWORD = "Policy#Board2026!"
LAST_DAY = date(2026, 4, 28)

# id: (name, units a day at Q1, stock at Q1, stock at the warehouse, has supplier terms)
ITEMS = {
    "SKU-ZERO": ("Mì Hảo Hảo tôm chua cay thùng 30 gói", 6, 0, 300, True),
    "SKU-BUY": ("Nước suối La Vie 500ml", 5, 2, 0, True),
    "SKU-NOTERM": ("Ly sứ cao cấp", 3, 1, 0, False),
    "SKU-EXP": ("Sữa tươi TH hộp 1L", 6, 10, 300, True),
    "SKU-SURGE": ("Gạo ST25 túi 5kg", 1, 60, 300, True),
    "SKU-OLD": ("Nồi inox 3 đáy", 0, 90, 0, True),
}


def _seed(tmp_path: Path, env: SalesPgTestContext) -> Settings:
    csv = tmp_path / "sales.csv"
    settings = Settings(
        api_env="development",
        data_source_path=csv,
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
    rows: list[str] = []
    for back in range(27, -1, -1):
        day = LAST_DAY - timedelta(days=back)
        for sku, (name, per_day, *_rest) in ITEMS.items():
            # The rice sold one bag a day until last week, then four
            units = 4 if sku == "SKU-SURGE" and back < 7 else per_day
            if units:
                rows.append(f"O{len(rows):05d},{day},{sku},{name},Hàng khô,{units},50000,CH_Q1,VND")
        rows.append(f"O{len(rows):05d},{day},SKU-ZERO,{ITEMS['SKU-ZERO'][0]},Hàng khô,1,50000,CH_Q7,VND")
    _publish_gold_batch(
        csv,
        paths=PipelinePaths.from_settings(settings),
        rows=rows,
        source_namespace=NS,
        snapshot_id="snap_policy_v1",
        snapshot_version=1,
    )
    with session_scope(settings) as session:
        users = {
            name: AuthUser(
                username=name,
                display_name=name.replace("_", " ").title(),
                password_hash=hash_password(PASSWORD),
                role=role,
                is_admin=False,
                is_active=True,
                must_change_password=False,
                location_access_mode=mode,
            )
            for name, role, mode in (
                ("pb_manager", "manager", "ALL_LOCATIONS"),
                ("pb_analyst", "analyst", "ALL_LOCATIONS"),
                ("pb_viewer", "viewer", "ALL_LOCATIONS"),
                ("pb_q7", "manager", "SCOPED"),
            )
        }
        session.add_all(users.values())
        places = {
            pub: OrgLocation(
                public_id=pub,
                source_namespace=NS,
                location_code=code,
                location_name=name,
                location_type=kind,
                status="ACTIVE",
                is_system_unknown=False,
            )
            for pub, code, name, kind in (
                (WH, "KHO", "Kho Trung Tâm", "WAREHOUSE"),
                (Q1, "CS1", "Cơ sở Cầu Giấy", "STORE"),
                (Q7, "CS2", "Cơ sở Phố Xốm", "STORE"),
            )
        }
        category = ProductCategory(public_id="cat_pb", source_namespace=NS, name="Hàng khô", normalized_name="hàng khô")
        supplier = Supplier(
            public_id="sup_pb",
            source_namespace=NS,
            supplier_code="NCC-PB",
            supplier_name="Nhà phân phối Miền Bắc",
            status="ACTIVE",
            default_lead_time_days=2,
        )
        session.add_all([*places.values(), category, supplier])
        session.flush()
        session.add(
            UserLocationMembership(
                user_id=users["pb_q7"].id, location_id=places[Q7].id, source_namespace=NS, is_active=True
            )
        )
        for channel, pub in (("CH_Q1", Q1), ("CH_Q7", Q7)):
            session.add(
                OrgChannelLocationMapping(
                    public_id=f"cmap_{channel}",
                    source_namespace=NS,
                    legacy_channel=channel,
                    location_id=places[pub].id,
                    mapping_status="VERIFIED",
                )
            )
        for sku, (name, _, at_q1, at_wh, has_terms) in ITEMS.items():
            product = Product(
                public_id=f"prod_pb_{sku.lower()}",
                source_namespace=NS,
                external_product_id=sku,
                product_name=name,
                category_id=category.id,
                unit="thùng",
                status="ACTIVE",
                selling_price=Decimal("50000"),
                reorder_point=5,
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            session.add(product)
            session.flush()
            session.add(
                InventoryItem(product_id=product.id, source_namespace=NS, on_hand_quantity=at_q1 + at_wh)
            )
            for pub, units in ((Q1, at_q1), (WH, at_wh)):
                if pub == WH and units == 0:
                    continue  # the warehouse does not carry this item
                session.add(
                    StockBalance(
                        source_namespace=NS,
                        location_id=places[pub].id,
                        product_id=product.id,
                        opening_quantity=units,
                        on_hand_quantity=units,
                        reorder_level=5,
                    )
                )
            if sku == "SKU-ZERO":
                session.add(
                    StockBalance(
                        source_namespace=NS,
                        location_id=places[Q7].id,
                        product_id=product.id,
                        opening_quantity=0,
                        on_hand_quantity=0,
                        reorder_level=5,
                    )
                )
            if has_terms:
                session.add(
                    SupplierProductTerm(
                        public_id=f"spt_{sku.lower()}",
                        source_namespace=NS,
                        supplier_id=supplier.id,
                        product_id=product.id,
                        purchase_unit="Kiện",
                        base_stock_unit="thùng",
                        unit_conversion_factor=10,
                        contract_unit_price=Decimal("400000"),
                        lead_time_days=2,
                        is_preferred=True,
                        is_active=True,
                    )
                )
            if sku == "SKU-EXP":
                session.add(
                    InventoryLot(
                        public_id="lot_pb_exp",
                        source_namespace=NS,
                        location_id=places[Q1].id,
                        product_id=product.id,
                        lot_code="LO-CAN-HAN",
                        expiry_date=business_today_vn() + timedelta(days=5),
                        received_date=business_today_vn() - timedelta(days=30),
                        initial_quantity=at_q1,
                        remaining_quantity=at_q1,
                    )
                )
        session.add(
            StockCutoverRun(
                public_id="scut_pb",
                source_namespace=NS,
                cutover_code="CUT-PB",
                status="APPLIED",
                reconcile_status="RECONCILED_OK",
                locations_count=3,
                products_count=len(ITEMS),
                total_snapshot_qty=0,
                total_inventory_item_qty=0,
                staged_by_user_id=users["pb_manager"].id,
                applied_by_user_id=users["pb_manager"].id,
            )
        )
        session.commit()
    return settings


def _card(client: TestClient, headers: dict[str, str], sku: str, **params: object) -> dict:
    res = client.get(BOARD, params={"product_id": sku, "location_id": Q1, **params}, headers=headers)
    assert res.status_code == 200, res.text
    cards = [c for c in res.json()["cards"] if c["location_id"] == Q1]
    assert len(cards) == 1, cards
    return cards[0]


def _body(sku: str, kind: str = "RESTOCK", **extra: object) -> dict:
    return {
        "kind": kind,
        "product_id": sku,
        "location_id": Q1,
        "idempotency_key": f"test-{secrets.token_hex(8)}",
        **extra,
    }


def _count(settings: Settings, model: type) -> int:
    with session_scope(settings) as session:
        return int(session.scalar(select(func.count()).select_from(model)) or 0)


def test_board_shows_each_situation_and_respects_cost_and_branch_access(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    settings = _seed(tmp_path, sales_pg_env)
    with _override_settings(settings), TestClient(app) as client:
        manager = _login_headers(client, "pb_manager", PASSWORD)
        board = client.get(BOARD, headers=manager)
        assert board.status_code == 200, board.text
        body = board.json()
        assert body["as_of_sales_date"] == LAST_DAY.isoformat()
        assert body["data_classification"] == "DEMO_SYNTHETIC_DATA"
        assert body["can_approve"] is True and body["cost_visible"] is True
        # Four items short at Cầu Giấy, one at Phố Xốm
        assert body["kpis"]["stockout_count"] == 5
        assert body["kpis"]["stockout_critical_count"] == 5
        assert body["kpis"]["surge_count"] == 1
        assert body["group_counts"]["OVERSTOCK_EXPIRY"] == 2
        assert body["cards"][0]["severity"] == "CRITICAL" and body["cards"][0]["days_of_cover"] == 0

        # Nothing left on the shelf: the warehouse has plenty, so move stock instead of buying
        empty = _card(client, manager, "SKU-ZERO")
        assert empty["badge_vi"] == "Khẩn cấp" and empty["sellable_units"] == 0
        assert empty["headline_vi"].startswith("Đã hết hàng bán được tại Cơ sở Cầu Giấy (Dự báo 7 ngày tới cần 42 thùng)")
        assert [a["action"] for a in empty["actions"]] == ["TRANSFER"]
        assert empty["actions"][0]["source_location_name"] == "Kho Trung Tâm"
        assert empty["actions"][0]["base_qty"] >= 42
        assert empty["state"] == "READY" and empty["conflicts"] == []

        # No other branch can help: buy whole cases, with the cost shown to those allowed to see it
        buy = _card(client, manager, "SKU-BUY")
        assert buy["headline_vi"].startswith("Còn bán được 2 thùng tại Cơ sở Cầu Giấy — dự kiến hết trong 0,4 ngày")
        purchase = buy["actions"][0]
        assert purchase["action"] == "BUY" and purchase["base_qty"] == purchase["purchase_qty"] * 10
        assert "vốn dự kiến" in purchase["text_vi"]
        assert Decimal(purchase["estimated_cost_vnd"]) == purchase["purchase_qty"] * 400000

        # No supplier terms: still says how much is missing, and where to fix it
        setup = _card(client, manager, "SKU-NOTERM")
        assert setup["state"] == "NEEDS_SETUP"
        assert setup["actions"][0]["action"] == "REFERENCE_SHORTFALL" and setup["actions"][0]["base_qty"] >= 20
        assert setup["state_note_vi"] == (
            "Ước tính lượng thiếu theo dự báo/nhịp bán — cần cấu hình điều khoản NCC để chốt quy cách đặt hàng"
        )
        assert setup["setup_href"].startswith("/purchasing?tab=suppliers")

        # A shortage and an ageing lot at once is a conflict the approver has to see
        expiring = _card(client, manager, "SKU-EXP")
        assert set(expiring["groups"]) == {"STOCKOUT", "OVERSTOCK_EXPIRY"}
        assert [c["code"] for c in expiring["conflicts"]] == ["NEAR_EXPIRY"]

        surge = _card(client, manager, "SKU-SURGE")
        assert surge["kind"] == "RAISE_MIN_STOCK" and surge["badge_vi"] == "Sức mua tăng cao"
        assert surge["surge"]["current_units"] == 28 and surge["surge"]["previous_units"] == 7
        assert surge["surge"]["growth_pct"] == 300.0
        assert surge["actions"][0]["action"] == "RAISE_MIN_STOCK" and surge["actions"][0]["base_qty"] > 28

        old = _card(client, manager, "SKU-OLD")
        assert old["badge_vi"] == "Tồn cao" and "30 ngày qua chưa bán được" in old["headline_vi"]

        # Search, grouping and paging
        found = client.get(BOARD, params={"q": "gạo st25"}, headers=manager).json()
        assert [c["product_id"] for c in found["cards"]] == ["SKU-SURGE"]
        page = client.get(BOARD, params={"group": "STOCKOUT", "page_size": 2, "page": 3}, headers=manager).json()
        assert page["total"] == 5 and len(page["cards"]) == 1

        # Evidence: history, forecast against stock, lots, arithmetic
        evidence = client.get(
            f"{BOARD}/evidence",
            params={"kind": "RESTOCK", "product_id": "SKU-EXP", "location_id": Q1},
            headers=manager,
        ).json()
        assert sum(d["sold_units"] or 0 for d in evidence["days"]) == 28 * 6
        future = [d for d in evidence["days"] if d["forecast_units"] is not None]
        assert len(future) == 7 and future[-1]["projected_stock_units"] == 0
        assert evidence["lots"][0]["lot_code"] == "LO-CAN-HAN" and evidence["lots"][0]["days_left"] == 5
        assert {"Ước đủ bán", "Mức tồn cần có", "Lượng thiếu"} <= {f["label_vi"] for f in evidence["formulas"]}

        # Without the cost permission no amount, margin or price group reaches the browser
        viewer = _login_headers(client, "pb_viewer", PASSWORD)
        raw = client.get(BOARD, params={"location_id": Q1}, headers=viewer)
        assert raw.status_code == 200
        hidden = raw.json()
        assert hidden["cost_visible"] is False and hidden["can_approve"] is False
        assert "THIN_MARGIN" not in hidden["group_counts"]
        assert "vốn" not in raw.text and "400000" not in raw.text
        assert all(c["gross_margin_pct"] is None for c in hidden["cards"])
        assert all(a["estimated_cost_vnd"] is None for c in hidden["cards"] for a in c["actions"])
        assert client.post(f"{BOARD}/approve", json=_body("SKU-ZERO"), headers=viewer).status_code == 403
        assert client.post(f"{BOARD}/submit", json=_body("SKU-ZERO"), headers=viewer).status_code == 403

        # A branch account sees and decides only for its own branch
        branch = _login_headers(client, "pb_q7", PASSWORD)
        mine = client.get(BOARD, headers=branch).json()
        assert {c["location_id"] for c in mine["cards"]} == {Q7}
        assert [loc["location_id"] for loc in mine["locations"]] == [Q7]
        assert client.get(BOARD, params={"location_id": Q1}, headers=branch).status_code == 403
        assert client.post(f"{BOARD}/approve", json=_body("SKU-ZERO"), headers=branch).status_code == 403
        assert client.get(BOARD).status_code == 401


def test_approval_creates_one_set_of_drafts_and_never_moves_stock(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    settings = _seed(tmp_path, sales_pg_env)
    with _override_settings(settings), TestClient(app) as client:
        manager = _login_headers(client, "pb_manager", PASSWORD)
        analyst = _login_headers(client, "pb_analyst", PASSWORD)

        # Transfer: the draft carries exactly the quantity on the card
        shown = _card(client, manager, "SKU-ZERO")["actions"][0]["base_qty"]
        body = _body("SKU-ZERO", transfer_base_qty=shown, buy_purchase_qty=0, note="Bù hàng cuối tuần")
        first = client.post(f"{BOARD}/approve", json=body, headers=manager)
        assert first.status_code == 200, first.text
        transfer = first.json()["documents"][0]
        assert transfer["kind"] == "TRANSFER" and transfer["code"].startswith("CK-") and transfer["status"] == "DRAFT"
        assert transfer["href"] == f"/inventory?tab=transfers&transfer={transfer['document_id']}"
        with session_scope(settings) as session:
            line = session.scalar(select(StockTransferLine))
            assert line is not None and line.requested_qty == shown
            on_hand = dict(session.execute(select(StockBalance.id, StockBalance.on_hand_quantity)).all())
            assert sum(on_hand.values()) == sum(v[2] + v[3] for v in ITEMS.values())
            audit = session.scalar(
                select(CentralAuditEvent).where(CentralAuditEvent.event_action == "REPLENISHMENT_POLICY_APPROVED")
            )
            assert audit is not None and audit.outcome == "SUCCEEDED"

        # Pressing again: the same request is answered with the same document, a new one finds nothing left to do
        again = client.post(f"{BOARD}/approve", json=body, headers=manager)
        assert again.status_code == 200 and again.json()["replayed"] is True
        assert again.json()["documents"] == first.json()["documents"]
        changed = client.post(f"{BOARD}/approve", json={**body, "transfer_base_qty": shown + 1}, headers=manager)
        assert changed.status_code == 409 and changed.json()["error_code"] == "IDEMPOTENCY_KEY_CONFLICT"
        assert client.post(f"{BOARD}/approve", json=_body("SKU-ZERO"), headers=manager).status_code == 409
        assert _count(settings, StockTransfer) == 1
        covered = _card(client, manager, "SKU-ZERO")
        assert covered["state"] == "DOCUMENT_OPEN" and covered["documents"][0]["code"] == transfer["code"]

        # Two people approve the same purchase at the same moment: one order, one polite refusal
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(
                pool.map(
                    lambda _: client.post(
                        f"{BOARD}/approve", json=_body("SKU-BUY", buy_purchase_qty=7), headers=manager
                    ),
                    range(2),
                )
            )
        assert sorted(r.status_code for r in results) == [200, 409], [r.text for r in results]
        with session_scope(settings) as session:
            order = session.scalars(select(PurchaseOrder)).one()
            assert order.status == "DRAFT" and order.po_code.startswith("DMH-")
            assert session.scalars(select(PurchaseOrderLine)).one().ordered_base_qty == 70

        # Ageing stock has to be acknowledged first
        refused = client.post(f"{BOARD}/approve", json=_body("SKU-EXP"), headers=manager)
        assert refused.status_code == 409 and refused.json()["error_code"] == "POLICY_CONFLICT_NOT_ACKNOWLEDGED"
        zero = client.post(
            f"{BOARD}/approve",
            json=_body("SKU-EXP", transfer_base_qty=0, buy_purchase_qty=0, acknowledge_conflicts=True),
            headers=manager,
        )
        assert zero.status_code == 409 or zero.status_code == 422
        assert _count(settings, ReplenishmentPlan) == 2, "a refused request must leave no plan behind"

        # Missing terms: nothing to approve, so no empty document either
        assert client.post(f"{BOARD}/approve", json=_body("SKU-NOTERM"), headers=manager).status_code == 409

        # An analyst may only ask; the request then waits for approval and blocks a second one
        assert client.post(f"{BOARD}/approve", json=_body("SKU-EXP"), headers=analyst).status_code == 403
        asked = client.post(f"{BOARD}/submit", json=_body("SKU-EXP", acknowledge_conflicts=True), headers=analyst)
        assert asked.status_code == 200 and asked.json()["outcome"] == "SUBMITTED"
        assert [d["kind"] for d in asked.json()["documents"]] == ["PLAN"]
        assert _count(settings, StockTransfer) == 1, "a request must not create drafts"
        twice = client.post(f"{BOARD}/submit", json=_body("SKU-EXP", acknowledge_conflicts=True), headers=analyst)
        assert twice.status_code == 409 and twice.json()["error_code"] == "POLICY_ALREADY_SUBMITTED"
        assert _card(client, manager, "SKU-EXP")["state"] == "DOCUMENT_OPEN"

        # A demand surge becomes a decision with a task, not a purchase
        surge = _body("SKU-SURGE", "RAISE_MIN_STOCK")
        applied = client.post(f"{BOARD}/approve", json=surge, headers=manager)
        assert applied.status_code == 200, applied.text
        assert applied.json()["documents"][0]["kind"] == "PROPOSAL"
        assert client.post(f"{BOARD}/approve", json=surge, headers=manager).json()["replayed"] is True
        assert client.post(f"{BOARD}/approve", json=_body("SKU-SURGE", "RAISE_MIN_STOCK"), headers=manager).status_code == 409
        assert _count(settings, AlertOperationalTask) == 1
        assert _count(settings, PurchaseOrder) == 1

        pipeline = client.get(f"{BOARD}/pipeline", headers=manager).json()
        assert pipeline["pending_count"] == 1 and pipeline["in_progress_count"] == 3
        assert [i["stage"] for i in pipeline["items"]] == ["PENDING"] + ["IN_PROGRESS"] * 3
        assert any(d["code"] == transfer["code"] for i in pipeline["items"] for d in i["documents"])
        board = client.get(BOARD, params={"page_size": 50}, headers=manager).json()
        states = [card["state"] == "DOCUMENT_OPEN" for card in board["cards"]]
        assert True in states and False in states and states == sorted(states), "undecided items come first"
        kpis = board["kpis"]
        assert (kpis["pending_approval_count"], kpis["in_progress_count"]) == (1, 3)
        branch = _login_headers(client, "pb_q7", PASSWORD)
        assert client.get(f"{BOARD}/pipeline", headers=branch).json()["items"] == []
        with session_scope(settings) as session:
            assert session.scalar(select(func.count()).select_from(DecisionProposal)) == 3


def test_alerts_lead_to_the_policy_and_calm_down_after_approval(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    settings = _seed(tmp_path, sales_pg_env)
    with session_scope(settings) as session:
        run_alert_evaluation_scan(session, settings=settings)
        repeat = run_alert_evaluation_scan(session, settings=settings)
        assert repeat.created_events_count == 0
        events = session.scalars(select(AlertEvent)).all()
        stockouts = {e.product_public_id: e for e in events if e.rule_code == "STOCKOUT_IMMINENT" and e.location_public_id == Q1}
        surges = [e for e in events if e.rule_code == "HIGH_DEMAND_SURGE"]
        assert set(stockouts) == {"SKU-ZERO", "SKU-BUY", "SKU-NOTERM", "SKU-EXP"}
        assert stockouts["SKU-BUY"].headline_vi == (
            "[Sắp hết hàng] Nước suối La Vie 500ml tại Cơ sở Cầu Giấy chỉ đủ bán ~0,4 ngày"
        )
        assert stockouts["SKU-BUY"].source_link_path == (
            f"/decisions?location_id={Q1}&product_id=SKU-BUY&policy=RESTOCK"
        )
        assert [e.headline_vi for e in surges] == [
            "[Nhu cầu mua tăng cao +300%] Gạo ST25 túi 5kg tại Cơ sở Cầu Giấy — Cần điều chỉnh chính sách nhập xuất"
        ]
        # The chain-wide low stock line would only repeat the branch alert
        low = {e.product_public_id for e in events if e.rule_code == "LOW_STOCK_PRIORITY"}
        assert not low & set(stockouts)
        assert not any("vốn" in e.summary_vi or "biên" in e.summary_vi.lower() for e in events)

    with _override_settings(settings), TestClient(app) as client:
        manager = _login_headers(client, "pb_manager", PASSWORD)
        nav = client.get("/api/v1/alerts/navigation-summary", headers=manager)
        assert nav.status_code == 200, nav.text
        assert nav.json()["alerts"]["stockout_open_count"] == 5 and nav.json()["alerts"]["surge_open_count"] == 1
        branch = _login_headers(client, "pb_q7", PASSWORD)
        inbox = client.get("/api/v1/alerts/inbox/summary", headers=branch)
        assert inbox.status_code == 200, inbox.text
        assert "Cầu Giấy" not in inbox.text and "Phố Xốm" in inbox.text

        assert client.post(f"{BOARD}/approve", json=_body("SKU-BUY"), headers=manager).status_code == 200
    with session_scope(settings) as session:
        handled = session.scalar(select(AlertEvent).where(AlertEvent.dedupe_key == f"stockout:{Q1}:SKU-BUY"))
        assert handled is not None and handled.lifecycle_status == "ACKNOWLEDGED"
        run_alert_evaluation_scan(session, settings=settings)
        session.refresh(handled)
        assert handled.signal_active is False

        # A higher threshold set by the admin applies to both the alert and the board
        rule = session.scalar(select(AlertRuleConfig).where(AlertRuleConfig.rule_code == "HIGH_DEMAND_SURGE"))
        assert rule is not None
        rule.threshold_value = Decimal("400")
        session.commit()
    with _override_settings(settings), TestClient(app) as client:
        manager = _login_headers(client, "pb_manager", PASSWORD)
        assert client.get(BOARD, headers=manager).json()["kpis"]["surge_count"] == 0

    # The worker queues one scan per three-hour slot, however often it wakes up
    morning = datetime(2026, 5, 1, 2, 30, tzinfo=timezone.utc)
    worker = PlatformJobWorker(lambda: settings)
    assert worker.enqueue_alert_scan(settings, now=morning) is True
    assert worker.enqueue_alert_scan(settings, now=morning + timedelta(minutes=5)) is False
    assert PlatformJobWorker(lambda: settings).enqueue_alert_scan(settings, now=morning) is False
    assert worker.enqueue_alert_scan(settings, now=morning + timedelta(hours=3)) is True
    with session_scope(settings) as session:
        assert session.scalar(
            select(func.count()).select_from(PlatformJob).where(PlatformJob.job_type == "ALERT_EVALUATION")
        ) == 2

    # The automatic scan refreshes shortages and surges, and leaves the other alerts to a full scan
    with session_scope(settings) as session:
        other = session.scalar(select(AlertEvent).where(AlertEvent.rule_code == "STOCKOUT_IMMINENT").limit(1))
        assert other is not None
        copy = {c.key: getattr(other, c.key) for c in AlertEvent.__table__.columns if c.key != "id"}
        session.add(
            AlertEvent(**{**copy, "public_id": "alrt_other", "dedupe_key": "anom:x", "rule_code": "ANOMALY_HIGH_IMPACT",
                          "lifecycle_status": "OPEN", "signal_active": True})
        )
        session.execute(delete(AlertEvent).where(AlertEvent.rule_code == "STOCKOUT_IMMINENT"))
        # Background jobs run in the name of an active admin
        boss = session.scalar(select(AuthUser).where(AuthUser.username == "pb_manager"))
        assert boss is not None
        boss.role, boss.is_admin = "admin", True
        session.commit()
    assert worker.run_once(settings) is True
    with session_scope(settings) as session:
        done = session.scalars(select(PlatformJob).where(PlatformJob.status == "SUCCEEDED")).all()
        assert [json.loads(j.params_json)["only_rules"] for j in done] == [["STOCKOUT_IMMINENT", "HIGH_DEMAND_SURGE"]]
        left = session.scalar(select(AlertEvent).where(AlertEvent.dedupe_key == "anom:x"))
        assert left is not None and left.signal_active is True
        assert session.scalar(select(AlertEvent.id).where(AlertEvent.rule_code == "STOCKOUT_IMMINENT").limit(1))
        run_alert_evaluation_scan(session, settings=settings)
        session.refresh(left)
        assert left.signal_active is False


def test_board_without_sales_history_says_so(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    settings = replace(
        _seed(tmp_path, sales_pg_env), lakehouse_dir=tmp_path / "empty_lake", metadata_dir=tmp_path / "empty_meta"
    )
    with _override_settings(settings), TestClient(app) as client:
        manager = _login_headers(client, "pb_manager", PASSWORD)
        res = client.get(BOARD, headers=manager)
        assert res.status_code == 200, res.text
        assert res.json()["as_of_sales_date"] is None
        assert "Chưa đọc được lịch sử bán" in res.json()["notice_vi"]
        # Stock thresholds still work without any sales
        assert res.json()["kpis"]["stockout_count"] > 0


def test_selling_at_a_loss_is_flagged_and_numbers_read_like_vietnamese() -> None:
    row = PolicyRow(
        kind="RESTOCK",
        groups=["STOCKOUT"],
        severity="CRITICAL",
        product_id="A",
        product_public_id="prod_a",
        product_code=None,
        product_name="Bia lon",
        category="Đồ uống",
        unit="lon",
        location_id=Q1,
        location_name="Cơ sở Cầu Giấy",
        margin_pct=-4.25,
    )
    assert [c.code for c in conflicts_of(row)] == ["SELLING_AT_LOSS"]
    assert conflicts_of(replace(row, margin_pct=3.0)) == []
    assert conflicts_of(replace(row, margin_pct=None)) == []
    assert [num(v) for v in (1234.5, 15.04, 0.44, 12000)] == ["1.234,5", "15", "0,4", "12.000"]


def test_suggested_prices_and_discounts_never_sell_below_cost() -> None:
    assert suggested_price(8_500) == 10_000 and suggested_price(8_600) == 10_500
    assert clearance_discount(list_price=100, unit_cost=78, near_expiry=True) == 20
    assert clearance_discount(list_price=100, unit_cost=78, near_expiry=False) == 10
    assert clearance_discount(list_price=100, unit_cost=97, near_expiry=True) is None
    assert clearance_discount(list_price=None, unit_cost=78, near_expiry=True) is None


def test_lanes_counts_prices_and_central_stock_belong_to_one_store(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    settings = _seed(tmp_path, sales_pg_env)
    with session_scope(settings) as session:
        places = {loc.public_id: loc.id for loc in session.scalars(select(OrgLocation))}
        # Sold at 50.000 on average with a cost of 47.000: a 6% margin at Cầu Giấy, where it is sold
        session.query(Product).filter_by(external_product_id="SKU-SURGE").update({"cost_price": Decimal("47000")})
        category_id = session.scalar(select(ProductCategory.id))
        for n in range(OVERSTOCK_DECISIONS_PER_STORE + 3):
            slow = Product(
                public_id=f"prod_pb_slow{n}", source_namespace=NS, external_product_id=f"SKU-SLOW-{n}",
                product_name=f"Hàng bán chậm {n}", category_id=category_id, unit="gói", status="ACTIVE",
                selling_price=Decimal(10_000 * (n + 1)), cost_price=Decimal(7_000 * (n + 1)), reorder_point=5,
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            session.add(slow)
            session.flush()
            session.add(InventoryItem(product_id=slow.id, source_namespace=NS, on_hand_quantity=40))
            session.add(
                StockBalance(
                    source_namespace=NS, location_id=places[Q7], product_id=slow.id, opening_quantity=40,
                    on_hand_quantity=40, reorder_level=5,
                )
            )
        session.commit()
    with _override_settings(settings), TestClient(app) as client:
        manager = _login_headers(client, "pb_manager", PASSWORD)
        q7 = _login_headers(client, "pb_q7", PASSWORD)
        chain = client.get(BOARD, params={"page_size": 50}, headers=manager).json()

        # Every undecided card is in exactly one lane, and the stores add up to the chain
        assert sum(chain["lane_counts"].values()) == chain["undecided_count"] == chain["chain_undecided_count"]
        assert sum(place["undecided_count"] for place in chain["locations"]) == chain["undecided_count"]
        assert chain["undecided_count"] == chain["total"]
        for lane, count in chain["lane_counts"].items():
            shown = client.get(BOARD, params={"lane": lane, "page_size": 50}, headers=manager).json()
            assert shown["total"] == count and {c["lane"] for c in shown["cards"]} <= {lane}

        # Moving stock and buying are different lanes; the card says how much the warehouse still has
        moved = _card(client, manager, "SKU-ZERO")
        assert moved["lane"] == "TRANSFER" and moved["central_units"] == ITEMS["SKU-ZERO"][3]
        assert moved["central_name"] == "Kho Trung Tâm"
        assert moved["proposal_vi"].startswith("Điều chuyển ngay") and "về Cơ sở Cầu Giấy" in moved["proposal_vi"]
        assert len(moved["recent_daily_units"]) == 14 and sum(moved["recent_daily_units"]) > 0
        bought = _card(client, manager, "SKU-BUY")
        assert bought["lane"] == "RESTOCK" and bought["proposal_vi"].startswith("Đặt nhập")

        # The thin margin is a decision for the store that sold it, with a price that restores the margin
        thin = client.get(BOARD, params={"lane": "REVIEW_PRICE"}, headers=manager).json()["cards"]
        assert [(c["location_id"], c["product_id"]) for c in thin] == [(Q1, "SKU-SURGE")]
        assert thin[0]["gross_margin_pct"] == 6.0 and thin[0]["suggested_price_vnd"] == 55_500
        assert thin[0]["proposal_vi"].startswith("Nâng giá bán lên 55.500 ₫ tại Cơ sở Cầu Giấy")
        priced = client.post(f"{BOARD}/approve", json=_body("SKU-SURGE", "REVIEW_PRICE"), headers=manager)
        assert priced.status_code == 200, priced.text
        after = client.get(BOARD, headers=manager).json()
        assert after["lane_counts"]["REVIEW_PRICE"] == 0
        assert after["undecided_count"] == chain["undecided_count"] - 1
        nowhere = _body("SKU-SURGE", "REVIEW_PRICE")
        assert client.post(f"{BOARD}/approve", json={**nowhere, "location_id": None}, headers=manager).status_code == 422

        # Only the costliest slow items ask for a decision; the rest stay one click away
        slow = client.get(BOARD, params={"lane": "CLEAR_STOCK", "location_id": Q7}, headers=q7).json()
        assert slow["total"] == OVERSTOCK_DECISIONS_PER_STORE and slow["hidden_overstock_count"] == 3
        assert slow["cards"][0]["product_id"] == f"SKU-SLOW-{OVERSTOCK_DECISIONS_PER_STORE + 2}"
        assert slow["cards"][0]["suggested_discount_pct"] == 15
        everything = client.get(
            BOARD, params={"lane": "CLEAR_STOCK", "location_id": Q7, "show_minor": True}, headers=q7
        ).json()
        assert everything["total"] == OVERSTOCK_DECISIONS_PER_STORE + 3

        # A branch manager sees one store, and the warehouse only as a source of goods
        mine = client.get(BOARD, params={"page_size": 50}, headers=q7).json()
        assert [place["location_id"] for place in mine["locations"]] == [Q7]
        assert {c["location_id"] for c in mine["cards"]} == {Q7}
        asked = next(c for c in mine["cards"] if c["product_id"] == "SKU-ZERO")
        assert asked["central_units"] == ITEMS["SKU-ZERO"][3]


def test_a_burst_of_other_alerts_does_not_hide_stockouts_in_the_bell() -> None:
    feed = [SimpleNamespace(rule_code="ANOMALY_HIGH_IMPACT", n=n) for n in range(30)]
    feed += [SimpleNamespace(rule_code="STOCKOUT_IMMINENT", n=n) for n in range(8)]
    feed += [SimpleNamespace(rule_code="HIGH_DEMAND_SURGE", n=0)]
    shown = _best_of_each_kind_first(feed)
    assert len(shown) == len(feed)
    top = [(item.rule_code, item.n) for item in shown[:11]]
    assert top == (
        [("ANOMALY_HIGH_IMPACT", n) for n in range(5)]
        + [("STOCKOUT_IMMINENT", n) for n in range(5)]
        + [("HIGH_DEMAND_SURGE", 0)]
    )


def test_product_list_shows_stock_per_store_and_the_warehouse_but_never_another_store(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    settings = _seed(tmp_path, sales_pg_env)

    def listed(client: TestClient, headers: dict[str, str], **params: object) -> tuple[dict, dict[str, dict]]:
        res = client.get("/api/v1/products", params={"page_size": 50, **params}, headers=headers)
        assert res.status_code == 200, res.text
        body = res.json()
        return body["summary"], {item["external_product_id"]: item for item in body["items"]}

    with _override_settings(settings), TestClient(app) as client:
        manager = _login_headers(client, "pb_manager", PASSWORD)
        totals, items = listed(client, manager)
        assert totals["store_sellable_units"] == sum(at_q1 for _, _, at_q1, _, _ in ITEMS.values())
        assert totals["central_sellable_units"] == sum(at_wh for _, _, _, at_wh, _ in ITEMS.values())
        for sku, (_, _, at_q1, at_wh, _) in ITEMS.items():
            by_store = {row["location_id"]: row["units"] for row in items[sku]["store_stock"]}
            assert by_store == {Q1: at_q1, Q7: 0}, sku
            assert items[sku]["central_stock_units"] == at_wh and items[sku]["central_stock_name"] == "Kho Trung Tâm"
        # Each store's own totals add up to the headline, and its short list is the one marked on the rows
        stores = {row["location_id"]: row for row in client.get("/api/v1/products", headers=manager).json()["stores"]}
        assert sum(row["units"] for row in stores.values()) == totals["store_sellable_units"]
        marked = [s["location_id"] for item in items.values() for s in item["store_stock"] if s["is_short"]]
        assert {place: row["short_count"] for place, row in stores.items()} == {p: marked.count(p) for p in stores}

        # The filter and the headline count the same products: those short at a store that carries them
        _, short = listed(client, manager, stock_level="NEEDS_STOCK")
        assert len(short) == totals["short_at_stores_count"] and {"SKU-ZERO", "SKU-BUY", "SKU-NOTERM"} <= set(short)
        _, high = listed(client, manager, stock_level="HIGH_STOCK")
        assert "SKU-OLD" in high and not set(high) & set(short)

        # A store manager sees their own store and the warehouse
        q7 = _login_headers(client, "pb_q7", PASSWORD)
        own, mine = listed(client, q7)
        assert own["store_sellable_units"] == 0 and own["central_sellable_units"] == totals["central_sellable_units"]
        assert {row["location_id"] for item in mine.values() for row in item["store_stock"]} == {Q7}
        assert mine["SKU-ZERO"]["central_stock_units"] == ITEMS["SKU-ZERO"][3]
        assert "Cầu Giấy" not in client.get("/api/v1/products", params={"page_size": 50}, headers=q7).text
        assert client.get("/api/v1/products", params={"location_id": Q1}, headers=q7).status_code == 403


def test_preparing_figures_waits_until_nobody_is_loading_a_page(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(policy_warmer, "QUIET_SEC", 0.3)
    monkeypatch.setattr(policy_warmer, "MAX_WAIT_SEC", 0.6)
    warmer = PolicyBoardWarmer(lambda: Settings())

    def waited() -> float:
        began = time.monotonic()
        warmer._let_people_go_first()
        return time.monotonic() - began

    monkeypatch.setattr(policy_warmer, "_last_visit", time.monotonic() - 10)
    assert waited() < 0.1
    note_visit()
    assert 0.25 < waited() < 0.55

    # People who never stop loading pages do not keep the figures from being prepared
    done = threading.Event()

    def keep_visiting() -> None:
        while not done.wait(0.02):
            note_visit()

    visitor = threading.Thread(target=keep_visiting)
    note_visit()
    visitor.start()
    try:
        assert 0.5 < waited() < 1.2
        warmer._stop.set()
        assert waited() < 0.1
    finally:
        done.set()
        visitor.join()


def test_the_board_is_worked_out_ahead_and_again_only_after_a_change(
    sales_pg_env: SalesPgTestContext,  # noqa: F811
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _seed(tmp_path, sales_pg_env)
    built: list[tuple[str, bool]] = []
    real_build = policy_rows._build

    def counted(*args: object, **kwargs: object) -> object:
        built.append((kwargs["current_user"].username, kwargs["cost_visible"]))  # type: ignore[union-attr]
        return real_build(*args, **kwargs)

    advised: list[str] = []
    real_advice = advisor_service._build_advisor_context

    def counted_advice(*args: object, **kwargs: object) -> object:
        advised.append(kwargs["current_user"].username)  # type: ignore[union-attr]
        return real_advice(*args, **kwargs)

    previewed: list[str] = []
    real_preview = replenishment_ready.compute_replenishment_evaluation

    def counted_preview(*args: object, **kwargs: object) -> object:
        previewed.append(kwargs["current_user"].username)  # type: ignore[union-attr]
        return real_preview(*args, **kwargs)

    monkeypatch.setattr(policy_rows, "_build", counted)
    monkeypatch.setattr(advisor_service, "_build_advisor_context", counted_advice)
    monkeypatch.setattr(replenishment_ready, "compute_replenishment_evaluation", counted_preview)
    with _override_settings(settings), TestClient(app) as client:
        assert warm_once(settings) == 0 and built == [] and advised == []  # nobody is signed in

        chain = _login_headers(client, "pb_manager", PASSWORD)
        store = _login_headers(client, "pb_q7", PASSWORD)
        # The first visit to an empty database writes its standard places, which is a change of its own
        assert client.get("/api/v1/health-analytics/overview", headers=chain).status_code == 200
        assert built == [] and advised == []
        assert warm_once(settings) == 2
        assert sorted(built) == [("pb_manager", True), ("pb_q7", True)]
        assert sorted(advised) == sorted(previewed) == ["pb_manager", "pb_q7"]

        # Neither the people nor the next look has to work it out again
        whole = client.get(BOARD, headers=chain, params={"page_size": 50}).json()
        own = client.get(BOARD, headers=store, params={"page_size": 50}).json()
        for headers in (chain, store):
            assert client.get("/api/v1/advisor/overview?period_days=30", headers=headers).status_code == 200
        opening = "/api/v1/replenishment/preview?lines_per_group=100"
        previews = {
            name: client.post(opening, headers=headers, json={"target_location_id": None, "review_horizon_days": 7})
            for name, headers in (("chain", chain), ("store", store))
        }
        assert previews["chain"].status_code == previews["store"].status_code == 200
        assert sorted(previewed) == ["pb_manager", "pb_q7"]
        places = {name: {line["destination_location_id"] for line in r.json()["lines"]} for name, r in previews.items()}
        assert Q1 in places["chain"] and places["store"] <= {Q7}
        # Another question is another answer
        shorter = client.post(opening, headers=chain, json={"review_horizon_days": 14})
        assert shorter.json()["assumptions"]["review_horizon_days"] == 14 and len(previewed) == 3
        previewed.pop()
        assert warm_once(settings) == 2 and len(built) == 2 and len(advised) == 2 and len(previewed) == 2
        assert {card["location_id"] for card in own["cards"]} <= {Q7}
        assert any(card["location_id"] == Q1 for card in whole["cards"])

        # A write to the stock or to a place shows at once
        with session_scope(settings) as session:
            place = session.scalar(select(OrgLocation).where(OrgLocation.public_id == Q1))
            place.location_name = "Cơ sở Cầu Giấy mới"
            place.updated_at = datetime.now(timezone.utc)
            session.commit()
        assert warm_once(settings) == 2 and len(built) == 4 and len(advised) == 4 and len(previewed) == 4
        renamed = client.get(BOARD, headers=chain, params={"page_size": 50}).json()
        assert len(built) == 4
        assert "Cơ sở Cầu Giấy mới" in {card["location_name"] for card in renamed["cards"]}
