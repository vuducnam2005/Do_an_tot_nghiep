from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import sys

from alembic.config import Config
from dotenv import dotenv_values
import pytest
from sqlalchemy import create_engine as sa_create_engine
from sqlalchemy.engine import URL, make_url

from app.core.config import REPO_ROOT, Settings
from app.db.session import normalize_postgres_dsn, redact_postgres_dsn
from app.modules.auth import cli as auth_cli
from app.modules.auth.service import is_local_dev_target, validate_bootstrap_password
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    UnsafeTestDatabaseError,
    build_schema_scoped_dsn,
    drop_owned_test_schema,
    generate_owned_schema_name,
    validate_test_database_url,
)

_API_DIR = REPO_ROOT / "services" / "api"


class _FakeResult:
    def __init__(self, scalar_val: object) -> None:
        self._val = scalar_val

    def scalar_one(self) -> object:
        return self._val


class _SpyConnection:
    """Fake SQLAlchemy Connection that records any SQL statements without hitting a database."""

    def __init__(self, *, current_db: str) -> None:
        self.current_db = current_db
        self.executed_sql: list[str] = []
        self.committed = False

    def execute(self, statement: object, *_args: object, **_kwargs: object) -> _FakeResult:
        sql_text = str(statement)
        self.executed_sql.append(sql_text)
        if "current_database()" in sql_text:
            return _FakeResult(self.current_db)
        return _FakeResult(None)

    def commit(self) -> None:
        self.committed = True


