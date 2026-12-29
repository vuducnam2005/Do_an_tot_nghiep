"""Run a Python module or script cleanly with env vars loaded from explicit env file(s).

Security invariants:
- Never passes commands through a shell (`shell=False`) or `eval`/`exec`.
- Never prints environment variable names or values (such as passwords, DSNs, or API keys).
- Supports optional `--base-env-file` (e.g. `.env` as base) + `--env-file` (e.g. `.env.auth.local` winning over `.env`).
- Supports `--override-parent` so deploy launchers can clear stale `GEMINI_*`, `SALES_*`, `ANALYTICS_*` vars
  from parent shells in memory while preserving explicit runtime overrides via `--preserve-parent`.
"""
from __future__ import annotations

import argparse
from collections.abc import Iterable, Mapping
import os
from pathlib import Path
import subprocess
import sys

from dotenv import dotenv_values

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_SCRUB_PARENT_PREFIXES: tuple[str, ...] = ("GEMINI_", "SALES_", "ANALYTICS_")


def _resolve_repo_relative(raw_path: str) -> Path:
    candidate = Path(raw_path.strip())
    return candidate if candidate.is_absolute() else (REPO_ROOT / candidate)


def build_merged_child_env(
    parent_env: Mapping[str, str],
    *,
    env_path: Path,
    base_env_path: Path | None = None,
    override_parent: bool = False,
    preserve_parent_keys: Iterable[str] = (),
    scrub_parent_prefixes: Iterable[str] = DEFAULT_SCRUB_PARENT_PREFIXES,
) -> dict[str, str]:
    """Merge parent env, optional base `.env`, and primary `--env-file` strictly in memory."""
    preserved_names = {k.strip() for k in preserve_parent_keys if k and k.strip()}
    preserved_map = {
        k: parent_env[k]
        for k in preserved_names
        if k in parent_env and parent_env[k] != ""
    }

    merged_dotenv: dict[str, str] = {}
    if (
        base_env_path is not None
        and base_env_path.is_file()
        and base_env_path.resolve() != env_path.resolve()
    ):
        for k, v in dotenv_values(base_env_path, encoding="utf-8").items():
            if v is not None:
                merged_dotenv[k] = v

    for k, v in dotenv_values(env_path, encoding="utf-8").items():
        if v is not None:
            merged_dotenv[k] = v

    child_env = dict(parent_env)
    if override_parent:
        prefixes_upper = tuple(p.upper() for p in scrub_parent_prefixes if p)
        for existing_key in list(child_env.keys()):
            if existing_key in preserved_map:
                continue
            key_upper = existing_key.upper()
            if any(key_upper.startswith(pfx) for pfx in prefixes_upper):
                child_env.pop(existing_key, None)

        for key, value in merged_dotenv.items():
            if key not in preserved_map:
                child_env[key] = value
        child_env.update(preserved_map)
    else:
        for key, value in merged_dotenv.items():
            if not child_env.get(key):
                child_env[key] = value

    return child_env


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python scripts/run-with-env.py",
        description="Nạp biến môi trường từ --env-file (và --base-env-file tùy chọn) rồi thực thi tiến trình con an toàn.",
        allow_abbrev=False,
    )
    parser.add_argument(
        "--env-file",
        required=True,
        help="Đường dẫn tới tệp env ưu tiên (ví dụ: .env.auth.local).",
    )
    parser.add_argument(
        "--base-env-file",
        default="",
        help="Tệp env nền tùy chọn (ví dụ: .env); nếu tồn tại sẽ nạp trước khi --env-file ghi đè.",
    )
    parser.add_argument(
        "--override-parent",
        action="store_true",
        help="Cho phép tệp env ghi đè biến môi trường cũ của tiến trình cha và dọn sạch GEMINI_*/SALES_*/ANALYTICS_* cũ.",
    )
    parser.add_argument(
        "--preserve-parent",
        action="append",
        default=[],
        help="Tên biến từ tiến trình cha cần giữ nguyên khi bật --override-parent (ví dụ: CORS_ORIGINS).",
    )
    parser.add_argument(
        "--cwd",
        default=".",
        help="Thư mục làm việc cho tiến trình con (mặc định: thư mục gốc repo).",
    )
    parser.add_argument(
        "cmd_args",
        nargs=argparse.REMAINDER,
        help="Tham số truyền thẳng cho Python executable (sau `--`).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    env_path = _resolve_repo_relative(args.env_file).resolve()
    if not env_path.is_file():
        print(f"ERROR: Không tìm thấy tệp cấu hình môi trường: {env_path.name}", file=sys.stderr)
        return 1

    base_env_path: Path | None = None
    if args.base_env_file and args.base_env_file.strip():
        candidate_base = _resolve_repo_relative(args.base_env_file).resolve()
        if candidate_base.is_file():
            base_env_path = candidate_base

    work_dir = _resolve_repo_relative(args.cwd).resolve()
    if not work_dir.is_dir():
        print(f"ERROR: Thư mục --cwd không tồn tại: {work_dir}", file=sys.stderr)
        return 1

    cmd_args = list(args.cmd_args)
    if cmd_args and cmd_args[0] == "--":
        cmd_args = cmd_args[1:]
    if not cmd_args:
        parser.error("Cần truyền ít nhất 1 tham số lệnh Python sau `--` (ví dụ: -- -m alembic upgrade head).")

    child_env = build_merged_child_env(
        os.environ,
        env_path=env_path,
        base_env_path=base_env_path,
        override_parent=bool(args.override_parent),
        preserve_parent_keys=args.preserve_parent,
    )

    proc = subprocess.run([sys.executable, *cmd_args], cwd=work_dir, env=child_env, check=False)
    return int(proc.returncode)


if __name__ == "__main__":
    raise SystemExit(main())
