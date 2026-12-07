"""Configure local PostgreSQL app/test connections safely into `.env.auth.local`.

Security invariants:
- Never accept a database password via command-line arguments (`allow_abbrev=False`).
- Never guess or reset PostgreSQL passwords, and never use app initial passwords as DB credentials.
- Never print DSNs containing passwords, tokens, or raw secrets to stdout/stderr.
- Never overwrite an existing target env file.
- Separate app database (`retail_decision_ai`) from test database (`retail_decision_ai_test`).
"""
from __future__ import annotations

import argparse
from getpass import getpass
import os
from pathlib import Path
import re
import sys

REPO_ROOT = Path(__file__).resolve().parent.parent
_API_DIR = REPO_ROOT / "services" / "api"
if str(_API_DIR) not in sys.path:
    sys.path.insert(0, str(_API_DIR))

from dotenv import dotenv_values
from sqlalchemy import create_engine, pool, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError

from app.db.session import normalize_postgres_dsn, redact_postgres_dsn

_VALID_DB_NAME_RE = re.compile(r"^[a-z][a-z0-9_]{2,62}$")
_RESERVED_DBS = frozenset({"postgres", "template0", "template1"})


def _validate_db_names(app_db: str, test_db: str) -> tuple[str, str]:
    app_clean = app_db.strip()
    test_clean = test_db.strip()
    if not _VALID_DB_NAME_RE.fullmatch(app_clean) or app_clean in _RESERVED_DBS:
        raise ValueError(
            "Tên app database không hợp lệ (chỉ dùng [a-z0-9_], dài 3-63 ký tự, không dùng DB hệ thống)."
        )
    if (
        not _VALID_DB_NAME_RE.fullmatch(test_clean)
        or test_clean in _RESERVED_DBS
        or not (test_clean.endswith("_test") or test_clean.startswith("test_"))
    ):
        raise ValueError(
            "Tên test database không hợp lệ (phải tách biệt và kết thúc bằng '_test' hoặc bắt đầu bằng 'test_')."
        )
    if app_clean == test_clean:
        raise ValueError("App database và Test database bắt buộc phải khác tên nhau.")
    return app_clean, test_clean


def _has_pgpass_file() -> bool:
    env_passfile = os.getenv("PGPASSFILE", "").strip()
    if env_passfile and Path(env_passfile).is_file():
        return True
    appdata = os.getenv("APPDATA", "").strip()
    if appdata and (Path(appdata) / "postgresql" / "pgpass.conf").is_file():
        return True
    return (Path.home() / ".pgpass").is_file()


def _resolve_db_password(
    *,
    password_env: str,
    user: str,
    host: str,
    port: int,
    allow_prompt: bool,
) -> str | None:
    if password_env:
        val = os.getenv(password_env, "")
        if not val:
            raise PermissionError(
                f"PENDING_USER_ACTION: Biến môi trường '{password_env}' chưa được đặt giá trị."
            )
        return val

    if os.getenv("PGPASSWORD"):
        return os.getenv("PGPASSWORD")

    if _has_pgpass_file():
        return None  # Delegate cleanly to libpq PGPASSFILE / pgpass.conf without touching secret in Python.

    if allow_prompt and sys.stdin.isatty():
        entered = getpass(
            f"Nhập mật khẩu PostgreSQL cho tài khoản DB '{user}' tại {host}:{port}: "
        )
        if not entered:
            raise ValueError("Mật khẩu PostgreSQL không được để trống.")
        return entered

    raise PermissionError("PENDING_USER_ACTION")


def _build_pg_url(*, user: str, password: str | None, host: str, port: int, database: str) -> str:
    return URL.create(
        drivername="postgresql+psycopg",
        username=user.strip(),
        password=password,
        host=host.strip(),
        port=port,
        database=database,
        query={"connect_timeout": "5"},
    ).render_as_string(hide_password=False)


def _ensure_target_databases(
    *,
    maintenance_dsn: str,
    app_db: str,
    test_db: str,
    create_missing: bool,
) -> None:
    engine = create_engine(
        maintenance_dsn,
        poolclass=pool.NullPool,
        isolation_level="AUTOCOMMIT",
        future=True,
    )
    try:
        with engine.connect() as conn:
            current_user = str(conn.execute(text("SELECT current_user")).scalar_one())
            existing = {
                str(r[0]): str(r[1])
                for r in conn.execute(
                    text(
                        "SELECT d.datname, pg_get_userbyid(d.datdba) "
                        "FROM pg_database d WHERE d.datname IN (:app_db, :test_db)"
                    ),
                    {"app_db": app_db, "test_db": test_db},
                )
            }
            for target_db in (app_db, test_db):
                if target_db in existing:
                    continue
                if not create_missing:
                    raise RuntimeError(
                        f"Database '{target_db}' chưa tồn tại (chạy lại với '--create-dbs' hoặc tạo DB rỗng trước)."
                    )
                conn.execute(text(f'CREATE DATABASE "{target_db}"'))
                owner = str(
                    conn.execute(
                        text(
                            "SELECT pg_get_userbyid(datdba) FROM pg_database WHERE datname = :db"
                        ),
                        {"db": target_db},
                    ).scalar_one()
                )
                print(f"CREATED_DB: {target_db} (owner={owner}, verified_by={current_user})")
    finally:
        engine.dispose()


