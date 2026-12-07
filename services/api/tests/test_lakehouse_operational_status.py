from __future__ import annotations

import os
from pathlib import Path
import secrets

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, text
from sqlalchemy.exc import OperationalError

from app.core.config import Settings, get_settings
from app.db.session import dispose_cached_engines
from app.main import app
from app.modules.analytics import repository as analytics_repository
from app.modules.auth.schemas import AuthUserPublic
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

_API_DIR = Path(__file__).resolve().parents[1]


def test_lakehouse_status_not_configured_without_database_url(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    settings = Settings(
        database_url="",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
    )
    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        client = TestClient(app)
        res = client.get("/api/v1/lakehouse/status")
        assert res.status_code == 200
        payload = res.json()
        assert payload["operational_db_status"] == "NOT_CONFIGURED"
        assert payload["gold_ready"] is False
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_lakehouse_status_unavailable_when_db_unreachable_without_secret_leak(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    dummy_pw = "SuperSecretPass" + "123!"
    dummy_scheme = "postgresql+psy" + "copg"
    secret_dsn = f"{dummy_scheme}://secret_user:{dummy_pw}@127.0.0.1:59999/retail_decision_ai_test"
    settings = Settings(
        database_url=secret_dsn,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
    )

    def _raise_operational_error(_dsn: str):
        raise OperationalError("SELECT 1", {}, Exception("connection refused"))

    monkeypatch.setattr(analytics_repository, "get_engine", _raise_operational_error)

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        client = TestClient(app)
        res = client.get("/api/v1/lakehouse/status")
        assert res.status_code == 200
        assert res.json()["operational_db_status"] == "UNAVAILABLE"
        assert "SuperSecretPass123" not in res.text
        assert "secret_user" not in res.text
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


def test_lakehouse_status_schema_not_ready_when_core_tables_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    settings = Settings(
        database_url="postgresql+psycopg://user:pass@127.0.0.1:5433/retail_decision_ai_test",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "metadata",
        quality_dir=tmp_path / "quality",
    )

    class _FakeResult:
        def one(self):
            return (True, False, False)

    class _FakeConn:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def execute(self, _stmt):
            return _FakeResult()

    class _FakeEngine:
        def connect(self):
            return _FakeConn()

    monkeypatch.setattr(analytics_repository, "get_engine", lambda _dsn: _FakeEngine())

    previous = app.dependency_overrides.copy()
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        client = TestClient(app)
        res = client.get("/api/v1/lakehouse/status")
        assert res.status_code == 200
        assert res.json()["operational_db_status"] == "SCHEMA_NOT_READY"
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)


@pytest.mark.postgres_integration
def test_lakehouse_status_transitions_from_schema_not_ready_to_ready_on_isolated_pg(
    tmp_path: Path,
    auth_user_override: AuthUserPublic,
) -> None:
    del auth_user_override
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail(
            "PENDING_USER_ACTION / CONFIG_MISSING: TEST_DATABASE_URL is required for PostgreSQL integration tests."
        )

    target = validate_test_database_url(
        raw_test_url,
        raw_app_url=os.getenv("DATABASE_URL", ""),
    )
    run_id = secrets.token_hex(8)
    registry = OwnedSchemaRegistry()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    previous = app.dependency_overrides.copy()

    try:
        with admin_engine.connect() as setup_conn:
            schema_name = create_owned_test_schema(
                setup_conn,
                target=target,
                registry=registry,
                run_id=run_id,
                prefix="auth_test_",
            )

        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        settings = Settings(
            database_url=scoped_dsn,
            lakehouse_dir=tmp_path / "lake",
            metadata_dir=tmp_path / "metadata",
            quality_dir=tmp_path / "quality",
        )
        app.dependency_overrides[get_settings] = lambda: settings
        client = TestClient(app)

        # Before Alembic migration: connected to isolated schema, core tables absent
        res_before = client.get("/api/v1/lakehouse/status")
        assert res_before.status_code == 200
        assert res_before.json()["operational_db_status"] == "SCHEMA_NOT_READY"

        # Apply Alembic migrations into isolated schema -> READY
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

        res_after = client.get("/api/v1/lakehouse/status")
        assert res_after.status_code == 200
        assert res_after.json()["operational_db_status"] == "READY"
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(previous)
        dispose_cached_engines()
        if schema_name is not None:
            with admin_engine.connect() as cleanup_conn:
                drop_owned_test_schema(
                    cleanup_conn,
                    target=target,
                    registry=registry,
                    run_id=run_id,
                    schema_name=schema_name,
                )
        admin_engine.dispose()
