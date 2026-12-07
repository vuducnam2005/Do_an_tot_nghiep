from __future__ import annotations

import json
import os
import pathlib
import socket
import subprocess
import sys
import tempfile
import time

import httpx
import pytest

from app.core.config import REPO_ROOT


def _clean_gemini_env() -> dict[str, str]:
    return {
        k: v
        for k, v in os.environ.items()
        if "GEMINI" not in k.upper() and "GOOGLE" not in k.upper()
        and k.upper() not in {"DATABASE_URL", "TEST_DATABASE_URL"}
    }


def test_launcher_environment_does_not_inherit_database_credentials(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused/app")
    monkeypatch.setenv("TEST_DATABASE_URL", "postgresql://unused/app_test")
    monkeypatch.setenv("GEMINI_API_KEY", "unused-test-key")
    monkeypatch.setenv("LAUNCHER_TEST_SENTINEL", "preserved")

    env = _clean_gemini_env()

    assert "DATABASE_URL" not in env
    assert "TEST_DATABASE_URL" not in env
    assert "GEMINI_API_KEY" not in env
    assert env["LAUNCHER_TEST_SENTINEL"] == "preserved"


def _find_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _wait_for_json(url: str, timeout_seconds: float = 45.0) -> dict[str, object]:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        try:
            resp = httpx.get(url, timeout=1.5)
            if resp.status_code == 200:
                return resp.json()  # type: ignore[no-any-return]
        except Exception:
            pass
        time.sleep(0.25)
    raise AssertionError(f"Timed out waiting for {url}")


def test_get_settings_does_not_auto_load_dotenv_on_import() -> None:
    with tempfile.TemporaryDirectory(prefix="ai_qa_05_no_autoload_") as tmp_dir:
        tmp = pathlib.Path(tmp_dir)
        (tmp / ".env").write_text(
            "GEMINI_API_KEY=MOCK_FOR_TEST_ONLY_KEY\n"
            "GEMINI_MODEL=should-not-autoload\n"
            "GEMINI_GENERATION_ENABLED=true\n",
            encoding="utf-8",
        )
        env = _clean_gemini_env()
        env["PYTHONPATH"] = str(REPO_ROOT / "services" / "api")
        output = subprocess.check_output(
            [
                sys.executable,
                "-c",
                (
                    "import json; from app.core.config import get_settings; "
                    "s = get_settings(); "
                    "print(json.dumps({'model': s.gemini_model, 'enabled': s.gemini_generation_enabled, 'has_key': bool(s.gemini_api_key)}))"
                ),
            ],
            cwd=tmp,
            env=env,
            text=True,
        ).strip()
        assert output == '{"model": "", "enabled": false, "has_key": false}'


def test_dev_launcher_rejects_missing_explicit_api_env_file() -> None:
    missing_rel = "tmp/ai-qa-05/definitely_missing_env_file.env"
    env = _clean_gemini_env()
    proc = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(REPO_ROOT / "scripts" / "dev.ps1"),
            "-ApiEnvFile",
            missing_rel,
            "-SkipWeb",
        ],
        cwd=REPO_ROOT,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert proc.returncode != 0


def test_web_commands_use_fixed_port_and_launcher_rejects_busy_port() -> None:
    package = json.loads((REPO_ROOT / "apps" / "web" / "package.json").read_text(encoding="utf-8"))
    for command in ("dev", "start"):
        assert package["scripts"][command] == (
            f"next {command} --hostname 127.0.0.1 --port 3000"
        )

    # Use the existing listener, or reserve the canonical port for this test.
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        try:
            listener.bind(("127.0.0.1", 3000))
            listener.listen(1)
        except OSError:
            listener.close()
        with tempfile.TemporaryDirectory(prefix="fixed_web_port_") as tmp_dir:
            env_file = pathlib.Path(tmp_dir) / "safe.env"
            env_file.write_text("GEMINI_GENERATION_ENABLED=false\n", encoding="utf-8")
            proc = subprocess.run(
                [
                    "powershell.exe", "-NoProfile", "-File",
                    str(REPO_ROOT / "scripts" / "dev.ps1"),
                    "-ApiEnvFile", str(env_file),
                    "-ApiPort", str(_find_free_port()),
                ],
                cwd=REPO_ROOT,
                env=_clean_gemini_env(),
                capture_output=True,
                text=True,
                timeout=20,
            )
        assert proc.returncode != 0
        assert "PORT_IN_USE" in proc.stderr
        assert "3000" in proc.stderr
        assert "uvicorn" not in proc.stdout
        assert "Next.js" not in proc.stdout
    finally:
        listener.close()


