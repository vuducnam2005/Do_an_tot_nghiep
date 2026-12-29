"""An admin deletes an account: nobody can use it again, and everything it recorded stays readable."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, select
from sqlalchemy.orm import Session

from app.core.errors import AppServiceError
from app.main import app
from app.modules.audit.models import CentralAuditEvent
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.service import create_member_user, delete_member_user
from app.modules.identity.models import IdentityRecoveryToken
from app.modules.messaging.models import MsgParticipant
from app.modules.organization.models import UserLocationMembership
from tests.auth.test_rbac_and_users_postgres import (  # noqa: F401 - the fixture is used by name
    _login,
    _RbacPgCtx,
    _seed_active_admin,
    rbac_pg_schema,
)

pytestmark = pytest.mark.postgres_integration

USERS = "/api/v1/auth/users"
PASSWORD = "StoreManager#2026!"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _ready_account(client: TestClient, admin: dict[str, str], body: dict[str, object]) -> tuple[int, str]:
    """An account past its first password change, and a token it is signed in with."""
    created = client.post(USERS, headers=admin, json={"temporary_password": "FirstTime#2026!", **body})
    assert created.status_code == 201, created.text
    first = _login(client, str(body["username"]), "FirstTime#2026!")
    changed = client.post(
        "/api/v1/auth/change-password",
        headers=_headers(first),
        json={"current_password": "FirstTime#2026!", "new_password": PASSWORD},
    )
    assert changed.status_code == 200, changed.text
    return int(created.json()["id"]), str(changed.json()["access_token"])


def test_deleted_store_manager_is_locked_out_and_its_history_stays(rbac_pg_schema: _RbacPgCtx) -> None:  # noqa: F811
    _seed_active_admin(rbac_pg_schema.scoped_dsn)
    engine = create_engine(rbac_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    with TestClient(app) as client:
        admin = _headers(_login(client, "seed_admin", "AdminPass#2026!"))
        store = client.post(
            "/api/v1/org/locations",
            headers=admin,
            json={"location_code": "HN01", "location_name": "Cơ sở Phố Xốm", "location_type": "STORE"},
        )
        assert store.status_code in (200, 201), store.text
        store_id = store.json()["location_id"]
        body = {
            "username": "ql_cu", "display_name": "Quản lý cũ", "role": "branch_manager",
            "location_access_mode": "SCOPED", "location_ids": [store_id],
        }
        manager_id, manager_token = _ready_account(client, admin, body)
        colleague_id, _ = _ready_account(
            client, admin, {"username": "dong_nghiep", "display_name": "Đồng nghiệp", "role": "manager",
                            "location_access_mode": "ALL_LOCATIONS"},
        )
        group = {"conversation_type": "EXEC_GROUP", "title": "Nhóm thử", "member_user_ids": [manager_id, colleague_id]}
        for kind, chat in (("direct", {"target_user_id": manager_id}), ("group", group)):
            made = client.post(f"/api/v1/messages/conversations/{kind}", headers=admin, json=chat)
            assert made.status_code in (200, 201), made.text
        code = client.post(f"/api/v1/identity/admin/users/{manager_id}/recovery-handoff", headers=admin, json={})
        assert code.status_code in (200, 201), code.text

        gone = client.delete(f"{USERS}/{manager_id}", headers=admin)
        assert gone.status_code == 200, gone.text
        assert gone.json() == {"user_id": manager_id, "username": "ql_cu"}

        # Nothing the person had still opens the door
        assert client.get("/api/v1/auth/me", headers=_headers(manager_token)).status_code == 401
        assert client.post("/api/v1/auth/login", json={"username": "ql_cu", "password": PASSWORD}).status_code == 401
        used_code = client.post(
            "/api/v1/auth/recovery/confirm",
            json={
                "username": "ql_cu",
                "recovery_token": code.json()["one_time_recovery_code"],
                "new_password": "ComeBack#2026!",
            },
        )
        assert used_code.status_code >= 400

        # It is in no list, and no other action can bring it back
        for query in ("", "?q=ql_cu", "?is_active=false", f"?location_id={store_id}"):
            assert manager_id not in [row["id"] for row in client.get(USERS + query, headers=admin).json()["items"]]
        members = client.get("/api/v1/org/memberships", headers=admin)
        assert members.status_code == 200 and manager_id not in [row["user_id"] for row in members.json()["users"]]
        assert client.patch(f"{USERS}/{manager_id}", headers=admin, json={"is_active": True}).status_code == 404
        assert client.post(f"{USERS}/{manager_id}/revoke-sessions", headers=admin).status_code == 404
        assert client.delete(f"{USERS}/{manager_id}", headers=admin).status_code == 404

        with Session(engine) as session:
            row = session.get(AuthUser, manager_id)
            assert row is not None and row.deleted_at is not None and not row.is_active
            assert (row.display_name, row.username) == ("Quản lý cũ", f"ql_cu (đã xóa #{manager_id})")
            assert session.scalars(
                select(AuthSession.id).where(AuthSession.user_id == manager_id, AuthSession.revoked_at.is_(None))
            ).all() == []
            assert session.scalars(
                select(IdentityRecoveryToken.id).where(
                    IdentityRecoveryToken.user_id == manager_id, IdentityRecoveryToken.revoked_at.is_(None)
                )
            ).all() == []
            assert session.scalars(
                select(UserLocationMembership.is_active).where(UserLocationMembership.user_id == manager_id)
            ).all() == [False]
            chats = session.scalars(select(MsgParticipant.is_active).where(MsgParticipant.user_id == manager_id)).all()
            assert chats.count(True) == 1, "only the two-person chat keeps the name"
            event = session.scalar(select(CentralAuditEvent).where(CentralAuditEvent.event_action == "USER_DELETED"))
            assert event is not None and event.target_id == "ql_cu"

        # The username is free: the next manager of that store can have it
        next_id, next_token = _ready_account(client, admin, {**body, "display_name": "Quản lý mới"})
        assert next_id != manager_id
        assert client.get("/api/v1/auth/me", headers=_headers(next_token)).json()["display_name"] == "Quản lý mới"
    engine.dispose()


def test_only_an_admin_deletes_and_one_admin_always_remains(rbac_pg_schema: _RbacPgCtx) -> None:  # noqa: F811
    _seed_active_admin(rbac_pg_schema.scoped_dsn)
    engine = create_engine(rbac_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    with TestClient(app) as client:
        admin = _headers(_login(client, "seed_admin", "AdminPass#2026!"))
        admin_id = int(client.get("/api/v1/auth/me", headers=admin).json()["id"])
        manager_id, manager_token = _ready_account(
            client, admin, {"username": "quan_ly", "display_name": "Quản lý chuỗi", "role": "manager",
                            "location_access_mode": "ALL_LOCATIONS"},
        )
        viewer_id, _ = _ready_account(
            client, admin, {"username": "nguoi_xem", "display_name": "Người xem", "role": "viewer",
                            "location_access_mode": "ALL_LOCATIONS"},
        )
        assert client.delete(f"{USERS}/{viewer_id}", headers=_headers(manager_token)).status_code == 403
        assert client.delete(f"{USERS}/{viewer_id}").status_code == 401
        own = client.delete(f"{USERS}/{admin_id}", headers=admin)
        assert (own.status_code, own.json()["error_code"]) == (409, "SELF_DELETE_FORBIDDEN")
        assert client.delete(f"{USERS}/999999", headers=admin).status_code == 404
        assert client.get("/api/v1/auth/me", headers=admin).status_code == 200

    # Two admins delete each other at the same moment
    with Session(engine) as session:
        other_id = create_member_user(
            session, username="admin_hai", display_name="Admin hai", role="admin", temporary_password=PASSWORD
        ).id

    def attempt(target: int, actor: int) -> str:
        with Session(engine) as session:
            try:
                delete_member_user(session, target_user_id=target, actor_user_id=actor)
                session.commit()
                return "xóa"
            except AppServiceError as refused:
                session.rollback()
                return refused.error_code

    with ThreadPoolExecutor(max_workers=2) as both:
        results = [both.submit(attempt, other_id, admin_id), both.submit(attempt, admin_id, other_id)]
        assert sorted(r.result() for r in results) == ["ADMIN_REQUIRED", "xóa"]
    with Session(engine) as session:
        left = session.scalars(select(AuthUser.id).where(AuthUser.is_active.is_(True), AuthUser.role == "admin")).all()
        assert len(left) == 1
    engine.dispose()
