from __future__ import annotations

import argparse
from getpass import getpass
import os
import sys

from sqlalchemy import inspect

from app.core.config import get_settings
from app.core.errors import AppServiceError
from app.db.session import normalize_postgres_dsn, session_scope
from app.modules.auth.service import bootstrap_admin_user, validate_bootstrap_password

DEFAULT_PASSWORD_ENV = "AUTH_BOOTSTRAP_PASSWORD"


def _resolve_bootstrap_password(password_env: str) -> str:
    from_env = os.getenv(password_env)
    if from_env is not None and len(from_env) > 0:
        return from_env
    if not sys.stdin.isatty():
        raise ValueError(
            f"Thiếu biến môi trường '{password_env}' và terminal không hỗ trợ nhập mật khẩu tương tác."
        )
    first = getpass("Nhập mật khẩu khởi tạo cho tài khoản quản trị: ")
    second = getpass("Xác nhận lại mật khẩu khởi tạo: ")
    if first != second:
        raise ValueError("Mật khẩu xác nhận không khớp.")
    return first


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m app.modules.auth.cli",
        description="CLI quản trị tài khoản ứng dụng PostgreSQL (chạy tường minh sau Alembic migrations).",
        allow_abbrev=False,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    create_admin_parser = subparsers.add_parser(
        "create-admin",
        help="Tạo tài khoản quản trị khởi tạo (idempotent, không ghi đè tài khoản đã tồn tại).",
        allow_abbrev=False,
    )
    create_admin_parser.add_argument(
        "--username",
        required=True,
        help="Tên đăng nhập ứng dụng (ví dụ: admin).",
    )
    create_admin_parser.add_argument(
        "--display-name",
        default="Quản trị viên hệ thống",
        help="Tên hiển thị của tài khoản quản trị.",
    )
    create_admin_parser.add_argument(
        "--password-env",
        default=DEFAULT_PASSWORD_ENV,
        help=f"Tên biến môi trường chứa mật khẩu khởi tạo (mặc định: {DEFAULT_PASSWORD_ENV}).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()

    args = parser.parse_args(argv)
    if args.command != "create-admin":
        parser.print_help()
        return 2

    try:
        raw_password = _resolve_bootstrap_password(args.password_env)
        settings = get_settings()
        normalize_postgres_dsn(settings.database_url)
        validate_bootstrap_password(
            raw_password,
            username=args.username,
            api_env=settings.api_env,
            database_url=settings.database_url,
        )
        with session_scope(settings) as session:
            inspector = inspect(session.get_bind())
            if not inspector.has_table("auth_users"):
                print(
                    "ERROR: Bảng 'auth_users' chưa tồn tại. Hãy chạy 'alembic upgrade head' trước.",
                    file=sys.stderr,
                )
                return 1

            user, outcome = bootstrap_admin_user(
                session,
                username=args.username,
                password=raw_password,
                display_name=args.display_name,
            )
            if outcome == "CREATED":
                print(
                    f"CREATED: username={user.username} is_admin={user.is_admin} "
                    f"is_active={user.is_active} must_change_password={user.must_change_password}"
                )
            else:
                print(
                    f"EXISTS: username={user.username} đã tồn tại — giữ nguyên mật khẩu, trạng thái và quyền hiện có."
                )
            return 0
    except AppServiceError as exc:
        print(f"ERROR [{exc.error_code}]: {exc.message}", file=sys.stderr)
        return 1
    except ValueError as exc:
        print(f"VALIDATION_ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
