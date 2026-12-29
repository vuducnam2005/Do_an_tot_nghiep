from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import secrets
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Connection, Engine, create_engine, pool, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import dispose_cached_engines
from app.main import app
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.service import bootstrap_admin_user
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    ValidatedTestTarget,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

pytestmark = pytest.mark.postgres_integration

_API_DIR = Path(__file__).resolve().parents[2]


class _RbacPgCtx:
    def __init__(self, scoped_dsn: str, schema_name: str) -> None:
        self.scoped_dsn = scoped_dsn
        self.schema_name = schema_name


@pytest.fixture
def rbac_pg_schema() -> Iterator[_RbacPgCtx]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for PostgreSQL RBAC tests.")

    target: ValidatedTestTarget = validate_test_database_url(
        raw_test_url,
        raw_app_url=os.getenv("DATABASE_URL", ""),
    )
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine: Engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    previous_overrides = app.dependency_overrides.copy()

    try:
        with admin_engine.connect() as setup_conn:
            schema_name = create_owned_test_schema(
                setup_conn,
                target=target,
                registry=registry,
                run_id=run_id,
            )

        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        schema_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with schema_engine.connect() as mig_conn:
                mig_conn.execute(text(f'SET search_path TO "{schema_name}"'))
                mig_conn.commit()
                cfg = Config(str(_API_DIR / "alembic.ini"))
                cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
                cfg.attributes["skip_logging_config"] = True
                cfg.attributes["connection"] = mig_conn
                cfg.attributes["target_schema"] = schema_name
                cfg.attributes["database_url"] = scoped_dsn
                command.upgrade(cfg, "head")
        finally:
            schema_engine.dispose()

        app.dependency_overrides[get_settings] = lambda: Settings(
            api_env="development",
            database_url=scoped_dsn,
            sales_worker_enabled=False,
        )
        yield _RbacPgCtx(scoped_dsn=scoped_dsn, schema_name=schema_name)
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous_overrides)
        dispose_cached_engines()
        if schema_name is not None and registry.is_owned(run_id, target, schema_name):
            with admin_engine.connect() as cleanup_conn:
                drop_owned_test_schema(
                    cleanup_conn,
                    target=target,
                    registry=registry,
                    run_id=run_id,
                    schema_name=schema_name,
                )
        admin_engine.dispose()


def _login(client: TestClient, username: str, password: str) -> str:
    res = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert res.status_code == 200, res.text
    return str(res.json()["access_token"])


def _seed_active_admin(scoped_dsn: str, username: str = "seed_admin", password: str = "AdminPass#2026!") -> None:
    engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            user, _ = bootstrap_admin_user(
                session,
                username=username,
                password=password,
                display_name="Seed Admin",
            )
            user.must_change_password = False
            session.commit()
    finally:
        engine.dispose()