def test_dev_launcher_loads_unicode_space_env_and_respects_parent_precedence() -> None:
    with tempfile.TemporaryDirectory(prefix="ai qa 05 Tiếng Việt ") as tmp_dir:
        env_file = pathlib.Path(tmp_dir) / "cấu hình mẫu.env"
        env_file.write_text(
            "GEMINI_API_KEY=MOCK_FOR_TEST_ONLY_SENTINEL\n"
            "GEMINI_MODEL=model-from-dotenv\n"
            "GEMINI_GENERATION_ENABLED=true\n",
            encoding="utf-8",
        )

        # Case 1: Unicode/space path with safe generation=false in dotenv
        safe_env_file = pathlib.Path(tmp_dir) / "tệp an toàn.env"
        safe_env_file.write_text(
            "API_ENV=dotenv-staging\n"
            "GEMINI_API_KEY=MOCK_FOR_TEST_ONLY_SENTINEL\n"
            "GEMINI_MODEL=gemini-2.5-flash\n"
            "GEMINI_GENERATION_ENABLED=false\n",
            encoding="utf-8",
        )
        port1 = _find_free_port()
        proc1 = subprocess.Popen(
            [
                "powershell.exe",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(REPO_ROOT / "scripts" / "dev.ps1"),
                "-ApiEnvFile",
                str(safe_env_file),
                "-ApiPort",
                str(port1),
                "-SkipWeb",
            ],
            cwd=REPO_ROOT,
            env=_clean_gemini_env(),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            health1 = _wait_for_json(f"http://127.0.0.1:{port1}/health")
            assert health1["status"] == "ok"
            assert health1["auth_status"] == "IMPLEMENTED"
            assert health1["environment"] == "dotenv-staging"
            unauth_ai = httpx.get(f"http://127.0.0.1:{port1}/api/v1/ai/status", timeout=2.0)
            assert unauth_ai.status_code == 401
            assert unauth_ai.json()["error_code"] == "AUTHENTICATION_REQUIRED"
            forged_ai = httpx.get(
                f"http://127.0.0.1:{port1}/api/v1/ai/status",
                headers={"Authorization": "Bearer forged-token"},
                timeout=2.0,
            )
            assert forged_ai.status_code == 503
            assert forged_ai.json()["error_code"] == "AUTH_NOT_CONFIGURED"
        finally:
            subprocess.run(
                ["taskkill", "/PID", str(proc1.pid), "/T", "/F"],
                capture_output=True,
            )
            proc1.wait(timeout=5)

        # Case 2: Parent process env wins over dotenv (process env > dotenv > defaults)
        port2 = _find_free_port()
        parent_override_env = _clean_gemini_env()
        parent_override_env["API_ENV"] = "parent-override"
        parent_override_env["GEMINI_MODEL"] = "model-from-parent-env"
        parent_override_env["GEMINI_GENERATION_ENABLED"] = "false"

        # Use relative path inside tmp/ai-qa-05 to verify relative resolution against REPO_ROOT
        rel_dir = REPO_ROOT / "tmp" / "ai-qa-05"
        rel_dir.mkdir(parents=True, exist_ok=True)
        rel_env_path = rel_dir / "precedence_check.env"
        rel_env_path.write_text(
            "API_ENV=from-dotenv\n" + env_file.read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        try:
            proc2 = subprocess.Popen(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-ExecutionPolicy",
                    "Bypass",
                    "-File",
                    str(REPO_ROOT / "scripts" / "dev.ps1"),
                    "-ApiEnvFile",
                    "tmp/ai-qa-05/precedence_check.env",
                    "-ApiPort",
                    str(port2),
                    "-SkipWeb",
                ],
                cwd=REPO_ROOT / "apps" / "web",  # Intentionally non-root cwd
                env=parent_override_env,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                health2 = _wait_for_json(f"http://127.0.0.1:{port2}/health")
                # Parent process API_ENV wins over dotenv API_ENV
                assert health2["status"] == "ok"
                assert health2["auth_status"] == "IMPLEMENTED"
                assert health2["environment"] == "parent-override"
            finally:
                subprocess.run(
                    ["taskkill", "/PID", str(proc2.pid), "/T", "/F"],
                    capture_output=True,
                )
                proc2.wait(timeout=5)
        finally:
            rel_env_path.unlink(missing_ok=True)


def test_uvicorn_config_env_file_precedence_parent_wins_dotenv() -> None:
    """Verify exact variable-level precedence: parent process env > dotenv > defaults."""
    with tempfile.TemporaryDirectory(prefix="ai_qa_05_prec_") as tmp_dir:
        env_file = pathlib.Path(tmp_dir) / "sample.env"
        env_file.write_text(
            "GEMINI_API_KEY=FROM_DOTENV_KEY\n"
            "GEMINI_MODEL=from-dotenv-model\n"
            "GEMINI_GENERATION_ENABLED=true\n",
            encoding="utf-8",
        )
        parent_env = _clean_gemini_env()
        parent_env["PYTHONPATH"] = str(REPO_ROOT / "services" / "api")
        parent_env["GEMINI_MODEL"] = "from-parent-model"
        parent_env["GEMINI_GENERATION_ENABLED"] = "false"

        out = subprocess.check_output(
            [
                sys.executable,
                "-c",
                (
                    "import json, sys, uvicorn.config; "
                    "cfg = uvicorn.config.Config('app.main:app', env_file=sys.argv[1]); "
                    "cfg.load(); "
                    "from app.core.config import get_settings; "
                    "s = get_settings(); "
                    "print(json.dumps({'has_dotenv_key': s.gemini_api_key == 'FROM_DOTENV_KEY', 'model': s.gemini_model, 'enabled': s.gemini_generation_enabled}))"
                ),
                str(env_file),
            ],
            cwd=tmp_dir,
            env=parent_env,
            text=True,
        ).strip()
        assert out == '{"has_dotenv_key": true, "model": "from-parent-model", "enabled": false}'


def test_uvicorn_without_env_file_runs_with_process_defaults() -> None:
    port = _find_free_port()
    env = _clean_gemini_env()
    env["PYTHONPATH"] = str(REPO_ROOT / "services" / "api")
    with tempfile.TemporaryDirectory(prefix="ai_qa_05_empty_cwd_") as empty_cwd:
        proc = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "app.main:app",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
            ],
            cwd=empty_cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            health = _wait_for_json(f"http://127.0.0.1:{port}/health")
            assert health["status"] == "ok"
            assert health["auth_status"] == "IMPLEMENTED"
            unauth_ai = httpx.get(f"http://127.0.0.1:{port}/api/v1/ai/status", timeout=2.0)
            assert unauth_ai.status_code == 401
            assert unauth_ai.json()["error_code"] == "AUTHENTICATION_REQUIRED"
        finally:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
            )
            proc.wait(timeout=5)
