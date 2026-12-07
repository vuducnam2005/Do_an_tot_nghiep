"""Tests for clean release packaging, safe env runner, secret scanning, and ZIP verification."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import zipfile

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import package_release as pkg  # noqa: E402


def test_collect_source_files_excludes_env_build_cache_and_orchestration(tmp_path: Path) -> None:
    (tmp_path / ".env.example").write_text("API_PORT=8000\n", encoding="utf-8")
    (tmp_path / ".env.auth.local").write_text("DATABASE_URL=postgresql://u:p@127.0.0.1/db\n", encoding="utf-8")
    (tmp_path / "README.md").write_text("# App\n", encoding="utf-8")
    (tmp_path / "services/api/app").mkdir(parents=True)
    (tmp_path / "services/api/app/main.py").write_text("app = None\n", encoding="utf-8")
    (tmp_path / "services/api/.venv/Scripts").mkdir(parents=True)
    (tmp_path / "services/api/.venv/Scripts/python.exe").write_bytes(b"exe")
    (tmp_path / "apps/web/src").mkdir(parents=True)
    (tmp_path / "apps/web/src/page.tsx").write_text("export default function P(){}\n", encoding="utf-8")
    (tmp_path / "apps/web/.next").mkdir(parents=True)
    (tmp_path / "apps/web/.next/cache.js").write_text("x", encoding="utf-8")
    (tmp_path / "apps/web/.next-ui07-preview").mkdir(parents=True)
    (tmp_path / "apps/web/.next-ui07-preview/foo").write_text("x", encoding="utf-8")
    (tmp_path / "apps/web/node_modules/pkg").mkdir(parents=True)
    (tmp_path / "apps/web/node_modules/pkg/index.js").write_text("x", encoding="utf-8")
    (tmp_path / "apps/web/tsconfig.tsbuildinfo").write_text("{}", encoding="utf-8")
    (tmp_path / "docs/orchestration/evidence").mkdir(parents=True)
    (tmp_path / "docs/orchestration/evidence/shot.png").write_bytes(b"png")
    (tmp_path / "docs/acceptance").mkdir(parents=True)
    (tmp_path / "docs/acceptance/USER_GUIDE.md").write_text("Guide\n", encoding="utf-8")
    (tmp_path / "data/lake/gold").mkdir(parents=True)
    (tmp_path / "data/lake/gold/part.parquet").write_bytes(b"pq")
    (tmp_path / "data/demo_sales.csv").write_text("a,b\n1,2\n", encoding="utf-8")

    collected = [p.relative_to(tmp_path).as_posix() for p in pkg.collect_source_files(tmp_path)]
    assert ".env.example" in collected
    assert "services/api/app/main.py" in collected
    assert "apps/web/src/page.tsx" in collected
    assert "docs/acceptance/USER_GUIDE.md" in collected
    assert "data/demo_sales.csv" in collected

    assert ".env.auth.local" not in collected
    assert "apps/web/tsconfig.tsbuildinfo" not in collected
    assert all(".venv" not in c and "node_modules" not in c and ".next" not in c for c in collected)
    assert all("orchestration" not in c and "data/lake" not in c for c in collected)


def test_secret_scanner_detects_real_dsn_keys_and_injected_local_secret(tmp_path: Path) -> None:
    good = tmp_path / ".env.example"
    good.write_text("# DATABASE_URL=postgresql+psycopg://postgres:CHANGE_ME@127.0.0.1:5433/app\n", encoding="utf-8")
    fake_real_pw = "VeryReal" + "Pass99"
    bad_dsn = tmp_path / "leaked.py"
    scheme = "postgresql+psycopg"
    bad_dsn.write_text(
        f'DSN = "{scheme}://postgres' + f':{fake_real_pw}@127.0.0.1:5433/db"\n',
        encoding="utf-8",
    )
    fake_tok = "SuperSecret" + "Token88"
    bad_local = tmp_path / "note.md"
    bad_local.write_text(f"do not share {fake_tok}\n", encoding="utf-8")

    findings = pkg.scan_files_for_secrets(
        [good, bad_dsn, bad_local],
        tmp_path,
        forbidden_secrets={fake_tok},
    )
    assert len(findings) == 2
    assert any("leaked.py" in item for item in findings)
    assert any("note.md" in item for item in findings)
    assert all(fake_tok not in item and fake_real_pw not in item for item in findings)


def test_verify_and_extract_zip_rejects_traversal_and_duplicate_entries(tmp_path: Path) -> None:
    bad_zip = tmp_path / "traversal.zip"
    with zipfile.ZipFile(bad_zip, "w") as zf:
        zf.writestr("../escape.txt", b"evil")

    with pytest.raises(ValueError, match="Path traversal"):
        pkg.verify_and_extract_zip(bad_zip, tmp_path / "extract_a")

    dup_zip = tmp_path / "dup.zip"
    with zipfile.ZipFile(dup_zip, "w") as zf:
        zf.writestr("ok.txt", b"1")
        zf.writestr("ok.txt", b"2")

    with pytest.raises(ValueError, match="Duplicate ZIP entry"):
        pkg.verify_and_extract_zip(dup_zip, tmp_path / "extract_b")


def test_run_with_env_loads_dotenv_respects_parent_precedence_and_hides_values(tmp_path: Path) -> None:
    env_file = tmp_path / ".env.test"
    env_file.write_text("SAMPLE_FROM_FILE=from_file_secret\nPARENT_WINS=from_file\n", encoding="utf-8")
    parent_env = os.environ.copy()
    parent_env["PARENT_WINS"] = "from_parent"

    proc = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts/run-with-env.py"),
            "--env-file",
            str(env_file),
            "--cwd",
            str(tmp_path),
            "--",
            "-c",
            "import os; assert os.getenv('SAMPLE_FROM_FILE') == 'from_file_secret'; assert os.getenv('PARENT_WINS') == 'from_parent'; print('ENV_OK')",
        ],
        env=parent_env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0
    assert proc.stdout.strip() == "ENV_OK"
    assert "from_file_secret" not in proc.stderr

    missing = subprocess.run(
        [
            sys.executable,
            str(REPO_ROOT / "scripts/run-with-env.py"),
            "--env-file",
            str(tmp_path / "does_not_exist.env"),
            "--",
            "-c",
            "print(1)",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert missing.returncode == 1