def test_rbac_user_provisioning_role_matrix_and_secret_hygiene(
    rbac_pg_schema: _RbacPgCtx,
) -> None:
    _seed_active_admin(rbac_pg_schema.scoped_dsn)

    with TestClient(app) as client:
        admin_token = _login(client, "seed_admin", "AdminPass#2026!")
        admin_headers = {"Authorization": f"Bearer {admin_token}"}

        # 1. Create manager, analyst, viewer users via POST /auth/users
        created_ids: dict[str, int] = {}
        temp_pw = "TempMember#2026!"
        for role_name in ("manager", "analyst", "viewer"):
            res = client.post(
                "/api/v1/auth/users",
                headers=admin_headers,
                json={
                    "username": f"mem_{role_name}",
                    "display_name": f"Thành viên {role_name}",
                    "role": role_name,
                    "temporary_password": temp_pw,
                    "location_access_mode": "ALL_LOCATIONS",
                },
            )
            assert res.status_code == 201, res.text
            body = res.json()
            assert body["role"] == role_name
            assert body["is_admin"] is False
            assert body["must_change_password"] is True
            # Never expose password_hash or temporary_password in response
            serialized = json.dumps(body)
            assert "password_hash" not in serialized
            assert temp_pw not in serialized
            assert "$argon2" not in serialized
            created_ids[role_name] = int(body["id"])

        # Duplicate username -> 409 USERNAME_ALREADY_EXISTS
        dup_res = client.post(
            "/api/v1/auth/users",
            headers=admin_headers,
            json={
                "username": "  MEM_MANAGER ",
                "display_name": "Duplicate",
                "role": "viewer",
                "temporary_password": temp_pw,
            },
        )
        assert dup_res.status_code == 409
        assert dup_res.json()["error_code"] == "USERNAME_ALREADY_EXISTS"

        # 2. First login forces password change; once changed, check backend role matrix
        role_tokens: dict[str, str] = {"admin": admin_token}
        for role_name in ("manager", "analyst", "viewer"):
            first_tok = _login(client, f"mem_{role_name}", temp_pw)
            blocked = client.get(
                "/api/v1/dashboard/summary",
                headers={"Authorization": f"Bearer {first_tok}"},
            )
            assert blocked.status_code == 403
            assert blocked.json()["error_code"] == "PASSWORD_CHANGE_REQUIRED"

            cp_res = client.post(
                "/api/v1/auth/change-password",
                headers={"Authorization": f"Bearer {first_tok}"},
                json={"current_password": temp_pw, "new_password": "MemberNew#2026!"},
            )
            assert cp_res.status_code == 200
            role_tokens[role_name] = str(cp_res.json()["access_token"])

        # Manager: allowed GET/POST sales (returns 200 or 422 on invalid sample, NOT 403) & blocked from /auth/users
        mgr_headers = {"Authorization": f"Bearer {role_tokens['manager']}"}
        assert client.get("/api/v1/auth/users", headers=mgr_headers).status_code == 403
        assert (
            client.patch(
                f"/api/v1/auth/users/{created_ids['manager']}",
                headers=mgr_headers,
                json={"role": "admin"},
            ).status_code
            == 403
        )
        assert client.get("/api/v1/sales/orders", headers=mgr_headers).status_code == 200
        # Empty/missing sales preview -> 422 VALIDATION_ERROR (proving RBAC check passed!)
        assert (
            client.post("/api/v1/sales/imports/preview", headers=mgr_headers, json={}).status_code
            == 422
        )

        # Analyst: allowed read sales/ai/lakehouse/dashboard; blocked 403 on sales import & /auth/users
        an_headers = {"Authorization": f"Bearer {role_tokens['analyst']}"}
        assert client.get("/api/v1/sales/orders", headers=an_headers).status_code == 200
        assert client.get("/api/v1/ai/status", headers=an_headers).status_code == 200
        assert (
            client.post(
                "/api/v1/sales/imports/preview",
                headers=an_headers,
                json={"filename": "a.csv", "csv_text": "x"},
            ).status_code
            == 403
        )
        assert client.get("/api/v1/auth/users", headers=an_headers).status_code == 403

        # Viewer: allowed dashboard/analytics/forecast/recommendations & own sessions; blocked 403 on sales/ai/lakehouse/users
        vw_headers = {"Authorization": f"Bearer {role_tokens['viewer']}"}
        assert client.get("/api/v1/dashboard/summary", headers=vw_headers).status_code == 200
        assert client.get("/api/v1/analytics/overview", headers=vw_headers).status_code == 200
        assert client.get("/api/v1/forecast/status", headers=vw_headers).status_code == 200
        assert client.get("/api/v1/recommendations/overview", headers=vw_headers).status_code == 200
        assert client.get("/api/v1/auth/sessions", headers=vw_headers).status_code == 200

        for forbidden_path in (
            "/api/v1/sales/orders",
            "/api/v1/lakehouse/status",
            "/api/v1/ai/status",
            "/api/v1/auth/users",
        ):
            r = client.get(forbidden_path, headers=vw_headers)
            assert r.status_code == 403, f"Expected 403 for viewer on {forbidden_path}, got {r.status_code}"

        # SQL-like wildcard characters in ?q= are parameterized safely
        search_res = client.get("/api/v1/auth/users?q=%25_'--", headers=admin_headers)
        assert search_res.status_code == 200
        assert search_res.json()["total"] == 0


