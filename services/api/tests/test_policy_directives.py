"""Policy directives: who receives them, that nobody else does, and that each store confirms for itself."""

from __future__ import annotations

from datetime import datetime
import json
from pathlib import Path
import secrets

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from app.db.session import session_scope
from app.main import app
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.service import hash_password
from app.modules.messaging.models import MsgRealtimeEvent
from app.modules.messaging.realtime import _poll_events_batch
from app.modules.organization.models import OrgLocation, UserLocationMembership
from tests.recommendations.test_policy_board import BOARD, NS, PASSWORD, Q1, Q7, _body, _card, _seed
from tests.replenishment.test_replenish_34_plans_allocation_and_drafts import _login_headers, _override_settings
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401

pytestmark = pytest.mark.postgres_integration

URL = "/api/v1/messages/directives"
SUMMARY = "/api/v1/alerts/navigation-summary"


def _add_store_managers(settings) -> dict[str, int]:
    with session_scope(settings) as session:
        places = {loc.public_id: loc.id for loc in session.scalars(select(OrgLocation))}
        people = {}
        for name, place in (("ql_q1", Q1), ("ql_q7", Q7)):
            person = AuthUser(
                username=name,
                display_name=f"Quản lý {name}",
                password_hash=hash_password(PASSWORD),
                role="branch_manager",
                is_admin=False,
                is_active=True,
                must_change_password=False,
                location_access_mode="SCOPED",
            )
            session.add(person)
            session.flush()
            session.add(
                UserLocationMembership(user_id=person.id, location_id=places[place], source_namespace=NS, is_active=True)
            )
            people[name] = int(person.id)
        staff = AuthUser(
            username="nv_q1", display_name="Nhân viên", password_hash=hash_password(PASSWORD), role="branch_staff",
            is_admin=False, is_active=True, must_change_password=False, location_access_mode="SCOPED",
        )
        session.add(staff)
        session.flush()
        session.add(UserLocationMembership(user_id=staff.id, location_id=places[Q1], source_namespace=NS, is_active=True))
        session.commit()
        return people


def _issue(**extra: object) -> dict:
    return {
        "category": "REVENUE_OPS",
        "priority": "URGENT",
        "title": "Kế hoạch doanh thu tuần cuối tháng",
        "body_text": "Tập trung hàng Tết.\nBáo cáo trước 21 giờ mỗi ngày.",
        "key_metric": "Doanh thu 120 triệu/tuần",
        "idempotency_key": f"t-{secrets.token_hex(8)}",
        **extra,
    }


def _streamed(settings, user_id: int) -> list[str]:
    """Titles of the directives the live stream would send this person."""
    with session_scope(settings) as session:
        token_hash = session.scalar(
            select(AuthSession.token_hash).where(AuthSession.user_id == user_id).order_by(AuthSession.id.desc())
        )
    alive, events, _ = _poll_events_batch(
        settings, source_namespace=NS, token_hash=str(token_hash), user_id=user_id, cursor_id=0
    )
    assert alive
    return [json.loads(raw)["title"] for _, kind, raw in events if kind == "POLICY_ISSUED"]