@pytest.mark.parametrize(
    ("raw_test_url", "raw_app_url"),
    [
        ("", ""),
        ("   ", ""),
        ("sqlite:///tmp/forbidden.db", ""),
        ("mysql://u:p@127.0.0.1:3306/retail_decision_ai_test", ""),
        ("postgresql+psycopg://u:p@127.0.0.1:5433/postgres", ""),
        ("postgresql+psycopg://u:p@127.0.0.1:5433/template0", ""),
        ("postgresql+psycopg://u:p@127.0.0.1:5433/template1", ""),
        ("postgresql+psycopg://u:p@127.0.0.1:5433/retail_decision_ai", ""),
        ("postgresql+psycopg://u:p@127.0.0.1:5433/other_app_db", ""),
        (
            "postgresql+psycopg://u:p@127.0.0.1:5433/shared_test",
            "postgresql+psycopg://u:p@localhost:5433/shared_test",
        ),
        (
            "postgresql+psycopg://u:p@127.0.0.1:5433/retail_decision_ai_test?options=-csearch_path=public",
            "",
        ),
    ],
)
def test_guard_rejects_unsafe_test_database_url_before_sql(
    raw_test_url: str,
    raw_app_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = 0

    def _forbidden_engine(*_args: object, **_kwargs: object) -> object:
        nonlocal calls
        calls += 1
        raise AssertionError("create_engine must never be called for an unsafe test URL")

    monkeypatch.setattr("sqlalchemy.create_engine", _forbidden_engine)
    with pytest.raises(UnsafeTestDatabaseError):
        validate_test_database_url(raw_test_url, raw_app_url=raw_app_url)
    assert calls == 0


def test_guard_rejects_public_or_unowned_schema_cleanup_before_drop() -> None:
    target = validate_test_database_url(
        "postgresql+psycopg://u:p@127.0.0.1:5433/retail_decision_ai_test",
        raw_app_url="postgresql+psycopg://u:p@127.0.0.1:5433/retail_decision_ai",
    )
    registry = OwnedSchemaRegistry()
    run_id = "run_owner_01"
    owned = generate_owned_schema_name()
    registry.register(run_id, target, owned)

    conn = _SpyConnection(current_db="retail_decision_ai_test")
    for unsafe_schema in (
        "public",
        "pg_catalog",
        "auth_test_0123456789abcdef",  # valid format but NOT registered
        "auth_test_abcd; DROP SCHEMA public --",
    ):
        with pytest.raises(UnsafeTestDatabaseError):
            drop_owned_test_schema(
                conn,  # type: ignore[arg-type]
                target=target,
                registry=registry,
                run_id=run_id,
                schema_name=unsafe_schema,
            )
    assert conn.executed_sql == []

    # Different run_id cannot drop schema owned by another run
    with pytest.raises(UnsafeTestDatabaseError):
        drop_owned_test_schema(
            conn,  # type: ignore[arg-type]
            target=target,
            registry=registry,
            run_id="other_run_02",
            schema_name=owned,
        )
    assert conn.executed_sql == []

    # Live connected DB mismatch refuses DROP SCHEMA even for owned schema name
    wrong_db_conn = _SpyConnection(current_db="retail_decision_ai")
    with pytest.raises(UnsafeTestDatabaseError):
        drop_owned_test_schema(
            wrong_db_conn,  # type: ignore[arg-type]
            target=target,
            registry=registry,
            run_id=run_id,
            schema_name=owned,
        )
    assert any("current_database()" in sql for sql in wrong_db_conn.executed_sql)
    assert not any("DROP SCHEMA" in sql for sql in wrong_db_conn.executed_sql)

    # Matching run & DB executes DROP SCHEMA only for owned schema and unregisters it
    drop_owned_test_schema(
        conn,  # type: ignore[arg-type]
        target=target,
        registry=registry,
        run_id=run_id,
        schema_name=owned,
    )
    assert any(sql == f'DROP SCHEMA "{owned}" CASCADE' for sql in conn.executed_sql)
    assert not registry.is_owned(run_id, target, owned)


def test_percent_encoded_and_unicode_credentials_roundtrip_without_leak() -> None:
    special_secret = "P@ss%w:d#1/Unicode_á"
    url_obj = URL.create(
        drivername="postgresql+psycopg",
        username="pg_user",
        password=special_secret,
        host="127.0.0.1",
        port=5433,
        database="retail_decision_ai_test",
    )
    rendered = url_obj.render_as_string(hide_password=False)
    normalized = normalize_postgres_dsn(rendered)
    target = validate_test_database_url(normalized)
    schema = generate_owned_schema_name()
    scoped = build_schema_scoped_dsn(target.dsn, schema)

    parsed_scoped = make_url(scoped)
    assert parsed_scoped.password == special_secret
    assert parsed_scoped.query.get("options") == f"-csearch_path={schema}"

    redacted = redact_postgres_dsn(scoped)
    assert special_secret not in redacted
    assert "%" not in redacted.split("@", 1)[0]

    # Alembic Config.attributes bypasses ConfigParser '%' interpolation cleanly
    cfg = Config(str(_API_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = scoped
    cfg.attributes["target_schema"] = schema
    assert cfg.attributes["database_url"] == scoped

    with pytest.raises(UnsafeTestDatabaseError) as exc_info:
        validate_test_database_url(
            rendered.replace("retail_decision_ai_test", "not_a_test_schema_target")
        )
    assert special_secret not in str(exc_info.value)


def test_bootstrap_local_dev_guard_and_no_bypass(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    local_dsn = "postgresql+psycopg://postgres:secret@127.0.0.1:5433/retail_decision_ai"
    remote_dsn = "postgresql+psycopg://postgres:secret@db.internal:5433/retail_decision_ai"

    assert is_local_dev_target("development", local_dsn) is True
    assert is_local_dev_target("production", local_dsn) is False
    assert is_local_dev_target("development", remote_dsn) is False

    # Local dev permits 8-char bootstrap password for explicit initial setup
    validate_bootstrap_password("local8pw", username="admin", api_env="development", database_url=local_dsn)

    # Non-local / production rejects short, low-variety, or username-containing passwords before DB session
    for weak_pw in ("short123", "onlylowercasewords", "StrongAdminPass#2026"):
        with pytest.raises(ValueError):
            validate_bootstrap_password(
                weak_pw,
                username="admin",
                api_env="production",
                database_url=local_dsn,
            )

    with pytest.raises(ValueError):
        validate_bootstrap_password(
            "local8pw",
            username="admin",
            api_env="development",
            database_url=remote_dsn,
        )

    validate_bootstrap_password(
        "StrongBootstrap#2026",
        username="admin",
        api_env="production",
        database_url=remote_dsn,
    )

    # CLI must block weak bootstrap password in production BEFORE calling session_scope
    db_called = False

    def _forbid_session(*_args: object, **_kwargs: object) -> object:
        nonlocal db_called
        db_called = True
        raise AssertionError("session_scope must not run when bootstrap password guard rejects")

    monkeypatch.setattr("app.modules.auth.cli.session_scope", _forbid_session)
    monkeypatch.setenv("API_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", local_dsn)
    monkeypatch.setenv("AUTH_BOOTSTRAP_PASSWORD", "weak1234")
    exit_code = auth_cli.main(["create-admin", "--username", "admin"])
    captured = capsys.readouterr()
    assert exit_code == 2
    assert db_called is False
    assert "weak1234" not in captured.out
    assert "weak1234" not in captured.err

    # Ensure no bypass flag exists on bootstrap parser
    option_strings = {
        opt
        for action in auth_cli.build_parser()._actions
        for opt in action.option_strings
    }
    assert "--allow-weak" not in option_strings
    assert "--skip-guard" not in option_strings


def test_postgres_integration_suite_fails_loudly_when_test_url_missing() -> None:
    clean_env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"TEST_DATABASE_URL", "DATABASE_URL"}
    }
    clean_env["PYTHONPATH"] = str(_API_DIR)
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "tests/auth/test_postgres_auth_integration.py",
        ],
        cwd=_API_DIR,
        env=clean_env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode != 0
    combined = proc.stdout + "\n" + proc.stderr
    assert "PENDING_USER_ACTION" in combined
    assert "skipped" not in combined.lower()


def _load_configure_auth_db_module() -> object:
    script_path = REPO_ROOT / "scripts" / "configure-auth-db.py"
    spec = importlib.util.spec_from_file_location("configure_auth_db", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_configure_auth_db_rejects_cli_password_non_interactive_and_overwrite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    mod = _load_configure_auth_db_module()

    # 1. Must reject --password via allow_abbrev=False
    with pytest.raises(SystemExit) as exc_info:
        mod.main(["--password", "secret"])  # type: ignore[attr-defined]
    assert exc_info.value.code == 2

    # 2. Missing credential in non-interactive stdin exits 2 cleanly with PENDING_USER_ACTION
    monkeypatch.delenv("PGPASSWORD", raising=False)
    monkeypatch.delenv("PGPASSFILE", raising=False)
    monkeypatch.setattr(mod, "_has_pgpass_file", lambda: False)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    out_file = tmp_path / ".env.auth.local"
    rc_pending = mod.main(["--env-file", str(out_file)])  # type: ignore[attr-defined]
    err_out = capsys.readouterr().err
    assert rc_pending == 2
    assert "PENDING_USER_ACTION" in err_out
    assert not out_file.exists()

    # 3. Special characters in password from env are percent-encoded safely without secret output or overwrite
    special_pw = "P@ss%w:d#1/Localá"
    monkeypatch.setenv("CUSTOM_PG_SECRET", special_pw)
    seen_dsns: list[tuple[str, str]] = []
    monkeypatch.setattr(mod, "_ensure_target_databases", lambda **_kwargs: None)
    monkeypatch.setattr(
        mod,
        "_verify_database_connection",
        lambda dsn, expected_db: seen_dsns.append((dsn, expected_db)),
    )

    rc_ok = mod.main(  # type: ignore[attr-defined]
        [
            "--port",
            "5433",
            "--user",
            "pg_local",
            "--password-env",
            "CUSTOM_PG_SECRET",
            "--env-file",
            str(out_file),
        ]
    )
    captured = capsys.readouterr()
    assert rc_ok == 0
    assert special_pw not in captured.out
    assert special_pw not in captured.err
    parsed_written = dotenv_values(out_file)
    assert set(parsed_written.keys()) == {"DATABASE_URL", "TEST_DATABASE_URL"}
    assert "AUTH_BOOTSTRAP_PASSWORD" not in parsed_written
    app_u = make_url(str(parsed_written["DATABASE_URL"]))
    test_u = make_url(str(parsed_written["TEST_DATABASE_URL"]))
    assert app_u.password == special_pw and app_u.database == "retail_decision_ai"
    assert test_u.password == special_pw and test_u.database == "retail_decision_ai_test"
    assert len(seen_dsns) == 2

    # 4. Must refuse to overwrite an existing file
    rc_exists = mod.main(  # type: ignore[attr-defined]
        [
            "--password-env",
            "CUSTOM_PG_SECRET",
            "--env-file",
            str(out_file),
        ]
    )
    assert rc_exists == 1


def test_check_ps1_gate_blocks_missing_test_database_url_and_missing_env_file() -> None:
    clean_env = {
        k: v
        for k, v in os.environ.items()
        if k not in {"TEST_DATABASE_URL", "DATABASE_URL"}
    }

    proc_no_db = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(REPO_ROOT / "scripts" / "check.ps1"),
        ],
        cwd=REPO_ROOT,
        env=clean_env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc_no_db.returncode != 0
    assert "PENDING_USER_ACTION" in (proc_no_db.stdout + "\n" + proc_no_db.stderr)

    proc_missing_env = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(REPO_ROOT / "scripts" / "check.ps1"),
            "-EnvFile",
            "tmp/does_not_exist_auth_qa10.env",
        ],
        cwd=REPO_ROOT,
        env=clean_env,
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc_missing_env.returncode != 0
    assert "ENV_FILE_NOT_FOUND" in (proc_missing_env.stdout + "\n" + proc_missing_env.stderr)