def test_last_admin_invariant_concurrency_and_lock_revokes_all_sessions(
    rbac_pg_schema: _RbacPgCtx,
) -> None:
    _seed_active_admin(rbac_pg_schema.scoped_dsn, username="only_admin")

    with TestClient(app) as client:
        tok_admin1 = _login(client, "only_admin", "AdminPass#2026!")
        hdr_admin1 = {"Authorization": f"Bearer {tok_admin1}"}

        # 1. Find only_admin ID -> attempting to lock or demote last admin fails with 409 LAST_ADMIN_PROTECTED
        users_res = client.get("/api/v1/auth/users?q=only_admin", headers=hdr_admin1)
        assert users_res.status_code == 200
        only_admin_id = int(users_res.json()["items"][0]["id"])

        lock_last = client.patch(
            f"/api/v1/auth/users/{only_admin_id}",
            headers=hdr_admin1,
            json={"is_active": False},
        )
        assert lock_last.status_code == 409
        assert lock_last.json()["error_code"] == "LAST_ADMIN_PROTECTED"

        demote_last = client.patch(
            f"/api/v1/auth/users/{only_admin_id}",
            headers=hdr_admin1,
            json={"role": "manager"},
        )
        assert demote_last.status_code == 409
        assert demote_last.json()["error_code"] == "LAST_ADMIN_PROTECTED"

        # 2. Provision a second admin -> test concurrent demotion race leaves >= 1 active admin
        res_a2 = client.post(
            "/api/v1/auth/users",
            headers=hdr_admin1,
            json={
                "username": "second_admin",
                "display_name": "Second Admin",
                "role": "admin",
                "temporary_password": "SecondAdmin#2026!",
            },
        )
        assert res_a2.status_code == 201
        second_admin_id = int(res_a2.json()["id"])

        # Complete first-login change for second_admin so both are active admins
        a2_init_tok = _login(client, "second_admin", "SecondAdmin#2026!")
        cp2 = client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {a2_init_tok}"},
            json={"current_password": "SecondAdmin#2026!", "new_password": "SecondNewPass#2026!"},
        )
        assert cp2.status_code == 200
        tok_admin2 = str(cp2.json()["access_token"])

        def _demote_target(target_id: int, tok: str) -> int:
            with TestClient(app) as c:
                resp = c.patch(
                    f"/api/v1/auth/users/{target_id}",
                    headers={"Authorization": f"Bearer {tok}"},
                    json={"role": "analyst"},
                )
                return resp.status_code

        with ThreadPoolExecutor(max_workers=2) as pool_exec:
            f1 = pool_exec.submit(_demote_target, only_admin_id, tok_admin2)
            f2 = pool_exec.submit(_demote_target, second_admin_id, tok_admin1)
            statuses = sorted([f1.result(), f2.result()])

        # The loser is refused as the last admin (409), as no longer an admin (403), or because its session was just closed (401)
        assert statuses in ([200, 409], [200, 403], [200, 401])

        # Also test direct concurrent service-layer update_member_user locking (one commits, second hits LastAdminProtectedError)
        from app.core.errors import LastAdminProtectedError
        from app.modules.auth.service import update_member_user

        engine_conc = create_engine(rbac_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine_conc) as s_restore:
                update_member_user(s_restore, target_user_id=only_admin_id, role="admin")
                update_member_user(s_restore, target_user_id=second_admin_id, role="admin")

            def _service_demote(target_id: int) -> str:
                with Session(engine_conc) as s_worker:
                    try:
                        update_member_user(s_worker, target_user_id=target_id, role="analyst")
                        return "OK"
                    except LastAdminProtectedError:
                        return "LAST_ADMIN"

            with ThreadPoolExecutor(max_workers=2) as pool_svc:
                r1 = pool_svc.submit(_service_demote, only_admin_id)
                r2 = pool_svc.submit(_service_demote, second_admin_id)
                outcomes = sorted([r1.result(), r2.result()])
            assert outcomes == ["LAST_ADMIN", "OK"]
        finally:
            engine_conc.dispose()

        # Verify DB still has exactly 1 active admin
        engine = create_engine(rbac_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as session:
                active_admins = session.scalars(
                    select(AuthUser).where(AuthUser.is_active.is_(True), AuthUser.role == "admin")
                ).all()
                assert len(active_admins) == 1
                survivor_is_first = active_admins[0].id == only_admin_id
        finally:
            engine.dispose()

        # A role change signs that admin out, and either one may have been demoted above, so the survivor signs in again
        surviving_tok = (
            _login(client, "only_admin", "AdminPass#2026!")
            if survivor_is_first
            else _login(client, "second_admin", "SecondNewPass#2026!")
        )
        surviving_headers = {"Authorization": f"Bearer {surviving_tok}"}

        # 3. Create normal member, open 2 sessions, test own session revoke + cross-user revoke block + lock user revokes all sessions
        m_res = client.post(
            "/api/v1/auth/users",
            headers=surviving_headers,
            json={
                "username": "session_member",
                "display_name": "Session Member",
                "role": "analyst",
                "temporary_password": "SessionInit#2026!",
            },
        )
        assert m_res.status_code == 201
        member_id = int(m_res.json()["id"])

        m_init = _login(client, "session_member", "SessionInit#2026!")
        m_cp = client.post(
            "/api/v1/auth/change-password",
            headers={"Authorization": f"Bearer {m_init}"},
            json={"current_password": "SessionInit#2026!", "new_password": "SessionFinal#2026!"},
        )
        assert m_cp.status_code == 200
        m_tok1 = str(m_cp.json()["access_token"])
        m_tok2 = _login(client, "session_member", "SessionFinal#2026!")

        sess_list_res = client.get("/api/v1/auth/sessions", headers={"Authorization": f"Bearer {m_tok1}"})
        assert sess_list_res.status_code == 200
        sess_body = sess_list_res.json()
        assert sess_body["total"] == 2
        assert "token_hash" not in json.dumps(sess_body)
        assert m_tok1 not in json.dumps(sess_body)
        assert m_tok2 not in json.dumps(sess_body)

        other_session_id = next(item["session_id"] for item in sess_body["items"] if not item["is_current"])
        current_session_id = next(item["session_id"] for item in sess_body["items"] if item["is_current"])

        # Surviving admin CANNOT revoke member's session via own-session endpoint -> 404
        cross_revoke = client.post(
            f"/api/v1/auth/sessions/{current_session_id}/revoke",
            headers=surviving_headers,
        )
        assert cross_revoke.status_code == 404

        # Member revokes their OTHER session -> m_tok2 becomes 401, m_tok1 remains active
        own_rev = client.post(
            f"/api/v1/auth/sessions/{other_session_id}/revoke",
            headers={"Authorization": f"Bearer {m_tok1}"},
        )
        assert own_rev.status_code == 200
        assert own_rev.json() == {"revoked_count": 1, "revoked_current": False}
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {m_tok2}"}).status_code == 401
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {m_tok1}"}).status_code == 200

        # Admin locks member -> m_tok1 is immediately revoked (revoked_at set in DB & 401 on API)
        lock_res = client.patch(
            f"/api/v1/auth/users/{member_id}",
            headers=surviving_headers,
            json={"is_active": False},
        )
        assert lock_res.status_code == 200
        assert lock_res.json()["is_active"] is False
        assert lock_res.json()["active_sessions_count"] == 0
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {m_tok1}"}).status_code == 401

        engine = create_engine(rbac_pg_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with Session(engine) as session:
                unrevoked = session.scalars(
                    select(AuthSession).where(
                        AuthSession.user_id == member_id,
                        AuthSession.revoked_at.is_(None),
                    )
                ).all()
                assert unrevoked == []
        finally:
            engine.dispose()
