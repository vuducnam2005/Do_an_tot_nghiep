"""Comprehensive PostgreSQL integration tests for Store Manager Workspace, Branch Ops Hardening & Internal Messaging."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from alembic import command
from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockBalance
from app.modules.messaging.attachments import cleanup_orphaned_attachments
from app.modules.messaging.models import MsgAttachment, MsgRealtimeEvent
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from app.modules.sales.profiles import resolve_sales_source_profile
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration


def _login_token(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    return str(resp.json()["access_token"])


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _make_png_with_exif() -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", (64, 48), color=(36, 87, 214))
    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMake"
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_with_exif() -> bytes:
    buf = BytesIO()
    img = Image.new("RGB", (80, 60), color=(15, 118, 110))
    exif = Image.Exif()
    exif[0x010F] = "GPSCameraMaker"
    img.save(buf, format="JPEG", exif=exif.tobytes())
    return buf.getvalue()


def test_migration_0049_downgrade_upgrade_roundtrip(sales_pg_env: SalesPgTestContext) -> None:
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
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            expected = {
                "branch_daily_closing_events",
                "msg_conversations",
                "msg_participants",
                "msg_messages",
                "msg_message_hidden_users",
                "msg_attachments",
                "msg_reactions",
                "msg_pins",
                "msg_realtime_events",
                "msg_user_presence",
            }
            assert expected.issubset(tables_up)

            command.downgrade(cfg, "20261216_0048")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected.isdisjoint(tables_down)

            command.upgrade(cfg, "head")
            conn.commit()
            tables_reup = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected.issubset(tables_reup)
    finally:
        engine.dispose()


def test_branch_workspace_ops_hardening_and_internal_messaging_e2e(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    """Full end-to-end verification across Owner, Branch A Manager, Branch B Manager, and Branch A Staff."""
    base_settings = get_settings()
    msg_dir = tmp_path / "messaging_store"
    test_settings = replace(
        base_settings,
        database_url=sales_pg_env.scoped_dsn,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        messaging_storage_dir=msg_dir,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )
    ns = resolve_sales_source_profile(test_settings, None).source_namespace
    today = date.today()
    order_day = today - timedelta(days=1)

    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            admin_user = s.scalar(select(AuthUser).where(AuthUser.username == "admin"))
            if admin_user is None:
                admin_user = AuthUser(
                    username="admin",
                    display_name="Chủ doanh nghiệp QA",
                    role="admin",
                    is_admin=True,
                    password_hash=hash_password("Admin123456!"),
                    is_active=True,
                    must_change_password=False,
                    location_access_mode="ALL_LOCATIONS",
                )
                s.add(admin_user)
                s.flush()

            loc_a = OrgLocation(
                public_id="loc_aaaaaaaaaaaaaaaa",
                source_namespace=ns,
                location_code="CN-A",
                location_name="Cửa hàng An Bình",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            loc_b = OrgLocation(
                public_id="loc_bbbbbbbbbbbbbbbb",
                source_namespace=ns,
                location_code="CN-B",
                location_name="Cửa hàng Bình Minh",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            s.add_all([loc_a, loc_b])
            s.flush()

            cat = ProductCategory(
                public_id="cat_1111111111111111",
                source_namespace=ns,
                name="Đồ uống",
                normalized_name="do uong",
            )
            s.add(cat)
            s.flush()

            prod = Product(
                public_id="prd_1111111111111111",
                source_namespace=ns,
                external_product_id="SKU-A01",
                product_name="Sữa tươi 1L",
                category_id=cat.id,
                unit="Hộp",
                selling_price=Decimal("35000.00"),
                cost_price=Decimal("24000.00"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            s.add(prod)
            s.flush()

            bal_a = StockBalance(
                source_namespace=ns,
                location_id=loc_a.id,
                product_id=prod.id,
                opening_quantity=10,
                posted_movements_net=0,
                on_hand_quantity=10,
                reserved_quantity=0,
                reorder_level=15,
            )
            s.add(bal_a)
            s.flush()

            lot_a = InventoryLot(
                public_id="lot_aaaaaaaaaaaaaaaa",
                source_namespace=ns,
                location_id=loc_a.id,
                product_id=prod.id,
                lot_code="LOT-001",
                received_date=today - timedelta(days=20),
                expiry_date=today + timedelta(days=5),
                initial_quantity=10,
                remaining_quantity=10,
                status="ACTIVE",
            )
            s.add(lot_a)

            batch = SalesImportBatch(
                public_id="imp_1111111111111111",
                source_namespace=ns,
                source_profile=ns,
                data_classification="DEMO_SYNTHETIC_DATA",
                currency="VND",
                original_filename="seed.csv",
                file_checksum_sha256="a" * 64,
                file_size_bytes=100,
                raw_artifact_relpath="seed.csv",
                import_status="COMMITTED",
                publish_status="PUBLISHED",
                created_by_user_id=admin_user.id,
            )
            s.add(batch)
            s.flush()

            ord_a = SalesOrder(
                public_id="ord_1111111111111111",
                source_namespace=ns,
                external_order_id="EXT-A-001",
                order_date=order_day,
                channel="Tại cửa hàng",
                location_id=loc_a.id,
                branch_attribution_basis="EXPLICIT_ORDER",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=1,
                total_quantity=2,
                total_revenue=Decimal("70000"),
                content_hash_sha256="b" * 64,
                import_batch_id=batch.id,
            )
            s.add(ord_a)
            s.flush()
            s.add(
                SalesOrderItem(
                    order_id=ord_a.id,
                    product_id=prod.external_product_id,
                    product_name=prod.product_name,
                    category="Đồ uống",
                    quantity=2,
                    unit_price=Decimal("35000"),
                    line_revenue=Decimal("70000"),
                    unit_cost_snapshot=Decimal("24000.00"),
                    line_cogs=Decimal("48000"),
                    line_gross_profit=Decimal("22000"),
                    cost_basis_source="CATALOG_REFERENCE_COST",
                    source_row_number=2,
                )
            )

            # Create isolated accounts: bm_a, bm_b, staff_a, and unassigned bm_empty
            def _mk_user(uname: str, dname: str, role: str, locs: list[OrgLocation]) -> AuthUser:
                u = AuthUser(
                    username=uname,
                    display_name=dname,
                    role=role,
                    is_admin=False,
                    password_hash=hash_password("TestPass#2026!"),
                    is_active=True,
                    must_change_password=False,
                    location_access_mode="SCOPED",
                )
                s.add(u)
                s.flush()
                for l in locs:
                    s.add(
                        UserLocationMembership(
                            user_id=u.id,
                            location_id=l.id,
                            source_namespace=ns,
                            is_active=True,
                            granted_by_user_id=admin_user.id,
                        )
                    )
                return u

            bm_a = _mk_user("qa_bm_a", "Quản lý Cửa hàng A", "branch_manager", [loc_a])
            bm_b = _mk_user("qa_bm_b", "Quản lý Cửa hàng B", "branch_manager", [loc_b])
            staff_a = _mk_user("qa_staff_a", "Nhân viên Cửa hàng A", "branch_staff", [loc_a])
            bm_empty = _mk_user("qa_bm_empty", "Quản lý chưa gán CH", "branch_manager", [])
            s.commit()

            admin_id = admin_user.id
            loc_a_id = loc_a.id
            bm_a_id = bm_a.id
            bm_b_id = bm_b.id
            staff_a_id = staff_a.id

        app.dependency_overrides[get_settings] = lambda: test_settings
        client = TestClient(app)
        admin_tok = _login_token(client, "admin", "Admin123456!")
        bm_a_tok = _login_token(client, "qa_bm_a", "TestPass#2026!")
        bm_b_tok = _login_token(client, "qa_bm_b", "TestPass#2026!")
        staff_a_tok = _login_token(client, "qa_staff_a", "TestPass#2026!")
        bm_empty_tok = _login_token(client, "qa_bm_empty", "TestPass#2026!")

        # ------------------------------------------------------------------
        # 1) Manager Workspace: unassigned fails safely; Branch A scoped; Owner sees board
        # ------------------------------------------------------------------
        r_empty = client.get("/api/v1/branch-ops/manager-workspace", headers=_hdr(bm_empty_tok))
        assert r_empty.status_code == 200, r_empty.text
        assert r_empty.json()["has_assigned_locations"] is False
        assert r_empty.json()["store_attention_board"] == []

        r_ws_a = client.get("/api/v1/branch-ops/manager-workspace", headers=_hdr(bm_a_tok))
        assert r_ws_a.status_code == 200, r_ws_a.text
        ws_a = r_ws_a.json()
        assert ws_a["has_assigned_locations"] is True
        assert ws_a["active_location"]["location_id"] == "loc_aaaaaaaaaaaaaaaa"
        assert ws_a["low_stock_count"] >= 1
        assert ws_a["near_expiry_14d_lots_count"] >= 1
        assert ws_a["coordinator_user_id"] == admin_id

        r_ws_a_forbidden = client.get(
            "/api/v1/branch-ops/manager-workspace",
            headers=_hdr(bm_a_tok),
            params={"location_id": "loc_bbbbbbbbbbbbbbbb"},
        )
        assert r_ws_a_forbidden.status_code == 403

        r_ws_owner = client.get("/api/v1/branch-ops/manager-workspace", headers=_hdr(admin_tok))
        assert r_ws_owner.status_code == 200
        assert len(r_ws_owner.json()["store_attention_board"]) >= 2

        # ------------------------------------------------------------------
        # 2) Daily Closing Hardening: honest scope + event history + immutable VERIFIED
        # ------------------------------------------------------------------
        r_prev = client.post(
            "/api/v1/branch-ops/closings/preview",
            headers=_hdr(bm_a_tok),
            json={"location_id": "loc_aaaaaaaaaaaaaaaa", "closing_date": order_day.isoformat()},
        )
        assert r_prev.status_code == 200, r_prev.text
        assert r_prev.json()["reconciliation_scope"] == "REVENUE_DECLARATION_ONLY"

        r_sub = client.post(
            "/api/v1/branch-ops/closings",
            headers=_hdr(bm_a_tok),
            json={
                "location_id": "loc_aaaaaaaaaaaaaaaa",
                "closing_date": order_day.isoformat(),
                "declared_cash_vnd": "50000",
                "declared_transfer_vnd": "15000",
                "variance_note": "Thiếu 5.000đ đang kiểm tra lại bill.",
                "submit_now": True,
            },
        )
        assert r_sub.status_code == 201, r_sub.text
        closing_id = r_sub.json()["closing_id"]
        assert r_sub.json()["revision_number"] == 1
        assert len(r_sub.json()["events"]) == 1

        # Open work thread for this closing so post-commit notification is tested
        r_cls_thread = client.post(
            "/api/v1/messages/conversations/work-thread",
            headers=_hdr(bm_a_tok),
            json={"work_entity_type": "DAILY_CLOSING", "work_entity_id": closing_id},
        )
        assert r_cls_thread.status_code == 201, r_cls_thread.text
        cls_thread_id = r_cls_thread.json()["conversation_id"]

        # Branch B manager CANNOT open Branch A's closing work thread
        r_b_cls_thread = client.post(
            "/api/v1/messages/conversations/work-thread",
            headers=_hdr(bm_b_tok),
            json={"work_entity_type": "DAILY_CLOSING", "work_entity_id": closing_id},
        )
        assert r_b_cls_thread.status_code == 403

        # Admin flags discrepancy -> triggers post-commit system message
        r_flag = client.post(
            f"/api/v1/branch-ops/closings/{closing_id}/review",
            headers=_hdr(admin_tok),
            json={"decision": "DISCREPANCY_FLAGGED", "review_note": "Vui lòng gửi biên lai chênh lệch."},
        )
        assert r_flag.status_code == 200, r_flag.text
        assert len(r_flag.json()["events"]) == 2

        # Manager resubmits explanation -> revision 2
        r_resub = client.post(
            "/api/v1/branch-ops/closings",
            headers=_hdr(bm_a_tok),
            json={
                "location_id": "loc_aaaaaaaaaaaaaaaa",
                "closing_date": order_day.isoformat(),
                "declared_cash_vnd": "55000",
                "declared_transfer_vnd": "15000",
                "variance_note": "Đã tìm thấy tờ 5.000đ khớp đủ 70.000đ.",
                "submit_now": True,
            },
        )
        assert r_resub.status_code == 201, r_resub.text
        assert r_resub.json()["revision_number"] == 2
        assert Decimal(r_resub.json()["variance_vnd"]) == Decimal("0")

        # Admin verifies closing -> locked forever
        r_ver = client.post(
            f"/api/v1/branch-ops/closings/{closing_id}/review",
            headers=_hdr(admin_tok),
            json={"decision": "VERIFIED", "review_note": "Đã đối chiếu khớp."},
        )
        assert r_ver.status_code == 200, r_ver.text
        assert r_ver.json()["status"] == "VERIFIED"

        # Editing or re-reviewing verified closing returns 409
        r_edit_ver = client.post(
            "/api/v1/branch-ops/closings",
            headers=_hdr(bm_a_tok),
            json={
                "location_id": "loc_aaaaaaaaaaaaaaaa",
                "closing_date": order_day.isoformat(),
                "declared_cash_vnd": "70000",
                "declared_transfer_vnd": "0",
                "submit_now": True,
            },
        )
        assert r_edit_ver.status_code == 409
        r_rev_again = client.post(
            f"/api/v1/branch-ops/closings/{closing_id}/review",
            headers=_hdr(admin_tok),
            json={"decision": "DISCREPANCY_FLAGGED", "review_note": "Thử sửa sau khi chốt"},
        )
        assert r_rev_again.status_code == 409

        # Verify work thread received exact post-commit system notifications
        r_cls_msgs = client.get(
            f"/api/v1/messages/conversations/{cls_thread_id}/messages",
            headers=_hdr(bm_a_tok),
        )
        assert r_cls_msgs.status_code == 200
        sys_msgs = [m for m in r_cls_msgs.json()["items"] if m["message_type"] == "SYSTEM_EVENT"]
        assert len(sys_msgs) == 3  # flagged, resubmitted, verified

        # ------------------------------------------------------------------
        # 3) Proposal Hardening: EXPIRY_DAMAGE_HANDLING, no stock mutation on approval, execution separation
        # ------------------------------------------------------------------
        r_req = client.post(
            "/api/v1/branch-ops/requests",
            headers=_hdr(bm_a_tok),
            json={
                "location_id": "loc_aaaaaaaaaaaaaaaa",
                "request_type": "EXPIRY_DAMAGE_HANDLING",
                "priority_level": "URGENT",
                "title": "Xử lý lô Sữa tươi 1L cận hạn 5 ngày",
                "reason_vi": "Lô LOT-001 còn 10 hộp hết hạn sau 5 ngày, đề xuất giảm giá xả nhanh.",
                "product_id": "SKU-A01",
                "lot_id": "lot_aaaaaaaaaaaaaaaa",
                "payload": {"requested_quantity": 10},
                "idempotency_key": "idem_exp_001",
            },
        )
        assert r_req.status_code == 201, r_req.text
        req_id = r_req.json()["request_id"]
        assert r_req.json()["priority_level"] == "URGENT"
        assert r_req.json()["execution_status"] == "NOT_APPLICABLE"

        # Approve -> status APPROVED, execution_status PENDING_EXECUTION, StockBalance unchanged (=10)
        r_app = client.post(
            f"/api/v1/branch-ops/requests/{req_id}/decide",
            headers=_hdr(admin_tok),
            json={"decision": "APPROVED", "decision_note": "Đồng ý xử lý nhanh tại quầy."},
        )
        assert r_app.status_code == 200, r_app.text
        assert r_app.json()["execution_status"] == "PENDING_EXECUTION"

        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            bal_now = s.scalar(
                select(StockBalance.on_hand_quantity).where(StockBalance.location_id == loc_a_id)
            )
            assert int(bal_now or 0) == 10  # Approval NEVER mutates stock!

        # Re-decide returns 409
        r_app_dup = client.post(
            f"/api/v1/branch-ops/requests/{req_id}/decide",
            headers=_hdr(admin_tok),
            json={"decision": "REJECTED", "decision_note": "Đổi ý"},
        )
        assert r_app_dup.status_code == 409

        # Transition execution separately: IN_PROGRESS -> COMPLETED -> VERIFIED_OUTCOME
        r_ex1 = client.post(
            f"/api/v1/branch-ops/requests/{req_id}/execution",
            headers=_hdr(bm_a_tok),
            json={"execution_status": "IN_PROGRESS", "execution_note": "Đang gắn nhãn xả hàng."},
        )
        assert r_ex1.status_code == 200, r_ex1.text
        assert r_ex1.json()["execution_status"] == "IN_PROGRESS"

        r_ex2 = client.post(
            f"/api/v1/branch-ops/requests/{req_id}/execution",
            headers=_hdr(bm_a_tok),
            json={
                "execution_status": "COMPLETED",
                "execution_doc_ref": "SDOC-2026-01",
                "execution_note": "Đã xuất xử lý hoàn tất theo phiếu kho.",
            },
        )
        assert r_ex2.status_code == 200, r_ex2.text
        assert r_ex2.json()["execution_doc_ref"] == "SDOC-2026-01"

        # ------------------------------------------------------------------
        # 4) Internal Messaging: 1:1, Group, Privacy Isolation, Attachments, Rich Actions, Cards & AI
        # ------------------------------------------------------------------
        # 4a. Direct 1:1 Owner <-> Branch A Manager + idempotent retry
        r_d1 = client.post(
            "/api/v1/messages/conversations/direct",
            headers=_hdr(admin_tok),
            json={"target_user_id": bm_a_id},
        )
        assert r_d1.status_code == 201, r_d1.text
        dm_owner_a = r_d1.json()["conversation_id"]

        r_send1 = client.post(
            f"/api/v1/messages/conversations/{dm_owner_a}/messages",
            headers=_hdr(admin_tok),
            json={"body_text": "Chào quản lý A, kiểm tra giúp lô sữa hôm nay nhé.", "client_message_id": "cid-001"},
        )
        assert r_send1.status_code == 201, r_send1.text
        msg1_id = r_send1.json()["message_id"]
        assert r_send1.json()["seq"] == 1

        # Retry with same client_message_id returns exact same message (no duplicate!)
        r_send1_retry = client.post(
            f"/api/v1/messages/conversations/{dm_owner_a}/messages",
            headers=_hdr(admin_tok),
            json={"body_text": "Chào quản lý A, kiểm tra giúp lô sữa hôm nay nhé.", "client_message_id": "cid-001"},
        )
        assert r_send1_retry.status_code == 201
        assert r_send1_retry.json()["message_id"] == msg1_id
        assert r_send1_retry.json()["seq"] == 1

        # Branch B Manager CANNOT access Owner <-> Branch A direct chat
        assert (
            client.get(
                f"/api/v1/messages/conversations/{dm_owner_a}/messages",
                headers=_hdr(bm_b_tok),
            ).status_code
            == 403
        )

        # Private 1:1 between bm_a and staff_a: even Admin gets 403!
        r_dm_as = client.post(
            "/api/v1/messages/conversations/direct",
            headers=_hdr(bm_a_tok),
            json={"target_user_id": staff_a_id},
        )
        assert r_dm_as.status_code == 201
        dm_a_staff = r_dm_as.json()["conversation_id"]
        assert (
            client.get(
                f"/api/v1/messages/conversations/{dm_a_staff}/messages",
                headers=_hdr(admin_tok),
            ).status_code
            == 403
        )

        # 4b. Unread -> Delivered -> Read accuracy
        r_convs_a = client.get("/api/v1/messages/conversations", headers=_hdr(bm_a_tok))
        assert r_convs_a.status_code == 200
        dm_summary = next(c for c in r_convs_a.json()["items"] if c["conversation_id"] == dm_owner_a)
        assert dm_summary["unread_count"] == 1

        client.post(
            f"/api/v1/messages/conversations/{dm_owner_a}/delivered",
            headers=_hdr(bm_a_tok),
            json={"last_delivered_seq": 1},
        )
        r_check_deliv = client.get(
            f"/api/v1/messages/conversations/{dm_owner_a}/messages",
            headers=_hdr(admin_tok),
        )
        assert r_check_deliv.json()["items"][0]["delivery_state"] == "DELIVERED"

        client.post(
            f"/api/v1/messages/conversations/{dm_owner_a}/read",
            headers=_hdr(bm_a_tok),
            json={"last_read_seq": 1},
        )
        r_check_read = client.get(
            f"/api/v1/messages/conversations/{dm_owner_a}/messages",
            headers=_hdr(admin_tok),
        )
        assert r_check_read.json()["items"][0]["delivery_state"] == "READ"

        # 4c. Reply, Reaction, Edit, Recall, Hide-for-self, Search, Pin
        r_reply = client.post(
            f"/api/v1/messages/conversations/{dm_owner_a}/messages",
            headers=_hdr(bm_a_tok),
            json={"body_text": "Dạ em đã kiểm tra lô sữa tươi 1L rồi ạ.", "reply_to_message_id": msg1_id},
        )
        assert r_reply.status_code == 201
        msg2_id = r_reply.json()["message_id"]
        assert r_reply.json()["reply_to"]["message_id"] == msg1_id

        r_rx = client.post(
            f"/api/v1/messages/items/{msg2_id}/reactions",
            headers=_hdr(admin_tok),
            json={"emoji": "👍"},
        )
        assert r_rx.status_code == 200
        assert r_rx.json()["reactions"][0]["count"] == 1

        r_edit = client.patch(
            f"/api/v1/messages/items/{msg2_id}",
            headers=_hdr(bm_a_tok),
            json={"body_text": "Dạ em đã kiểm tra lô LOT-001 (10 hộp) rồi ạ."},
        )
        assert r_edit.status_code == 200
        assert r_edit.json()["is_edited"] is True

        r_pin = client.post(
            f"/api/v1/messages/conversations/{dm_owner_a}/pins/{msg2_id}",
            headers=_hdr(admin_tok),
        )
        assert r_pin.status_code == 200 and r_pin.json()["pinned"] is True

        r_search = client.get(
            f"/api/v1/messages/conversations/{dm_owner_a}/messages",
            headers=_hdr(admin_tok),
            params={"q": "LOT-001"},
        )
        assert len(r_search.json()["items"]) == 1

        # Recall message 1 -> reply on msg2 stays intact with recalled preview
        r_rec = client.post(
            f"/api/v1/messages/items/{msg1_id}/recall",
            headers=_hdr(admin_tok),
        )
        assert r_rec.status_code == 200
        assert r_rec.json()["is_recalled"] is True

        r_after_rec = client.get(
            f"/api/v1/messages/conversations/{dm_owner_a}/messages",
            headers=_hdr(bm_a_tok),
        )
        m2_after = next(m for m in r_after_rec.json()["items"] if m["message_id"] == msg2_id)
        assert m2_after["reply_to"]["is_recalled"] is True

        # 4d. Attachments: valid JPEG (EXIF stripped + thumb), blocked SVG/HTML, removed-member blocked
        r_grp_a = client.post(
            "/api/v1/messages/conversations/group",
            headers=_hdr(bm_a_tok),
            json={
                "conversation_type": "STORE_GROUP",
                "title": "Nhóm Vận Hành An Bình",
                "location_id": "loc_aaaaaaaaaaaaaaaa",
                "member_user_ids": [admin_id],
            },
        )
        assert r_grp_a.status_code == 201, r_grp_a.text
        grp_a_id = r_grp_a.json()["conversation_id"]

        # Branch A manager cannot add Branch B manager into Branch A's store group!
        r_bad_add = client.post(
            f"/api/v1/messages/conversations/{grp_a_id}/members",
            headers=_hdr(bm_a_tok),
            json={"add_user_ids": [bm_b_id]},
        )
        assert r_bad_add.status_code == 403

        # Post secret historical message BEFORE adding staff_a
        r_hist = client.post(
            f"/api/v1/messages/conversations/{grp_a_id}/messages",
            headers=_hdr(bm_a_tok),
            json={"body_text": "Lịch sử nội bộ trước khi nhân viên mới vào nhóm."},
        )
        assert r_hist.status_code == 201

        # Now add staff_a -> visible_from_seq = 1 -> CANNOT see historical msg #1!
        r_add_staff = client.post(
            f"/api/v1/messages/conversations/{grp_a_id}/members",
            headers=_hdr(bm_a_tok),
            json={"add_user_ids": [staff_a_id]},
        )
        assert r_add_staff.status_code == 200
        r_staff_hist = client.get(
            f"/api/v1/messages/conversations/{grp_a_id}/messages",
            headers=_hdr(staff_a_tok),
        )
        assert r_staff_hist.status_code == 200
        assert r_staff_hist.json()["items"] == []

        # Upload active SVG disguised as .png -> MUST reject 415!
        r_bad_up = client.post(
            "/api/v1/messages/attachments",
            headers=_hdr(bm_a_tok),
            data={"conversation_id": grp_a_id},
            files={"file": ("evil.png", b"<svg onload=alert(1)></svg>", "image/png")},
        )
        assert r_bad_up.status_code == 415

        # Upload valid JPEG with EXIF -> strips EXIF, generates thumbnail, attaches to msg #2
        r_good_up = client.post(
            "/api/v1/messages/attachments",
            headers=_hdr(bm_a_tok),
            data={"conversation_id": grp_a_id},
            files={"file": ("ke-hang.jpg", _make_jpeg_with_exif(), "image/jpeg")},
        )
        assert r_good_up.status_code == 201, r_good_up.text
        att_id = r_good_up.json()["attachment_id"]
        assert r_good_up.json()["has_thumbnail"] is True

        r_send_img = client.post(
            f"/api/v1/messages/conversations/{grp_a_id}/messages",
            headers=_hdr(bm_a_tok),
            json={"body_text": "Ảnh quầy hàng mới", "attachment_ids": [att_id]},
        )
        assert r_send_img.status_code == 201

        # staff_a CAN download att_id while active member; EXIF stripped from downloaded bytes!
        r_dl_ok = client.get(
            f"/api/v1/messages/attachments/{att_id}/download",
            headers=_hdr(staff_a_tok),
        )
        assert r_dl_ok.status_code == 200
        assert b"GPSCameraMaker" not in r_dl_ok.content
        assert r_dl_ok.headers.get("x-content-type-options") == "nosniff"

        # Branch B Manager CANNOT download Branch A's attachment!
        assert (
            client.get(
                f"/api/v1/messages/attachments/{att_id}/download",
                headers=_hdr(bm_b_tok),
            ).status_code
            == 403
        )

        # Remove staff_a from group -> immediately gets 403 on BOTH messages AND attachment download!
        r_rem = client.post(
            f"/api/v1/messages/conversations/{grp_a_id}/members",
            headers=_hdr(bm_a_tok),
            json={"remove_user_id": staff_a_id},
        )
        assert r_rem.status_code == 200
        assert (
            client.get(
                f"/api/v1/messages/attachments/{att_id}/download",
                headers=_hdr(staff_a_tok),
            ).status_code
            == 403
        )

        # 4e. Business Card Live Permissions & Forwarding Non-Leakage
        # Share PRODUCT card in dm_a_staff -> bm_a sees cost_visibility=VISIBLE, staff_a sees RESTRICTED!
        r_prod_card = client.post(
            f"/api/v1/messages/conversations/{dm_a_staff}/messages",
            headers=_hdr(bm_a_tok),
            json={
                "body_text": "Kiểm tra giúp sản phẩm này",
                "business_card": {"card_type": "PRODUCT", "entity_id": "SKU-A01"},
            },
        )
        assert r_prod_card.status_code == 201
        assert r_prod_card.json()["business_card"]["cost_visibility"] == "VISIBLE"

        r_staff_view_card = client.get(
            f"/api/v1/messages/conversations/{dm_a_staff}/messages",
            headers=_hdr(staff_a_tok),
        )
        staff_card = r_staff_view_card.json()["items"][-1]["business_card"]
        assert staff_card["access_status"] == "ACCESSIBLE"
        assert staff_card["cost_visibility"] == "RESTRICTED"
        assert all("Giá vốn" not in m["label"] for m in staff_card["metrics_preview"])

        # Share Branch A's BRANCH_REQUEST in EXEC_GROUP containing Owner + bm_a + bm_b
        r_exec = client.post(
            "/api/v1/messages/conversations/group",
            headers=_hdr(admin_tok),
            json={
                "conversation_type": "EXEC_GROUP",
                "title": "Nhóm Điều Hành Toàn Chuỗi",
                "member_user_ids": [bm_a_id, bm_b_id],
            },
        )
        assert r_exec.status_code == 201
        exec_id = r_exec.json()["conversation_id"]

        r_req_card_dm = client.post(
            f"/api/v1/messages/conversations/{dm_owner_a}/messages",
            headers=_hdr(bm_a_tok),
            json={"business_card": {"card_type": "BRANCH_REQUEST", "entity_id": req_id}},
        )
        assert r_req_card_dm.status_code == 201
        req_card_msg_id = r_req_card_dm.json()["message_id"]

        # Forward Branch A's request card into EXEC_GROUP -> bm_b MUST get PERMISSION_DENIED on the card!
        r_fwd = client.post(
            f"/api/v1/messages/items/{req_card_msg_id}/forward",
            headers=_hdr(admin_tok),
            json={"target_conversation_id": exec_id, "note_text": "Tham khảo quy trình xử lý"},
        )
        assert r_fwd.status_code == 201
        r_bm_b_exec = client.get(
            f"/api/v1/messages/conversations/{exec_id}/messages",
            headers=_hdr(bm_b_tok),
        )
        b_card = r_bm_b_exec.json()["items"][-1]["business_card"]
        assert b_card["access_status"] == "PERMISSION_DENIED"
        assert b_card["target_href"] is None

        # 4f. Announcement Channel + Read ACK
        r_ann = client.post(
            "/api/v1/messages/conversations/group",
            headers=_hdr(admin_tok),
            json={
                "conversation_type": "ANNOUNCEMENT",
                "title": "Thông báo vận hành tháng 12",
                "member_user_ids": [bm_a_id, bm_b_id],
            },
        )
        assert r_ann.status_code == 201
        ann_id = r_ann.json()["conversation_id"]

        # bm_a cannot broadcast into announcement channel (403)
        assert (
            client.post(
                f"/api/v1/messages/conversations/{ann_id}/messages",
                headers=_hdr(bm_a_tok),
                json={"body_text": "Thử gửi vào kênh thông báo"},
            ).status_code
            == 403
        )
        r_ann_msg = client.post(
            f"/api/v1/messages/conversations/{ann_id}/messages",
            headers=_hdr(admin_tok),
            json={"body_text": "Các cửa hàng hoàn tất kiểm kê hạn dùng trước 18h hôm nay."},
        )
        assert r_ann_msg.status_code == 201
        r_ack = client.post(
            f"/api/v1/messages/conversations/{ann_id}/ack",
            headers=_hdr(bm_a_tok),
        )
        assert r_ack.status_code == 200
        assert r_ack.json()["my_announcement_acked"] is True
        assert r_ack.json()["announcement_acked_count"] == 1
        assert r_ack.json()["announcement_total_recipients"] == 2

        # 4g. Create task directly from chat message + Presence heartbeat + On-demand AI assist
        r_mk_task = client.post(
            f"/api/v1/messages/items/{msg2_id}/create-work",
            headers=_hdr(admin_tok),
            json={
                "action_type": "CREATE_TASK",
                "title": "Kiểm tra lô LOT-001 tại An Bình",
                "location_id": "loc_aaaaaaaaaaaaaaaa",
                "priority": "HIGH",
                "assignee_user_id": bm_a_id,
            },
        )
        assert r_mk_task.status_code == 201, r_mk_task.text
        assert r_mk_task.json()["created_id"].startswith("otask_")

        r_hb = client.post("/api/v1/messages/presence/heartbeat", headers=_hdr(bm_a_tok))
        assert r_hb.status_code == 200 and r_hb.json()["ok"] is True

        r_ai = client.post(
            f"/api/v1/messages/conversations/{dm_owner_a}/ai-assist",
            headers=_hdr(admin_tok),
            json={"mode": "SUMMARIZE"},
        )
        assert r_ai.status_code == 200, r_ai.text
        assert r_ai.json()["is_ai_generated"] is True

        # 4h. Orphan cleanup only removes old STAGED attachments, never ATTACHED ones
        r_orphan = client.post(
            "/api/v1/messages/attachments",
            headers=_hdr(bm_a_tok),
            data={"conversation_id": dm_owner_a},
            files={"file": ("orphan.png", _make_png_with_exif(), "image/png")},
        )
        assert r_orphan.status_code == 201
        orphan_id = r_orphan.json()["attachment_id"]
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            o_row = s.scalar(select(MsgAttachment).where(MsgAttachment.public_id == orphan_id))
            assert o_row is not None
            o_row.created_at = o_row.created_at - timedelta(hours=3)
            s.commit()
            removed = cleanup_orphaned_attachments(s, settings=test_settings, max_age_minutes=120)
            s.commit()
            assert removed == 1
            still_attached = s.scalar(select(MsgAttachment).where(MsgAttachment.public_id == att_id))
            assert still_attached is not None and still_attached.status == "ATTACHED"
            # Verify durable realtime event log captured events
            rt_cnt = s.scalar(select(MsgRealtimeEvent.id).limit(1))
            assert rt_cnt is not None
    finally:
        app.dependency_overrides.pop(get_settings, None)
        engine.dispose()
