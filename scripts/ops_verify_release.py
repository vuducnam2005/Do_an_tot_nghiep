"""Local release clean-copy packaging & extraction reproduction verifier (OPS-39)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import time
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import package_release as pkg  # noqa: E402


def run_release_repro_verification(repo_root: Path | None = None) -> dict[str, Any]:
    """Build a temporary clean source archive in a temp dir, verify extraction, hashes & zero secrets."""
    root = (repo_root or REPO_ROOT).resolve()
    t0 = time.perf_counter()

    source_files = pkg.collect_source_files(root)
    local_secrets = pkg.load_local_secrets_in_memory(root)
    secret_findings = pkg.scan_files_for_secrets(
        source_files,
        root,
        forbidden_secrets=local_secrets,
    )
    if secret_findings:
        return {
            "status": "FAILED",
            "files_packaged": len(source_files),
            "secret_findings_count": len(secret_findings),
            "duration_ms": int(round((time.perf_counter() - t0) * 1000.0)),
        }

    arc_prefix = "retail-decision-ai-source"
    with tempfile.TemporaryDirectory(prefix="ops39_release_repro_") as tmp_str:
        tmp_dir = Path(tmp_str)
        archive_path = tmp_dir / f"{arc_prefix}.zip"
        extract_dir = tmp_dir / "extracted"

        packaged_info = pkg.create_deterministic_zip(
            source_files,
            root,
            archive_path,
            arc_prefix=arc_prefix,
        )
        archive_sha256 = hashlib.sha256(archive_path.read_bytes()).hexdigest()
        pkg.verify_and_extract_zip(archive_path, extract_dir)

        staged_root = extract_dir / arc_prefix
        expected_core = [
            staged_root / ".env.example",
            staged_root / "services" / "api" / "app" / "main.py",
            staged_root / "apps" / "web" / "package.json",
            staged_root / "infra" / "compose.postgres.yml",
            staged_root / "infra" / "compose.staging.yml",
        ]
        missing_core = [str(p.relative_to(staged_root)) for p in expected_core if not p.exists()]
        env_leaks = [
            str(p.relative_to(extract_dir))
            for p in extract_dir.rglob(".env*")
            if p.name != ".env.example"
        ]

        status = "PASSED" if (not missing_core and not env_leaks and len(packaged_info) > 10) else "FAILED"
        return {
            "status": status,
            "files_packaged": len(packaged_info),
            "archive_bytes": archive_path.stat().st_size,
            "archive_sha256": archive_sha256,
            "secret_findings_count": 0,
            "missing_core_paths": missing_core,
            "env_leak_files": env_leaks,
            "duration_ms": int(round((time.perf_counter() - t0) * 1000.0)),
        }


if __name__ == "__main__":
    out = run_release_repro_verification(REPO_ROOT)
    print(json.dumps(out, indent=2, ensure_ascii=False))
    raise SystemExit(0 if out["status"] == "PASSED" else 1)