def test_directives_reach_the_right_stores_and_are_confirmed_one_by_one(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    settings = _seed(tmp_path, sales_pg_env)
    ids = _add_store_managers(settings)
    with _override_settings(settings), TestClient(app) as client:
        boss = _login_headers(client, "pb_manager", PASSWORD)
        q1 = _login_headers(client, "ql_q1", PASSWORD)
        q7 = _login_headers(client, "ql_q7", PASSWORD)
        staff = _login_headers(client, "nv_q1", PASSWORD)

        # One store only
        body = _issue(location_ids=[Q7], title="Kiểm kê tủ mát Phố Xốm")
        sent = client.post(URL, json=body, headers=boss)
        assert sent.status_code == 201, sent.text
        only_q7 = sent.json()
        assert only_q7["is_chain_wide"] is False and [r["location_id"] for r in only_q7["receipts"]] == [Q7]
        assert client.post(URL, json=body, headers=boss).json()["directive_id"] == only_q7["directive_id"], "sent twice"

        # The other store hears nothing: not in the list, not by id, not on the stream, not on the bell
        assert client.get(URL, headers=q1).json()["items"] == []
        assert client.get(URL, params={"location_id": Q7}, headers=q1).json()["items"] == []
        assert client.get(URL, params={"directive_id": only_q7["directive_id"]}, headers=q1).json()["items"] == []
        opened = client.get(URL, params={"directive_id": only_q7["directive_id"], "show": "PRICE_PROMO"}, headers=q7).json()
        assert [i["directive_id"] for i in opened["items"]] == [only_q7["directive_id"]] and opened["total"] == 1
        assert client.post(f"{URL}/{only_q7['directive_id']}/confirm", headers=q1).status_code == 404
        assert _streamed(settings, ids["ql_q1"]) == [] and _streamed(settings, ids["ql_q7"]) == [only_q7["title"]]
        assert client.get(SUMMARY, headers=q1).json()["policies"]["unconfirmed_count"] == 0
        bell = client.get(SUMMARY, headers=q7).json()
        assert bell["policies"]["unconfirmed_count"] == 1
        assert bell["policies"]["newest"][0]["title"] == only_q7["title"]
        assert bell["messages"]["unread_messages_count"] == 0, "a directive is not a chat message"
        assert client.get("/api/v1/messages/conversations", headers=q7).json()["items"] == []

        # The whole chain: both stores get it and each confirms for itself
        everyone = client.post(URL, json=_issue(), headers=boss).json()
        assert everyone["is_chain_wide"] is True and everyone["store_count"] == 2
        confirmed = client.post(f"{URL}/{everyone['directive_id']}/confirm", headers=q7)
        assert confirmed.status_code == 200 and confirmed.json()["needs_my_confirmation"] is False
        assert [r["location_id"] for r in confirmed.json()["receipts"]] == [Q7], "a store sees its own line only"
        first_time = datetime.fromisoformat(confirmed.json()["receipts"][0]["acknowledged_at"])
        again = client.post(f"{URL}/{everyone['directive_id']}/confirm", headers=q7).json()
        assert datetime.fromisoformat(again["receipts"][0]["acknowledged_at"]) == first_time
        seen_by_boss = client.get(URL, headers=boss).json()
        progress = {
            r["location_id"]: bool(r["acknowledged_at"])
            for r in next(i for i in seen_by_boss["items"] if i["directive_id"] == everyone["directive_id"])["receipts"]
        }
        assert progress == {Q1: False, Q7: True}
        assert seen_by_boss["counts"]["UNCONFIRMED"] == 2 and seen_by_boss["can_issue"] is True
        assert client.get(URL, params={"show": "UNCONFIRMED"}, headers=q1).json()["total"] == 1

        # Head office sees how far the stores have come; a store may not read the figures of the whole chain
        key = client.get("/api/v1/ops/key-data", headers=boss)
        assert key.status_code == 200, key.text
        assert key.json()["directives"] == {
            "issued_count": 2, "active_count": 2, "receipts_expected": 3, "receipts_confirmed": 1,
            "waiting_stores": ["Cơ sở Cầu Giấy", "Cơ sở Phố Xốm"],
        }
        done_actions = [(a["topic"], a["summary_vi"]) for a in key.json()["recent_actions"]]
        assert ("DECISION", f"Quản lý ql_q7 xác nhận đã nhận {everyone['code']}.") in done_actions
        assert client.get("/api/v1/ops/key-data", headers=q7).status_code == 403

        # The store cards: who runs each store, what it holds, which policies still wait there
        assert client.get("/api/v1/org/network", headers=q7).status_code == 403
        network = client.get("/api/v1/org/network", headers=boss)
        assert network.status_code == 200, network.text
        places = {place["location_id"]: place for place in network.json()["places"]}
        assert [p["username"] for p in places[Q1]["managers"]] == ["ql_q1"] and places[Q1]["staff_count"] == 1
        assert (places[Q1]["policies_running"], places[Q1]["policies_unconfirmed"]) == (1, 1)
        assert (places[Q7]["policies_running"], places[Q7]["policies_unconfirmed"]) == (2, 1)
        assert network.json()["manager_count"] == 2 and network.json()["policies_running"] == 2
        assert network.json()["stock_units"] == sum(place["stock_units"] for place in places.values()) > 0

        # Rights: a store may not issue, head office may not confirm for a store, counter staff see nothing
        assert client.post(URL, json=_issue(), headers=q1).status_code == 403
        assert client.post(f"{URL}/{everyone['directive_id']}/confirm", headers=boss).status_code == 403
        assert client.get(URL, headers=staff).status_code == 403
        assert client.post(URL, json=_issue(location_ids=["loc_unknown0000000"]), headers=boss).status_code == 422
        assert client.post(URL, json=_issue(title="ab"), headers=boss).status_code == 422

        # Nobody can write into a policy channel through the chat
        with session_scope(settings) as session:
            from app.modules.messaging.models import MsgConversation

            channel = session.scalar(select(MsgConversation.public_id).where(MsgConversation.channel_key == "policy:all"))
        assert client.post(
            f"/api/v1/messages/conversations/{channel}/messages", json={"body_text": "Xin chào"}, headers=boss
        ).status_code == 403

        # Talking it over with head office: the card travels, and only to people who may see it
        chat = client.post("/api/v1/messages/conversations/direct", json={"target_user_id": only_q7["issued_by_user_id"]}, headers=q7)
        assert chat.status_code in (200, 201), chat.text
        said = client.post(
            f"/api/v1/messages/conversations/{chat.json()['conversation_id']}/messages",
            json={"body_text": "Xin thêm một ngày.", "business_card": {"card_type": "POLICY_DIRECTIVE", "entity_id": only_q7["directive_id"]}},
            headers=q7,
        )
        assert said.status_code in (200, 201), said.text
        assert said.json()["business_card"]["title"] == only_q7["title"]
        leak = client.post("/api/v1/messages/conversations/direct", json={"target_user_id": only_q7["issued_by_user_id"]}, headers=q1).json()
        assert client.post(
            f"/api/v1/messages/conversations/{leak['conversation_id']}/messages",
            json={"business_card": {"card_type": "POLICY_DIRECTIVE", "entity_id": only_q7["directive_id"]}},
            headers=q1,
        ).status_code == 403

        # Someone moved out of the store stops hearing from it
        with session_scope(settings) as session:
            session.query(UserLocationMembership).filter_by(user_id=ids["ql_q7"]).update({"is_active": False})
            session.commit()
        client.post(URL, json=_issue(location_ids=[Q7], title="Chính sách sau khi đổi quản lý"), headers=boss)
        assert "Chính sách sau khi đổi quản lý" not in _streamed(settings, ids["ql_q7"])


def test_every_approval_sends_exactly_one_directive_to_its_store(
    tmp_path: Path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    settings = _seed(tmp_path, sales_pg_env)
    _add_store_managers(settings)
    with _override_settings(settings), TestClient(app) as client:
        boss = _login_headers(client, "pb_manager", PASSWORD)
        q1 = _login_headers(client, "ql_q1", PASSWORD)
        q7 = _login_headers(client, "ql_q7", PASSWORD)

        # A restock approved on the board
        units = _card(client, boss, "SKU-ZERO")["actions"][0]["base_qty"]
        body = _body("SKU-ZERO", transfer_base_qty=units, buy_purchase_qty=0)
        for _ in range(2):
            assert client.post(f"{BOARD}/approve", json=body, headers=boss).status_code == 200
        items = client.get(URL, headers=q1).json()["items"]
        assert len(items) == 1
        transfer = items[0]
        assert transfer["category"] == "STOCK" and transfer["needs_my_confirmation"] is True
        facts = {f["label"]: f["value"] for f in transfer["facts"]}
        assert facts["Mặt hàng"] and str(units) in facts["Hành động"] and "Kho Trung Tâm" in facts["Hành động"]
        assert transfer["documents"][0]["kind"] == "TRANSFER"

        # A threshold decision
        assert client.post(f"{BOARD}/approve", json=_body("SKU-SURGE", "RAISE_MIN_STOCK"), headers=boss).status_code == 200
        items = client.get(URL, headers=q1).json()["items"]
        assert len(items) == 2 and items[0]["source_type"] == "DECISION"
        assert items[0]["facts"][0]["value"].startswith("Gạo ST25")

        # A store asks; nothing is sent until head office says yes
        asked = client.post(f"{BOARD}/submit", json=_body("SKU-EXP", acknowledge_conflicts=True), headers=q1)
        assert asked.status_code == 200, asked.text
        assert client.get(URL, headers=q1).json()["total"] == 2
        plan_id = next(d["document_id"] for d in asked.json()["documents"] if d["kind"] == "PLAN")
        plan = client.get(f"/api/v1/replenishment/plans/{plan_id}", headers=boss).json()
        done = client.post(
            f"/api/v1/replenishment/plans/{plan_id}/approve",
            json={"expected_version": plan["current_version"], "idempotency_key": "approve-plan-0001", "create_drafts_immediately": True},
            headers=boss,
        )
        assert done.status_code == 200, done.text
        assert client.get(URL, headers=q1).json()["total"] == 3

        # The other store saw none of it
        assert client.get(URL, headers=q7).json()["items"] == []
        with session_scope(settings) as session:
            issued = [e for e in session.scalars(select(MsgRealtimeEvent)) if e.event_type == "POLICY_ISSUED"]
        assert len(issued) == 3
