from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import timedelta
import os
from pathlib import Path
import secrets
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import Connection, Engine, create_engine, inspect, pool, select, text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import dispose_cached_engines
from app.main import app
from app.modules.auth import cli as auth_cli
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.service import bootstrap_admin_user, utc_now
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    ValidatedTestTarget,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)
from tests.auth.test_auth_contract_and_guards import BUSINESS_ROUTES

# Real PostgreSQL integration tests NEVER silently skip when TEST_DATABASE_URL is missing.
pytestmark = pytest.mark.postgres_integration

_API_DIR = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class IsolatedPgContext:
    scoped_dsn: str
    base_dsn: str
    schema_name: str
    target: ValidatedTestTarget
    registry: OwnedSchemaRegistry
    run_id: str
    admin_engine: Engine


def _alembic_config_for_connection(
    connection: Connection,
    *,
    target_schema: str,
    database_url: str,
) -> Config:
    cfg = Config(str(_API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
    cfg.attributes["skip_logging_config"] = True
    cfg.attributes["connection"] = connection
    cfg.attributes["target_schema"] = target_schema
    cfg.attributes["database_url"] = database_url
    return cfg


@pytest.fixture
def pg_isolated_schema() -> Iterator[IsolatedPgContext]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail(
            "PENDING_USER_ACTION / CONFIG_MISSING: TEST_DATABASE_URL is required for real PostgreSQL "
            "integration tests (separate *_test database required; silent skip and SQLite/in-memory "
            "substitution are prohibited)."
        )

    target = validate_test_database_url(
        raw_test_url,
        raw_app_url=os.getenv("DATABASE_URL", ""),
    )
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)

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
                # Commit session-level SET search_path so Alembic owns the migration transaction cleanly.
                mig_conn.execute(text(f'SET search_path TO "{schema_name}"'))
                mig_conn.commit()
                cfg = _alembic_config_for_connection(
                    mig_conn,
                    target_schema=schema_name,
                    database_url=scoped_dsn,
                )
                command.upgrade(cfg, "head")
        finally:
            schema_engine.dispose()

        app.dependency_overrides[get_settings] = lambda: Settings(
            api_env="development",
            database_url=scoped_dsn,
        )

        yield IsolatedPgContext(
            scoped_dsn=scoped_dsn,
            base_dsn=target.dsn,
            schema_name=schema_name,
            target=target,
            registry=registry,
            run_id=run_id,
            admin_engine=admin_engine,
        )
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


def test_alembic_migration_schema_downgrade_and_upgrade_idempotent(
    pg_isolated_schema: IsolatedPgContext,
) -> None:
    engine = create_engine(pg_isolated_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{pg_isolated_schema.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=pg_isolated_schema.schema_name,
                database_url=pg_isolated_schema.scoped_dsn,
            )
            command.downgrade(cfg, "base")

            inspector_down = inspect(conn)
            assert "auth_users" not in set(
                inspector_down.get_table_names(schema=pg_isolated_schema.schema_name)
            )

            command.upgrade(cfg, "head")
            command.upgrade(cfg, "head")

            inspector_up = inspect(conn)
            tables = set(inspector_up.get_table_names(schema=pg_isolated_schema.schema_name))
            assert {"auth_users", "auth_sessions", "alembic_version"}.issubset(tables)

            session_indexes = {
                idx["name"]
                for idx in inspector_up.get_indexes(
                    "auth_sessions",
                    schema=pg_isolated_schema.schema_name,
                )
            }
            assert "ix_auth_sessions_user_id_revoked_at" in session_indexes
            assert "ix_auth_sessions_expires_at" in session_indexes
    finally:
        engine.dispose()


def test_bootstrap_cli_idempotent_non_escalation_and_concurrency(
    pg_isolated_schema: IsolatedPgContext,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("API_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", pg_isolated_schema.scoped_dsn)
    monkeypatch.setenv("AUTH_BOOTSTRAP_PASSWORD", "BootstrapPass#123")

    assert auth_cli.main(["create-admin", "--username", "test_cli_admin"]) == 0

    engine = create_engine(pg_isolated_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            admin = session.scalar(select(AuthUser).where(AuthUser.username == "test_cli_admin"))
            assert admin is not None
            assert admin.password_hash.startswith("$argon2id$")
            assert admin.is_admin is True
            assert admin.is_active is True
            assert admin.must_change_password is True
            original_hash = admin.password_hash

        # Re-running bootstrap CLI must NOT reset password or flags
        monkeypatch.setenv("AUTH_BOOTSTRAP_PASSWORD", "DifferentPassword#999")
        assert auth_cli.main(["create-admin", "--username", "  TEST_CLI_ADMIN  "]) == 0

        with Session(engine) as session:
            admin_after = session.scalar(
                select(AuthUser).where(AuthUser.username == "test_cli_admin")
            )
            assert admin_after is not None
            assert admin_after.password_hash == original_hash

            # Non-admin existing user must NOT be promoted or re-enabled
            regular = AuthUser(
                username="analyst01",
                display_name="Analyst",
                password_hash=original_hash,
                is_active=False,
                is_admin=False,
                must_change_password=False,
            )
            session.add(regular)
            session.commit()

            _, outcome = bootstrap_admin_user(
                session,
                username="analyst01",
                password="AnotherSecretPassword#1",
            )
            assert outcome == "EXISTS"
            session.refresh(regular)
            assert regular.is_admin is False
            assert regular.is_active is False
            assert regular.password_hash == original_hash

        # Concurrent bootstrap race handling
        def _race_worker() -> str:
            with Session(engine) as s:
                _, res = bootstrap_admin_user(
                    s,
                    username="concurrent_admin",
                    password="ConcurrentSecret#2026",
                )
                return res

        with ThreadPoolExecutor(max_workers=4) as pool_exec:
            outcomes = list(pool_exec.map(lambda _: _race_worker(), range(4)))
        assert outcomes.count("CREATED") == 1
        assert outcomes.count("EXISTS") == 3
    finally:
        engine.dispose()


def test_real_postgres_full_auth_lifecycle_without_auth_overrides(
    pg_isolated_schema: IsolatedPgContext,
) -> None:
    engine = create_engine(pg_isolated_schema.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as session:
            bootstrap_admin_user(
                session,
                username="test_admin",
                password="InitialPass#2026",
                display_name="Test Admin",
            )

        with TestClient(app) as client:
            bad_user = client.post(
                "/api/v1/auth/login",
                json={"username": "no_such_user", "password": "InitialPass#2026"},
            )
            bad_pass = client.post(
                "/api/v1/auth/login",
                json={"username": "test_admin", "password": "WrongPassword!"},
            )
            assert bad_user.status_code == 401
            assert bad_pass.status_code == 401
            assert bad_user.json()["error_code"] == bad_pass.json()["error_code"] == "INVALID_CREDENTIALS"
            assert bad_user.json()["message"] == bad_pass.json()["message"]

            login_res = client.post(
                "/api/v1/auth/login",
                json={"username": " Test_Admin ", "password": "InitialPass#2026"},
            )
            assert login_res.status_code == 200
            login_payload = login_res.json()
            token_1 = login_payload["access_token"]
            assert login_payload["token_type"] == "bearer"
            assert login_payload["user"]["username"] == "test_admin"
            assert login_payload["user"]["must_change_password"] is True

            with Session(engine) as session:
                stored_session = session.scalar(select(AuthSession))
                assert stored_session is not None
                assert stored_session.token_hash != token_1
                assert len(stored_session.token_hash) == 64

            me_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_1}"})
            assert me_res.status_code == 200
            for method, path, body in BUSINESS_ROUTES:
                biz = client.request(
                    method,
                    path,
                    headers={"Authorization": f"Bearer {token_1}"},
                    json=body,
                )
                assert biz.status_code == 403
                assert biz.json()["error_code"] == "PASSWORD_CHANGE_REQUIRED"

            wrong_cp = client.post(
                "/api/v1/auth/change-password",
                headers={"Authorization": f"Bearer {token_1}"},
                json={"current_password": "WrongOldPassword", "new_password": "NewStrongPassword#2026"},
            )
            assert wrong_cp.status_code == 401
            assert wrong_cp.json()["error_code"] == "INVALID_CREDENTIALS"

            cp_res = client.post(
                "/api/v1/auth/change-password",
                headers={"Authorization": f"Bearer {token_1}"},
                json={"current_password": "InitialPass#2026", "new_password": "NewStrongPassword#2026"},
            )
            assert cp_res.status_code == 200
            cp_payload = cp_res.json()
            token_2 = cp_payload["access_token"]
            assert token_2 != token_1
            assert cp_payload["user"]["must_change_password"] is False

            old_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_1}"})
            assert old_me.status_code == 401
            assert old_me.json()["error_code"] == "AUTHENTICATION_REQUIRED"

            qs_res = client.get(f"/api/v1/dashboard/summary?token={token_2}")
            assert qs_res.status_code == 401

            dash_res = client.get(
                "/api/v1/dashboard/summary",
                headers={"Authorization": f"Bearer {token_2}"},
            )
            assert dash_res.status_code == 200

            logout_res = client.post(
                "/api/v1/auth/logout",
                headers={"Authorization": f"Bearer {token_2}"},
            )
            assert logout_res.status_code == 200
            assert logout_res.json() == {"success": True}
            after_logout = client.get(
                "/api/v1/auth/me",
                headers={"Authorization": f"Bearer {token_2}"},
            )
            assert after_logout.status_code == 401

            login2 = client.post(
                "/api/v1/auth/login",
                json={"username": "test_admin", "password": "NewStrongPassword#2026"},
            )
            assert login2.status_code == 200
            token_3 = login2.json()["access_token"]

            with Session(engine) as session:
                sess_row = session.scalar(
                    select(AuthSession).where(AuthSession.revoked_at.is_(None))
                )
                assert sess_row is not None
                sess_row.expires_at = utc_now() - timedelta(minutes=1)
                session.commit()

            expired_res = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_3}"})
            assert expired_res.status_code == 401

            login4 = client.post(
                "/api/v1/auth/login",
                json={"username": "test_admin", "password": "NewStrongPassword#2026"},
            )
            token_4 = login4.json()["access_token"]
            with Session(engine) as session:
                u = session.scalar(select(AuthUser).where(AuthUser.username == "test_admin"))
                assert u is not None
                u.is_active = False
                session.commit()

            deactivated_me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token_4}"})
            assert deactivated_me.status_code == 401
            deactivated_login = client.post(
                "/api/v1/auth/login",
                json={"username": "test_admin", "password": "NewStrongPassword#2026"},
            )
            assert deactivated_login.status_code == 401
    finally:
        engine.dispose()


def test_postgres_isolation_sentinel_leaves_public_and_other_schemas_intact() -> None:
    """Verify full isolated test schema create/migrate/downgrade/drop leaves public & unrelated schemas intact."""
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("PENDING_USER_ACTION / CONFIG_MISSING: TEST_DATABASE_URL is required.")

    target = validate_test_database_url(
        raw_test_url,
        raw_app_url=os.getenv("DATABASE_URL", ""),
    )
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    sentinel_schema: str | None = None
    ephemeral_schema: str | None = None

    try:
        with admin_engine.connect() as conn:
            public_tables_before = {
                str(r[0])
                for r in conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public' ORDER BY table_name"
                    )
                )
            }

            sentinel_schema = create_owned_test_schema(
                conn,
                target=target,
                registry=registry,
                run_id=run_id,
                prefix="auth_sentinel_",
            )
            conn.execute(
                text(
                    f'CREATE TABLE "{sentinel_schema}".auth_users '
                    "(id integer PRIMARY KEY, label text NOT NULL)"
                )
            )
            conn.execute(
                text(f'INSERT INTO "{sentinel_schema}".auth_users (id, label) VALUES (1, :lbl)'),
                {"lbl": "preserve-unrelated-user"},
            )
            conn.commit()

            ephemeral_schema = create_owned_test_schema(
                conn,
                target=target,
                registry=registry,
                run_id=run_id,
                prefix="auth_test_",
            )
            created_ephemeral_schema = ephemeral_schema

        scoped_dsn = build_schema_scoped_dsn(target.dsn, ephemeral_schema)
        scoped_engine = create_engine(scoped_dsn, poolclass=pool.NullPool, future=True)
        try:
            with scoped_engine.connect() as sconn:
                sconn.execute(text(f'SET search_path TO "{ephemeral_schema}"'))
                sconn.commit()
                cfg = _alembic_config_for_connection(
                    sconn,
                    target_schema=ephemeral_schema,
                    database_url=scoped_dsn,
                )
                command.upgrade(cfg, "head")
                command.downgrade(cfg, "base")
                command.upgrade(cfg, "head")
        finally:
            scoped_engine.dispose()

        with admin_engine.connect() as conn:
            drop_owned_test_schema(
                conn,
                target=target,
                registry=registry,
                run_id=run_id,
                schema_name=ephemeral_schema,
            )
            ephemeral_schema = None

            public_tables_after = {
                str(r[0])
                for r in conn.execute(
                    text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = 'public' ORDER BY table_name"
                    )
                )
            }
            assert public_tables_after == public_tables_before

            sentinel_label = conn.execute(
                text(f'SELECT label FROM "{sentinel_schema}".auth_users WHERE id = 1')
            ).scalar_one()
            assert sentinel_label == "preserve-unrelated-user"

            ephemeral_exists = conn.execute(
                text("SELECT schema_name FROM information_schema.schemata WHERE schema_name = :s"),
                {"s": created_ephemeral_schema},
            ).first()
            assert ephemeral_exists is None
    finally:
        with admin_engine.connect() as cleanup_conn:
            for leftover in (ephemeral_schema, sentinel_schema):
                if leftover is not None and registry.is_owned(run_id, target, leftover):
                    drop_owned_test_schema(
                        cleanup_conn,
                        target=target,
                        registry=registry,
                        run_id=run_id,
                        schema_name=leftover,
                    )
        admin_engine.dispose()