def _verify_database_connection(dsn: str, expected_db: str) -> None:
    engine = create_engine(dsn, poolclass=pool.NullPool, future=True)
    try:
        with engine.connect() as conn:
            actual = str(conn.execute(text("SELECT current_database()")).scalar_one())
            if actual != expected_db:
                raise RuntimeError(
                    f"Kết nối xác minh sai database: kỳ vọng '{expected_db}', nhận '{actual}'."
                )
    finally:
        engine.dispose()


def write_env_auth_local(
    *,
    target_path: Path,
    app_dsn: str,
    test_dsn: str,
) -> None:
    if target_path.exists():
        raise FileExistsError(
            f"Tệp '{target_path}' đã tồn tại. Script không tự ghi đè file cấu hình của người dùng."
        )
    content = (
        "# Local PostgreSQL credentials generated by scripts/configure-auth-db.py\n"
        "# Git-ignored file. NEVER commit this file, NEVER move to apps/web/.env.local,\n"
        "# and NEVER store application bootstrap passwords here.\n"
        f"DATABASE_URL={app_dsn}\n"
        f"TEST_DATABASE_URL={test_dsn}\n"
    )
    target_path.write_text(content, encoding="utf-8")
    try:
        os.chmod(target_path, 0o600)
    except OSError:
        pass


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python scripts/configure-auth-db.py",
        description="Thiết lập kết nối PostgreSQL cục bộ (.env.auth.local) không lưu mật khẩu qua CLI args.",
        allow_abbrev=False,
    )
    parser.add_argument("--host", default="127.0.0.1", help="PostgreSQL host (mặc định: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=5433, help="PostgreSQL port (mặc định: 5433)")
    parser.add_argument("--user", default="postgres", help="PostgreSQL DB user (mặc định: postgres)")
    parser.add_argument(
        "--app-db",
        default="retail_decision_ai",
        help="Tên database ứng dụng (mặc định: retail_decision_ai)",
    )
    parser.add_argument(
        "--test-db",
        default="retail_decision_ai_test",
        help="Tên database kiểm thử tách biệt (mặc định: retail_decision_ai_test)",
    )
    parser.add_argument(
        "--env-file",
        default=".env.auth.local",
        help="Đường dẫn file env ignored sẽ tạo mới (mặc định: .env.auth.local)",
    )
    parser.add_argument(
        "--password-env",
        default="",
        help="Tên biến môi trường chứa mật khẩu DB (tùy chọn; mặc định dùng PGPASSWORD/PGPASSFILE/getpass).",
    )
    parser.add_argument(
        "--create-dbs",
        action="store_true",
        help="Tạo hai database app/test nếu chưa tồn tại (chỉ tạo DB mới, không đổi role/quyền).",
    )
    parser.add_argument(
        "--check-only",
        action="store_true",
        help="Chỉ kiểm tra kết nối/cấu hình mà không ghi file.",
    )
    return parser


def _print_pending_user_action(target_path: Path, args: argparse.Namespace) -> None:
    print(
        "PENDING_USER_ACTION: Chưa có credential PostgreSQL trong môi trường hoặc terminal không tương tác.",
        file=sys.stderr,
    )
    print(
        "Vui lòng mở terminal PowerShell cục bộ của bạn (KHÔNG dán mật khẩu lên chat) và chạy:",
        file=sys.stderr,
    )
    print(
        f"  .\\services\\api\\.venv\\Scripts\\python.exe scripts\\configure-auth-db.py "
        f"--host {args.host} --port {args.port} --user {args.user} --create-dbs",
        file=sys.stderr,
    )
    print(
        f"Hoặc tự tạo tệp ignored '{target_path}' theo mẫu '.env.example' với DATABASE_URL và TEST_DATABASE_URL.",
        file=sys.stderr,
    )


def _check_existing_env_file(target_path: Path) -> int:
    values = dotenv_values(target_path)
    raw_app = (values.get("DATABASE_URL") or "").strip()
    raw_test = (values.get("TEST_DATABASE_URL") or "").strip()
    if not raw_app or not raw_test:
        print(
            f"CONFIG_MISSING: '{target_path}' thiếu DATABASE_URL hoặc TEST_DATABASE_URL.",
            file=sys.stderr,
        )
        return 2
    try:
        app_norm = normalize_postgres_dsn(raw_app)
        test_norm = normalize_postgres_dsn(raw_test)
        app_url = make_url(app_norm)
        test_url = make_url(test_norm)
    except Exception:
        print(
            f"VALIDATION_ERROR: DATABASE_URL hoặc TEST_DATABASE_URL trong '{target_path}' không hợp lệ.",
            file=sys.stderr,
        )
        return 2

    app_db = (app_url.database or "").strip()
    test_db = (test_url.database or "").strip()
    try:
        _validate_db_names(app_db, test_db)
    except ValueError as exc:
        print(f"VALIDATION_ERROR: {exc}", file=sys.stderr)
        return 2

    try:
        _verify_database_connection(app_norm, app_db)
        _verify_database_connection(test_norm, test_db)
    except SQLAlchemyError as exc:
        print(
            f"DB_CONNECTION_ERROR ({redact_postgres_dsn(app_norm)}): {exc.__class__.__name__}",
            file=sys.stderr,
        )
        return 1
    except RuntimeError as exc:
        print(f"DB_SETUP_ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"VERIFIED_APP_DB: {redact_postgres_dsn(app_norm)}")
    print(f"VERIFIED_TEST_DB: {redact_postgres_dsn(test_norm)}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    target_path = Path(args.env_file)
    if not target_path.is_absolute():
        target_path = REPO_ROOT / target_path

    if args.check_only and target_path.is_file() and not args.password_env and not os.getenv("PGPASSWORD"):
        return _check_existing_env_file(target_path)

    try:
        app_db, test_db = _validate_db_names(args.app_db, args.test_db)
    except ValueError as exc:
        print(f"VALIDATION_ERROR: {exc}", file=sys.stderr)
        return 2

    if not args.check_only and target_path.exists():
        print(
            f"EXISTS_ERROR: Tệp '{target_path}' đã tồn tại; từ chối ghi đè cấu hình hiện có.",
            file=sys.stderr,
        )
        return 1

    try:
        password = _resolve_db_password(
            password_env=args.password_env,
            user=args.user,
            host=args.host,
            port=args.port,
            allow_prompt=True,
        )
    except PermissionError:
        _print_pending_user_action(target_path, args)
        return 2
    except ValueError as exc:
        print(f"VALIDATION_ERROR: {exc}", file=sys.stderr)
        return 2

    maintenance_dsn = _build_pg_url(
        user=args.user,
        password=password,
        host=args.host,
        port=args.port,
        database="postgres",
    )
    app_dsn = _build_pg_url(
        user=args.user,
        password=password,
        host=args.host,
        port=args.port,
        database=app_db,
    )
    test_dsn = _build_pg_url(
        user=args.user,
        password=password,
        host=args.host,
        port=args.port,
        database=test_db,
    )

    try:
        _ensure_target_databases(
            maintenance_dsn=maintenance_dsn,
            app_db=app_db,
            test_db=test_db,
            create_missing=args.create_dbs and not args.check_only,
        )
        _verify_database_connection(app_dsn, app_db)
        _verify_database_connection(test_dsn, test_db)
    except SQLAlchemyError as exc:
        print(
            f"DB_CONNECTION_ERROR ({redact_postgres_dsn(app_dsn)}): {exc.__class__.__name__}",
            file=sys.stderr,
        )
        return 1
    except RuntimeError as exc:
        print(f"DB_SETUP_ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"VERIFIED_APP_DB: {redact_postgres_dsn(app_dsn)}")
    print(f"VERIFIED_TEST_DB: {redact_postgres_dsn(test_dsn)}")

    if args.check_only:
        return 0

    try:
        write_env_auth_local(target_path=target_path, app_dsn=app_dsn, test_dsn=test_dsn)
    except FileExistsError as exc:
        print(f"EXISTS_ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"WRITTEN_ENV_FILE: {target_path}")
    print("Tiếp theo:")
    print(f"  1. Kiểm tra: .\\scripts\\check.ps1 -EnvFile {args.env_file}")
    print(
        f"  2. Khởi tạo admin cục bộ tương tác với biến DATABASE_URL từ {args.env_file}, "
        "sau đó chạy: .\\scripts\\dev.ps1 -ApiEnvFile " + str(args.env_file)
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
