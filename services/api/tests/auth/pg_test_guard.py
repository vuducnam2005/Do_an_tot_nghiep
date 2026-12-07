from __future__ import annotations

from dataclasses import dataclass, field
import re
import secrets

from sqlalchemy import Connection, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

from app.core.errors import AuthNotConfiguredError
from app.db.session import normalize_postgres_dsn, redact_postgres_dsn

_FORBIDDEN_DB_NAMES = frozenset(
    {
        "postgres",
        "template0",
        "template1",
        "retail_decision_ai",
    }
)
_VALID_TEST_DB_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{2,62}$")
_VALID_TEST_SCHEMA_RE = re.compile(r"^(auth_test|sales_test)_[0-9a-f]{16}$")
_VALID_OWNED_SCHEMA_RE = re.compile(
    r"^(auth_test|auth_sentinel|sales_test|sales_sentinel)_[0-9a-f]{16}$"
)


class UnsafeTestDatabaseError(RuntimeError):
    """Raised when TEST_DATABASE_URL or a schema operation violates PostgreSQL test isolation."""


@dataclass(frozen=True)
class ValidatedTestTarget:
    """Validated dedicated PostgreSQL test database target (DSN hidden from repr)."""

    dsn: str = field(repr=False)
    host: str
    port: int
    database: str


class OwnedSchemaRegistry:
    """Tracks temporary PostgreSQL schemas created exclusively by the current test run."""

    def __init__(self) -> None:
        self._owned: dict[tuple[str, str, int, str], set[str]] = {}

    @staticmethod
    def _bucket(run_id: str, target: ValidatedTestTarget) -> tuple[str, str, int, str]:
        return (run_id, target.host, target.port, target.database)

    def register(self, run_id: str, target: ValidatedTestTarget, schema_name: str) -> None:
        if not _VALID_OWNED_SCHEMA_RE.fullmatch(schema_name) or schema_name == "public":
            raise UnsafeTestDatabaseError(f"Refusing to register non-owned schema '{schema_name}'.")
        key = self._bucket(run_id, target)
        self._owned.setdefault(key, set()).add(schema_name)

    def is_owned(self, run_id: str, target: ValidatedTestTarget, schema_name: str) -> bool:
        return schema_name in self._owned.get(self._bucket(run_id, target), set())

    def discard(self, run_id: str, target: ValidatedTestTarget, schema_name: str) -> None:
        key = self._bucket(run_id, target)
        bucket = self._owned.get(key)
        if bucket is not None:
            bucket.discard(schema_name)


def _canonical_host(host: str | None) -> str:
    lowered = (host or "").strip("[]").lower()
    if lowered in {"localhost", "::1"}:
        return "127.0.0.1"
    return lowered


def is_allowed_test_db_name(db_name: str) -> bool:
    """Allow only dedicated *_test or test_* database names, never system or app DBs."""
    lowered = db_name.strip().lower()
    if lowered in _FORBIDDEN_DB_NAMES:
        return False
    if not _VALID_TEST_DB_NAME_RE.fullmatch(lowered):
        return False
    return lowered.endswith("_test") or lowered.startswith("test_")


def validate_test_database_url(
    raw_test_url: str,
    *,
    raw_app_url: str = "",
) -> ValidatedTestTarget:
    """Fail-closed validation ensuring TEST_DATABASE_URL targets a dedicated *_test PostgreSQL DB."""
    trimmed = raw_test_url.strip()
    if not trimmed:
        raise UnsafeTestDatabaseError(
            "TEST_DATABASE_URL is empty. Refusing to run PostgreSQL integration tests."
        )

    try:
        normalized = normalize_postgres_dsn(trimmed)
        parsed = make_url(normalized)
    except (AuthNotConfiguredError, ArgumentError):
        raise UnsafeTestDatabaseError(
            f"TEST_DATABASE_URL is invalid or not PostgreSQL ({redact_postgres_dsn(trimmed)})."
        ) from None

    db_name = (parsed.database or "").strip()
    if not is_allowed_test_db_name(db_name):
        raise UnsafeTestDatabaseError(
            f"Refusing TEST_DATABASE_URL database '{db_name}': must be a dedicated *_test or test_* database "
            "(never 'postgres', 'template*', or 'retail_decision_ai')."
        )

    options_val = parsed.query.get("options")
    options_str = " ".join(options_val) if isinstance(options_val, tuple) else str(options_val or "")
    if "search_path" in options_str.lower() or "public" in options_str.lower():
        raise UnsafeTestDatabaseError(
            "Refusing TEST_DATABASE_URL with pre-configured search_path/public options; "
            "isolation harness assigns an owned temporary schema per test."
        )

    test_host = _canonical_host(parsed.host)
    test_port = int(parsed.port or 5432)
    test_db_lower = db_name.lower()

    if raw_app_url.strip():
        try:
            app_norm = normalize_postgres_dsn(raw_app_url.strip())
            app_parsed = make_url(app_norm)
        except (AuthNotConfiguredError, ArgumentError):
            app_parsed = None
        if app_parsed is not None:
            app_identity = (
                _canonical_host(app_parsed.host),
                int(app_parsed.port or 5432),
                (app_parsed.database or "").strip().lower(),
            )
            if app_identity == (test_host, test_port, test_db_lower):
                raise UnsafeTestDatabaseError(
                    "Refusing TEST_DATABASE_URL: points to the same host/port/database as DATABASE_URL."
                )

    return ValidatedTestTarget(
        dsn=normalized,
        host=test_host,
        port=test_port,
        database=db_name,
    )


