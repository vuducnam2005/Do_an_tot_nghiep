"""PostgreSQL integration tests for unified notification badges, alert severity/pulse metadata,
read-vs-unresolved separation, cross-branch/RBAC isolation, and customer storefront isolation."""

from __future__ import annotations

from datetime import datetime, timezone
import secrets

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.modules.alerts.models import AlertEvent
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.cskh.models import CskhRealtimeEvent
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.sales.profiles import resolve_sales_source_profile
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration


def _login_staff(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, f"Staff login failed for {username}: {resp.text}"
    return str(resp.json()["access_token"])


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _register_customer(client: TestClient, email: str, full_name: str) -> str:
    resp = client.post(
        "/api/v1/storefront/auth/register",
        json={
            "email": email,
            "password": "CustPassword#2026",
            "full_name": full_name,
            "phone": "0901234567",
        },
    )
    assert resp.status_code == 201, f"Customer register failed: {resp.text}"
    return str(resp.json()["access_token"])


def _ensure_admin_user(session: Session) -> None:
    existing = session.scalar(select(AuthUser).where(AuthUser.username == "admin"))
    if existing is None:
        session.add(
            AuthUser(
                username="admin",
                display_name="Chủ doanh nghiệp QA",
                role="admin",
                is_admin=True,
                password_hash=hash_password("AdminTest#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
        )
    else:
        existing.password_hash = hash_password("AdminTest#2026")
        existing.is_active = True
        existing.must_change_password = False


def test_navigation_summary_requires_auth_and_sets_private_no_store(
    sales_pg_env: SalesPgTestContext,
) -> None:
    app.dependency_overrides[get_settings] = lambda: sales_pg_env.settings
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            session.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            _ensure_admin_user(session)
            session.commit()

        with TestClient(app) as client:
            unauth = client.get("/api/v1/alerts/navigation-summary")
            assert unauth.status_code == 401

            admin_tok = _login_staff(client, "admin", "AdminTest#2026")
            resp = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(admin_tok))
            assert resp.status_code == 200, resp.text
            assert "private" in resp.headers.get("cache-control", "").lower()
            assert "no-store" in resp.headers.get("cache-control", "").lower()
            body = resp.json()
            assert body["alerts"]["can_view"] is True
            assert body["messages"]["can_use"] is True
            assert body["website_admin"]["can_view"] is True
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_alerts_read_vs_unresolved_and_pulse_severity_lifecycle(
    sales_pg_env: SalesPgTestContext,
) -> None:
    app.dependency_overrides[get_settings] = lambda: sales_pg_env.settings
    ns = resolve_sales_source_profile(sales_pg_env.settings, None).source_namespace
    now = datetime.now(timezone.utc)
    crit_pub = f"alrt_{secrets.token_hex(10)}"
    warn_pub = f"alrt_{secrets.token_hex(10)}"

    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            session.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            _ensure_admin_user(session)
            session.add_all(
                [
                    AlertEvent(
                        public_id=crit_pub,
                        source_namespace=ns,
                        rule_code="DATA_QUALITY_AND_PIPELINE",
                        source_domain="DATA_QUALITY",
                        required_permission="data_quality:view",
                        dedupe_key=f"qa-crit-{crit_pub}",
                        episode_number=1,
                        severity="CRITICAL",
                        lifecycle_status="OPEN",
                        signal_active=True,
                        headline_vi="Cảnh báo khẩn cấp kiểm thử dữ liệu",
                        summary_vi="Phát hiện sự cố đồng bộ kiểm thử.",
                        source_ref_type="TEST",
                        source_ref_id="crit-1",
                        source_link_path="/data-quality",
                        source_link_label_vi="Mở chất lượng dữ liệu",
                        occurrence_count=1,
                        first_seen_at=now,
                        last_seen_at=now,
                    ),
                    AlertEvent(
                        public_id=warn_pub,
                        source_namespace=ns,
                        rule_code="LOW_STOCK_PRIORITY",
                        source_domain="INVENTORY_DECISION",
                        required_permission="decisions:view",
                        dedupe_key=f"qa-warn-{warn_pub}",
                        episode_number=1,
                        severity="WARNING",
                        lifecycle_status="OPEN",
                        signal_active=True,
                        headline_vi="Cảnh báo tồn kho thấp kiểm thử",
                        summary_vi="Một mặt hàng chạm ngưỡng cảnh báo.",
                        source_ref_type="TEST",
                        source_ref_id="warn-1",
                        source_link_path="/decisions",
                        source_link_label_vi="Mở hỗ trợ quyết định",
                        occurrence_count=1,
                        first_seen_at=now,
                        last_seen_at=now,
                    ),
                ]
            )
            session.commit()

        with TestClient(app) as client:
            admin_tok = _login_staff(client, "admin", "AdminTest#2026")
            s1 = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(admin_tok)).json()
            assert s1["alerts"]["unread_count"] >= 2
            assert s1["alerts"]["unread_critical_count"] >= 1
            assert s1["alerts"]["unread_warning_count"] >= 1
            assert s1["alerts"]["highest_unread_severity"] == "CRITICAL"
            assert s1["alerts"]["latest_unread_alert_id"] == crit_pub

            # Mark CRITICAL alert as read: unread drops, pulse leaves CRITICAL,
            # BUT unresolved_count MUST NOT drop and read_but_unresolved_count MUST increase!
            r_read = client.post(
                f"/api/v1/alerts/events/{crit_pub}/read",
                json={"is_read": True},
                headers=_hdr(admin_tok),
            )
            assert r_read.status_code == 200, r_read.text
            assert r_read.json()["is_read"] is True
            assert r_read.json()["lifecycle_status"] == "OPEN"

            # Idempotent duplicate mark-read call must not corrupt counts
            r_read_dup = client.post(
                f"/api/v1/alerts/events/{crit_pub}/read",
                json={"is_read": True},
                headers=_hdr(admin_tok),
            )
            assert r_read_dup.status_code == 200

            s2 = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(admin_tok)).json()
            assert s2["alerts"]["unread_count"] == s1["alerts"]["unread_count"] - 1
            assert s2["alerts"]["unread_critical_count"] == s1["alerts"]["unread_critical_count"] - 1
            assert s2["alerts"]["unresolved_count"] == s1["alerts"]["unresolved_count"]
            assert s2["alerts"]["read_but_unresolved_count"] >= 1
            assert s2["alerts"]["highest_unread_severity"] == "WARNING"
            assert s2["alerts"]["latest_unread_alert_id"] == warn_pub

            # Acknowledge WARNING alert -> stops pulse & marks read, but STILL unresolved (ACKNOWLEDGED != RESOLVED)!
            r_ack = client.post(
                f"/api/v1/alerts/events/{warn_pub}/triage",
                json={"action": "ACKNOWLEDGE", "note": "Đã tiếp nhận kiểm tra"},
                headers=_hdr(admin_tok),
            )
            assert r_ack.status_code == 200, r_ack.text
            assert r_ack.json()["lifecycle_status"] == "ACKNOWLEDGED"

            s3 = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(admin_tok)).json()
            assert s3["alerts"]["unread_count"] == s2["alerts"]["unread_count"] - 1
            assert s3["alerts"]["acknowledged_count"] >= 1
            assert s3["alerts"]["unresolved_count"] == s1["alerts"]["unresolved_count"]

            # Resolve WARNING alert -> now leaves unresolved_count
            r_res = client.post(
                f"/api/v1/alerts/events/{warn_pub}/triage",
                json={"action": "RESOLVE", "note": "Đã nhập bổ sung hàng"},
                headers=_hdr(admin_tok),
            )
            assert r_res.status_code == 200
            s4 = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(admin_tok)).json()
            assert s4["alerts"]["unresolved_count"] == s3["alerts"]["unresolved_count"] - 1
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_cross_branch_rbac_messaging_and_cskh_isolation(
    sales_pg_env: SalesPgTestContext,
) -> None:
    app.dependency_overrides[get_settings] = lambda: sales_pg_env.settings
    ns = resolve_sales_source_profile(sales_pg_env.settings, None).source_namespace
    now = datetime.now(timezone.utc)

    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            session.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            _ensure_admin_user(session)
            loc_a = OrgLocation(
                public_id=f"loc_{secrets.token_hex(8)}",
                source_namespace=ns,
                location_code=f"QA_A_{secrets.token_hex(3)}",
                location_name="Chi nhánh Kiểm thử A",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            loc_b = OrgLocation(
                public_id=f"loc_{secrets.token_hex(8)}",
                source_namespace=ns,
                location_code=f"QA_B_{secrets.token_hex(3)}",
                location_name="Chi nhánh Kiểm thử B",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            session.add_all([loc_a, loc_b])
            session.flush()
            loc_a_pub = loc_a.public_id
            loc_b_pub = loc_b.public_id

            bm_a = AuthUser(
                username=f"bm_a_{secrets.token_hex(4)}",
                display_name="Quản lý CN A",
                password_hash=hash_password("BranchMgr#2026"),
                role="branch_manager",
                is_admin=False,
                is_active=True,
                must_change_password=False,
                location_access_mode="SCOPED",
            )
            viewer_u = AuthUser(
                username=f"viewer_{secrets.token_hex(4)}",
                display_name="Người xem nội bộ",
                password_hash=hash_password("ViewerTest#2026"),
                role="viewer",
                is_admin=False,
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            session.add_all([bm_a, viewer_u])
            session.flush()
            bm_a_username = bm_a.username
            bm_a_id = int(bm_a.id)
            viewer_username = viewer_u.username

            session.add(
                UserLocationMembership(
                    source_namespace=ns,
                    user_id=bm_a.id,
                    location_id=loc_a.id,
                    is_active=True,
                )
            )
            # One alert in Branch A, one alert in Branch B
            alert_a_pub = f"alrt_{secrets.token_hex(10)}"
            alert_b_pub = f"alrt_{secrets.token_hex(10)}"
            session.add_all(
                [
                    AlertEvent(
                        public_id=alert_a_pub,
                        source_namespace=ns,
                        rule_code="LOW_STOCK_PRIORITY",
                        source_domain="INVENTORY_DECISION",
                        required_permission="decisions:view",
                        dedupe_key=f"qa-ba-{alert_a_pub}",
                        episode_number=1,
                        severity="WARNING",
                        lifecycle_status="OPEN",
                        signal_active=True,
                        location_public_id=loc_a_pub,
                        location_name=loc_a.location_name,
                        headline_vi="Cảnh báo chi nhánh A",
                        summary_vi="Chi nhánh A tồn kho thấp.",
                        source_ref_type="TEST",
                        source_ref_id="a",
                        source_link_path="/decisions",
                        source_link_label_vi="Xem",
                        occurrence_count=1,
                        first_seen_at=now,
                        last_seen_at=now,
                    ),
                    AlertEvent(
                        public_id=alert_b_pub,
                        source_namespace=ns,
                        rule_code="LOW_STOCK_PRIORITY",
                        source_domain="INVENTORY_DECISION",
                        required_permission="decisions:view",
                        dedupe_key=f"qa-bb-{alert_b_pub}",
                        episode_number=1,
                        severity="CRITICAL",
                        lifecycle_status="OPEN",
                        signal_active=True,
                        location_public_id=loc_b_pub,
                        location_name=loc_b.location_name,
                        headline_vi="Cảnh báo chi nhánh B",
                        summary_vi="Chi nhánh B tồn kho thấp.",
                        source_ref_type="TEST",
                        source_ref_id="b",
                        source_link_path="/decisions",
                        source_link_label_vi="Xem",
                        occurrence_count=1,
                        first_seen_at=now,
                        last_seen_at=now,
                    ),
                ]
            )
            session.commit()

        with TestClient(app) as client:
            admin_tok = _login_staff(client, "admin", "AdminTest#2026")
            bm_a_tok = _login_staff(client, bm_a_username, "BranchMgr#2026")
            viewer_tok = _login_staff(client, viewer_username, "ViewerTest#2026")

            # 1. Viewer role must NOT receive website_admin or branch approval counts
            v_sum = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(viewer_tok)).json()
            assert v_sum["website_admin"]["can_view"] is False
            assert v_sum["website_admin"]["total_actionable_count"] == 0
            assert v_sum["decisions"]["can_approve"] is False

            # 2. Branch Manager A sees Branch A alert, NOT Branch B alert (and gets 403 on Branch B alert)
            bm_sum = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(bm_a_tok)).json()
            assert bm_sum["alerts"]["unread_count"] == 1
            assert bm_sum["alerts"]["unread_critical_count"] == 0
            assert bm_sum["alerts"]["latest_unread_alert_id"] == alert_a_pub
            deny_b = client.post(
                f"/api/v1/alerts/events/{alert_b_pub}/read",
                json={"is_read": True},
                headers=_hdr(bm_a_tok),
            )
            assert deny_b.status_code == 403

            # 3. Internal Messaging: Admin sends message to BM A -> Admin unread stays 0, BM A unread == 1
            conv_resp = client.post(
                "/api/v1/messages/conversations/direct",
                json={"target_user_id": bm_a_id},
                headers=_hdr(admin_tok),
            )
            assert conv_resp.status_code in (200, 201), conv_resp.text
            conv_id = conv_resp.json()["conversation_id"]
            send_resp = client.post(
                f"/api/v1/messages/conversations/{conv_id}/messages",
                json={"body_text": "Kiểm tra quầy hàng sáng nay nhé"},
                headers=_hdr(admin_tok),
            )
            assert send_resp.status_code == 201, send_resp.text
            msg_seq = send_resp.json()["seq"]

            admin_after_send = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(admin_tok)).json()
            bm_after_send = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(bm_a_tok)).json()
            assert admin_after_send["messages"]["unread_messages_count"] == 0
            assert bm_after_send["messages"]["unread_messages_count"] == 1
            assert bm_after_send["messages"]["unread_conversations_count"] == 1

            # BM A marks read -> drops to 0 (and idempotent repeat stays 0)
            for _ in range(2):
                mr = client.post(
                    f"/api/v1/messages/conversations/{conv_id}/read",
                    json={"last_read_seq": msg_seq},
                    headers=_hdr(bm_a_tok),
                )
                assert mr.status_code == 200
            bm_after_read = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(bm_a_tok)).json()
            assert bm_after_read["messages"]["unread_messages_count"] == 0

            # 4. Storefront Customer CSKH Isolation & Staff Branch Scope
            cust_a_tok = _register_customer(client, f"qa_ca_{secrets.token_hex(4)}@example.com", "Khách A")
            cust_b_tok = _register_customer(client, f"qa_cb_{secrets.token_hex(4)}@example.com", "Khách B")

            # Customer token must NEVER access staff navigation-summary
            assert client.get("/api/v1/alerts/navigation-summary", headers=_hdr(cust_a_tok)).status_code == 401

            # Customer A creates ticket assigned to Branch B; Customer B creates unassigned ticket
            t_b = client.post(
                "/api/v1/storefront/cskh/tickets",
                json={"subject": "Hỏi đơn tại CN B", "message_text": "Cho hỏi giờ nhận hàng", "location_id": loc_b_pub},
                headers=_hdr(cust_a_tok),
            )
            assert t_b.status_code == 201, t_b.text
            ticket_b_id = t_b.json()["conversation_id"]

            t_a = client.post(
                "/api/v1/storefront/cskh/tickets",
                json={"subject": "Hỏi đơn tại CN A", "message_text": "Sản phẩm còn không?", "location_id": loc_a_pub},
                headers=_hdr(cust_a_tok),
            )
            assert t_a.status_code == 201, t_a.text
            ticket_a_id = t_a.json()["conversation_id"]

            # Own customer messages are NOT counted as customer unread!
            ca_sum0 = client.get("/api/v1/storefront/notifications/summary", headers=_hdr(cust_a_tok))
            assert ca_sum0.status_code == 200
            assert "private" in ca_sum0.headers.get("cache-control", "").lower()
            assert "no-store" in ca_sum0.headers.get("cache-control", "").lower()
            assert ca_sum0.json()["cskh_unread_count"] == 0

            # BM A ONLY sees Branch A CSKH unread (1), NOT Branch B ticket (gets 403 on Branch B ticket)!
            bm_cskh_sum = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(bm_a_tok)).json()
            assert bm_cskh_sum["website_admin"]["cskh_unread_messages_count"] == 1
            assert bm_cskh_sum["website_admin"]["cskh_unread_tickets_count"] == 1
            assert client.get(f"/api/v1/cskh/staff/tickets/{ticket_b_id}", headers=_hdr(bm_a_tok)).status_code == 403

            # Admin sees both (2)
            adm_cskh_sum = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(admin_tok)).json()
            assert adm_cskh_sum["website_admin"]["cskh_unread_messages_count"] >= 2

            # BM A opens Branch A ticket -> clears staff unread + emits STAFF_ONLY read_updated event
            open_a = client.get(f"/api/v1/cskh/staff/tickets/{ticket_a_id}", headers=_hdr(bm_a_tok))
            assert open_a.status_code == 200
            bm_after_open = client.get("/api/v1/alerts/navigation-summary", headers=_hdr(bm_a_tok)).json()
            assert bm_after_open["website_admin"]["cskh_unread_messages_count"] == 0

            # BM A sends STAFF_INTERNAL_NOTE -> Customer A unread MUST stay 0!
            note_resp = client.post(
                f"/api/v1/cskh/staff/tickets/{ticket_a_id}/messages",
                json={"body_text": "Ghi chú nội bộ: kiểm tra kho sau", "visibility": "STAFF_INTERNAL_NOTE"},
                headers=_hdr(bm_a_tok),
            )
            assert note_resp.status_code == 201
            assert client.get("/api/v1/storefront/notifications/summary", headers=_hdr(cust_a_tok)).json()["cskh_unread_count"] == 0

            # BM A sends PUBLIC_THREAD reply -> Customer A unread == 1, Customer B unread == 0!
            pub_reply = client.post(
                f"/api/v1/cskh/staff/tickets/{ticket_a_id}/messages",
                json={"body_text": "Chào anh/chị, sản phẩm đang sẵn hàng tại CN A ạ.", "visibility": "PUBLIC_THREAD"},
                headers=_hdr(bm_a_tok),
            )
            assert pub_reply.status_code == 201
            ca_sum1 = client.get("/api/v1/storefront/notifications/summary", headers=_hdr(cust_a_tok)).json()
            cb_sum1 = client.get("/api/v1/storefront/notifications/summary", headers=_hdr(cust_b_tok)).json()
            assert ca_sum1["cskh_unread_count"] == 1
            assert ca_sum1["cskh_unread_tickets_count"] == 1
            assert cb_sum1["cskh_unread_count"] == 0
            # Customer B cannot read Customer A's ticket
            assert client.get(f"/api/v1/storefront/cskh/tickets/{ticket_a_id}", headers=_hdr(cust_b_tok)).status_code == 404

            # Customer A opens ticket -> clears customer unread to 0 and writes read_updated event
            c_open = client.get(f"/api/v1/storefront/cskh/tickets/{ticket_a_id}", headers=_hdr(cust_a_tok))
            assert c_open.status_code == 200
            ca_sum2 = client.get("/api/v1/storefront/notifications/summary", headers=_hdr(cust_a_tok)).json()
            assert ca_sum2["cskh_unread_count"] == 0

        with Session(engine) as session:
            session.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            read_evs = list(
                session.scalars(
                    select(CskhRealtimeEvent.event_type).where(
                        CskhRealtimeEvent.event_type == "read_updated"
                    )
                ).all()
            )
            assert len(read_evs) >= 2
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_storefront_app_origin_extracts_single_primary_url_from_comma_list(sales_pg_env) -> None:
    """Comma-separated STOREFRONT_APP_ORIGIN must resolve to the single primary HTTPS origin."""
    from dataclasses import replace
    from app.core.config import resolve_primary_storefront_origin

    assert (
        resolve_primary_storefront_origin(
            "https://shop.ducnamdev.site,https://lite-controls-hip-decisions.trycloudflare.com,http://127.0.0.1:13200",
            fallback="http://127.0.0.1:3100",
        )
        == "https://shop.ducnamdev.site"
    )
    assert (
        resolve_primary_storefront_origin("  'https://shop.ducnamdev.site/' , http://localhost:13200 ")
        == "https://shop.ducnamdev.site"
    )
    assert resolve_primary_storefront_origin("javascript:alert(1)", fallback="") == ""

    settings = replace(
        sales_pg_env.settings,
        storefront_app_origin=(
            "https://shop.ducnamdev.site,https://lite-controls-hip-decisions.trycloudflare.com,http://127.0.0.1:13200"
        ),
    )
    app.dependency_overrides[get_settings] = lambda: settings
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            session.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            _ensure_admin_user(session)
            session.commit()
        with TestClient(app) as client:
            tok = _login_staff(client, "admin", "AdminTest#2026")
            ov = client.get("/api/v1/commerce/admin/overview", headers=_hdr(tok))
            assert ov.status_code == 200, ov.text
            assert ov.json()["storefront_app_origin"] == "https://shop.ducnamdev.site"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
