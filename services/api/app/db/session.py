from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
import threading
from typing import Annotated

from fastapi import Depends
from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.errors import AppServiceError, AuthNotConfiguredError, DatabaseUnavailableError

_ALLOWED_POSTGRES_SCHEMES = frozenset({"postgresql", "postgres", "postgresql+psycopg"})
_ENGINE_LOCK = threading.Lock()
_ENGINES: dict[str, Engine] = {}


def redact_postgres_dsn(raw_url: str) -> str:
    """Return a password-safe string representation of a PostgreSQL DSN for logs/errors."""
    trimmed = raw_url.strip()
    if not trimmed:
        return "<empty-dsn>"
    try:
        return make_url(trimmed).render_as_string(hide_password=True)
    except ArgumentError:
        return "<redacted-invalid-dsn>"


def normalize_postgres_dsn(raw_url: str) -> str:
    """Validate and normalize DATABASE_URL to postgresql+psycopg:// (fail-closed)."""
    trimmed = raw_url.strip()
    if not trimmed:
        raise AuthNotConfiguredError()

    try:
        parsed = make_url(trimmed)
    except ArgumentError as exc:
        raise AuthNotConfiguredError() from exc

    drivername = parsed.drivername.lower()
    if drivername not in _ALLOWED_POSTGRES_SCHEMES:
        # Reject sqlite:// or any non-PostgreSQL backend rather than falling back.
        raise AuthNotConfiguredError()

    if not parsed.database or not parsed.host:
        raise AuthNotConfiguredError()

    return parsed.set(drivername="postgresql+psycopg").render_as_string(hide_password=False)


def get_engine(raw_url: str) -> Engine:
    """Return a cached SQLAlchemy sync Engine for a validated PostgreSQL DSN."""
    dsn = normalize_postgres_dsn(raw_url)
    with _ENGINE_LOCK:
        engine = _ENGINES.get(dsn)
        if engine is None:
            engine = create_engine(
                dsn,
                pool_pre_ping=True,
                pool_size=25,
                max_overflow=55,
                pool_timeout=20,
                future=True,
            )
            _ENGINES[dsn] = engine
        return engine


def dispose_cached_engines() -> None:
    """Dispose all cached SQLAlchemy engines (intended for test cleanup)."""
    with _ENGINE_LOCK:
        engines = list(_ENGINES.values())
        _ENGINES.clear()
    for engine in engines:
        engine.dispose()
    try:
        from app.modules.tenant.context import clear_verified_table_caches

        clear_verified_table_caches()
    except Exception:
        pass
    try:
        from app.modules.realtime.pulse_engine import clear_realtime_table_cache

        clear_realtime_table_cache()
    except Exception:
        pass


@contextmanager
def session_scope(settings: Settings) -> Iterator[Session]:
    """Provide a request/unit-scoped SQLAlchemy session with safe rollback and error mapping."""
    engine = get_engine(settings.database_url)
    session = Session(engine, expire_on_commit=False)
    try:
        yield session
    except SQLAlchemyError as exc:
        try:
            session.rollback()
        except SQLAlchemyError:
            pass
        orig = getattr(exc, "orig", None)
        sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
        if sqlstate in ("55P03", "40P01", "40001"):
            raise AppServiceError(
                409,
                "CONCURRENT_STOCK_CONFLICT",
                "Sản phẩm đang có nhiều khách đặt mua cùng lúc. Vui lòng làm mới tồn kho và thử lại.",
            ) from exc
        raise DatabaseUnavailableError() from exc
    except Exception:
        try:
            session.rollback()
        except SQLAlchemyError:
            pass
        raise
    finally:
        session.close()


def get_db_session(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Iterator[Session]:
    """FastAPI dependency yielding a synchronous PostgreSQL session per request."""
    with session_scope(settings) as session:
        yield session