def generate_owned_schema_name(prefix: str = "auth_test_") -> str:
    """Generate an ephemeral unprivileged test schema identifier."""
    if prefix not in {"auth_test_", "auth_sentinel_", "sales_test_", "sales_sentinel_"}:
        raise UnsafeTestDatabaseError(f"Unsupported test schema prefix '{prefix}'.")
    return f"{prefix}{secrets.token_hex(8)}"


def build_schema_scoped_dsn(
    normalized_dsn: str,
    schema_name: str,
    *,
    allow_sentinel: bool = False,
) -> str:
    """Pin PostgreSQL libpq search_path exclusively to the owned temporary schema (no public fallback)."""
    pattern = _VALID_OWNED_SCHEMA_RE if allow_sentinel else _VALID_TEST_SCHEMA_RE
    if not pattern.fullmatch(schema_name) or schema_name == "public":
        raise UnsafeTestDatabaseError(f"Unsafe schema name '{schema_name}'.")
    try:
        parsed = make_url(normalized_dsn)
    except ArgumentError:
        raise UnsafeTestDatabaseError("Invalid PostgreSQL DSN.") from None
    if not is_allowed_test_db_name(parsed.database or ""):
        raise UnsafeTestDatabaseError("Refusing to scope DSN for non-test database.")
    scoped = parsed.update_query_dict({"options": f"-csearch_path={schema_name}"})
    return scoped.render_as_string(hide_password=False)


def create_owned_test_schema(
    conn: Connection,
    *,
    target: ValidatedTestTarget,
    registry: OwnedSchemaRegistry,
    run_id: str,
    prefix: str = "auth_test_",
) -> str:
    """Verify target database identity, create an owned temp schema, and register ownership."""
    row = conn.execute(text("SELECT current_database(), current_schema()")).one()
    live_db = str(row[0] or "")
    if live_db != target.database or not is_allowed_test_db_name(live_db):
        raise UnsafeTestDatabaseError(
            f"Connected database '{live_db}' does not match validated test target '{target.database}'."
        )

    schema_name = generate_owned_schema_name(prefix=prefix)
    conn.execute(text(f'CREATE SCHEMA "{schema_name}"'))
    conn.execute(text(f'SET search_path TO "{schema_name}"'))
    verified = conn.execute(text("SELECT current_database(), current_schema()")).one()
    if str(verified[0]) != target.database or str(verified[1]) != schema_name or str(verified[1]) == "public":
        conn.rollback()
        raise UnsafeTestDatabaseError("Failed to verify pinned temporary PostgreSQL test schema.")
    conn.commit()
    registry.register(run_id, target, schema_name)
    return schema_name


def drop_owned_test_schema(
    conn: Connection,
    *,
    target: ValidatedTestTarget,
    registry: OwnedSchemaRegistry,
    run_id: str,
    schema_name: str,
) -> None:
    """Drop ONLY a temporary schema verified as owned by this exact test run inside the test DB."""
    if not _VALID_OWNED_SCHEMA_RE.fullmatch(schema_name) or schema_name == "public":
        raise UnsafeTestDatabaseError(f"Refusing to drop unapproved schema '{schema_name}'.")
    if not registry.is_owned(run_id, target, schema_name):
        raise UnsafeTestDatabaseError(
            f"Refusing to drop schema '{schema_name}': not owned by active test run '{run_id}'."
        )
    if not is_allowed_test_db_name(target.database):
        raise UnsafeTestDatabaseError(f"Refusing cleanup in non-test database '{target.database}'.")

    live_db = str(conn.execute(text("SELECT current_database()")).scalar_one() or "")
    if live_db != target.database or not is_allowed_test_db_name(live_db):
        raise UnsafeTestDatabaseError(
            f"Cleanup refused: connected DB '{live_db}' mismatches '{target.database}'."
        )

    conn.execute(text(f'DROP SCHEMA "{schema_name}" CASCADE'))
    conn.commit()
    registry.discard(run_id, target, schema_name)
