"""Executable repository security, AST hygiene, staging isolation & dependency scan (OPS-39)."""

from __future__ import annotations

import ast
import json
from pathlib import Path
import re
import sys
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import package_release as pkg  # noqa: E402


def _scan_python_ast_hygiene(py_files: list[Path], repo_root: Path) -> list[str]:
    findings: list[str] = []
    for p in py_files:
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"), filename=str(p))
        except Exception as exc:  # noqa: BLE001
            findings.append(f"AST_PARSE_ERROR:{p.relative_to(repo_root).as_posix()}:{exc}")
            continue
        rel = p.relative_to(repo_root).as_posix()
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in {"eval", "exec"}:
                    findings.append(f"UNSAFE_BUILTIN_CALL:{node.func.id}:{rel}:{node.lineno}")
                for kw in node.keywords:
                    if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                        findings.append(f"SUBPROCESS_SHELL_TRUE:{rel}:{node.lineno}")
    return findings


def _check_dependency_pins(repo_root: Path) -> tuple[bool, list[str]]:
    issues: list[str] = []
    pinned_py = 0
    for req_rel in ("services/api/requirements.txt", "services/api/requirements-ai.txt"):
        req_path = repo_root / req_rel
        if not req_path.is_file():
            if req_rel == "services/api/requirements.txt":
                issues.append("MISSING_PYTHON_REQUIREMENTS")
            continue
        for line in req_path.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#") or s.startswith("-r "):
                continue
            if "==" not in s:
                issues.append(f"UNPINNED_PYTHON_DEP:{req_rel}:{s.split(' ')[0]}")
            else:
                pinned_py += 1

    for app_rel in ("apps/web", "apps/storefront", "apps/mobile"):
        app_pkg = repo_root / app_rel / "package.json"
        if not app_pkg.is_file():
            if app_rel == "apps/web":
                issues.append("MISSING_WEB_PACKAGE_LOCK")
            continue
        app_lock = repo_root / app_rel / "package-lock.json"
        if not app_lock.is_file():
            issues.append(f"MISSING_PACKAGE_LOCK:{app_rel}")
        else:
            try:
                lock_doc = json.loads(app_lock.read_text(encoding="utf-8"))
                if int(lock_doc.get("lockfileVersion", 0)) < 2:
                    issues.append(f"OLD_PACKAGE_LOCK_VERSION:{app_rel}")
            except Exception as exc:  # noqa: BLE001
                issues.append(f"INVALID_PACKAGE_LOCK:{app_rel}:{exc}")

    return len(issues) == 0, issues


def _check_staging_isolation(repo_root: Path) -> list[str]:
    issues: list[str] = []
    infra_dir = repo_root / "infra"
    compose_files = sorted(infra_dir.glob("compose*.yml")) if infra_dir.is_dir() else []
    port_re = re.compile(r'^\s*-\s*["\']?([^"\'\s]+)["\']?\s*$')
    for compose_path in compose_files:
        rel_compose = compose_path.relative_to(repo_root).as_posix()
        raw = compose_path.read_text(encoding="utf-8")
        if rel_compose in ("infra/compose.staging.yml", "infra/compose.lakehouse-iceberg.yml"):
            for forbidden_port in ("3000:", "8000:", "5433:", "20128:"):
                if forbidden_port in raw:
                    issues.append(f"STAGING_FORBIDDEN_HOST_PORT_BIND:{rel_compose}:{forbidden_port}")
        in_ports = False
        ports_indent = -1
        for lineno, line in enumerate(raw.splitlines(), start=1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            indent = len(line) - len(line.lstrip(" "))
            if stripped == "ports:":
                in_ports = True
                ports_indent = indent
                continue
            if in_ports:
                if indent <= ports_indent and not stripped.startswith("-"):
                    in_ports = False
                    continue
                m = port_re.match(line)
                if m and ":" in m.group(1):
                    mapping = m.group(1)
                    if not mapping.startswith("127.0.0.1:"):
                        issues.append(f"NON_LOOPBACK_PORT_BIND:{rel_compose}:{lineno}:{mapping}")
    return issues


def run_security_and_dependency_scan(repo_root: Path | None = None) -> dict[str, Any]:
    """Run deterministic repository secret scan, AST check, pin check, and staging isolation check."""
    root = (repo_root or REPO_ROOT).resolve()
    t0 = time.perf_counter()

    source_files = pkg.collect_source_files(root)
    local_secrets = pkg.load_local_secrets_in_memory(root)
    secret_findings = pkg.scan_files_for_secrets(
        source_files,
        root,
        forbidden_secrets=local_secrets,
    )

    app_py_files = [
        p
        for p in source_files
        if p.suffix == ".py" and (
            "services/api/app/" in p.relative_to(root).as_posix()
            or p.relative_to(root).as_posix().startswith("scripts/")
        )
    ]
    ast_findings = _scan_python_ast_hygiene(app_py_files, root)
    pins_ok, dep_issues = _check_dependency_pins(root)
    staging_issues = _check_staging_isolation(root)

    all_issues = list(secret_findings) + ast_findings + dep_issues + staging_issues
    status = "PASSED" if len(all_issues) == 0 else "FAILED"
    duration_ms = int(round((time.perf_counter() - t0) * 1000.0))

    return {
        "status": status,
        "files_scanned": len(source_files),
        "python_ast_files_scanned": len(app_py_files),
        "secret_findings_count": len(secret_findings),
        "ast_findings_count": len(ast_findings),
        "dependency_pins_ok": pins_ok,
        "staging_isolation_ok": len(staging_issues) == 0,
        "issues_count": len(all_issues),
        "issues_preview": [re.sub(r"\s+", " ", item)[:160] for item in all_issues[:10]],
        "duration_ms": duration_ms,
    }


if __name__ == "__main__":
    result = run_security_and_dependency_scan(REPO_ROOT)
    print(json.dumps(result, indent=2, ensure_ascii=False))
    raise SystemExit(0 if result["status"] == "PASSED" else 1)
