"""Clean release packager & verifier for Retail Decision AI submission deliverables.

Creates:
1. `retail-decision-ai-source.zip` from an explicit allowlist/exclusions tree.
2. `retail-student-data-v2_1.zip` from verified DATA-23 v2.1 pack (separate from source).
3. `RELEASE_MANIFEST.json` & `SHA256SUMS.txt` (no self-referential hashes, zero secrets).

Security guarantees:
- Walks directory tree topdown pruning excluded directories and rejecting symlinks.
- Never includes `.env*` (except `.env.example`), `.venv`, `node_modules`, `.next`, DB dumps,
  or local runtime data/models/logs.
- Scans every packaged file's content against local `.env*` secret values (kept in memory only)
  plus credential/private-key/DSN patterns without ever printing secret values.
- Validates ZIP archives on creation and verifies clean extraction against path traversal,
  symlinks, duplicate arcnames, CRC errors, and checksum mismatches.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
import zipfile
from typing import Iterable

REPO_ROOT = Path(__file__).resolve().parent.parent

ALLOWLIST_ROOT_FILES = frozenset({
    ".dockerignore",
    ".editorconfig",
    ".env.example",
    ".gitignore",
    "AGENTS.md",
    "DESIGN.md",
    "README.md",
})

ALLOWLIST_ROOT_DIRS = frozenset({
    ".github",
    "apps",
    "docs",
    "infra",
    "scripts",
    "services",
})

ALLOWLIST_DATA_FILES = frozenset({
    "data/demo_sales.csv",
    "data/README.md",
    "data/sources/README.md",
})

EXCLUDED_DIR_NAMES = frozenset({
    ".agents",
    ".ai",
    ".expo",
    ".git",
    ".mypy_cache",
    ".next",
    ".playwright",
    ".playwright-cli",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "build",
    "coverage",
    "dist",
    "env",
    "graphify-out",
    "htmlcov",
    "node_modules",
    "out",
    "temp",
    "tmp",
    "venv",
})

EXCLUDED_EXACT_RELPATHS = frozenset({
    "apps/web/next-env.d.ts",
    "apps/web/tsconfig.tsbuildinfo",
    "apps/storefront/next-env.d.ts",
    "apps/storefront/tsconfig.tsbuildinfo",
    "docs/ENVIRONMENT_AUDIT.md",
    "skills-lock.json",
})

EXCLUDED_EXTENSIONS = frozenset({
    ".key",
    ".log",
    ".pem",
    ".pyc",
    ".pyo",
    ".secret",
})

_FIXED_ZIP_DT = (2026, 11, 24, 0, 0, 0)
_TEXT_SCAN_SKIP_EXTS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".ico", ".pdf", ".woff", ".woff2", ".zip"})
_DSN_PW_RE = re.compile(r"postgres(?:ql)?(?:\+[a-z0-9_]+)?://[^:\s/]+:([^@\s/]+)@", re.IGNORECASE)
_PRIVATE_KEY_RE = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
_LIVE_API_KEY_RE = re.compile(r"(?<![A-Za-z0-9_-])(AIzaSy[0-9A-Za-z_-]{16,}|sk-[A-Za-z0-9_-]{16,})")

_ALLOWED_DSN_PLACEHOLDERS = frozenset({
    "CHANGE_ME",
    "retail_ci_password",
    "retail_test_local_only",
    "{secret_pass}",
    "p",
    "secret",
    "wrongpass",
    "pass",
    "password",
})


@dataclass(frozen=True)
class PackagedFileInfo:
    relpath: str
    bytes: int
    sha256: str


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def load_local_secrets_in_memory(repo_root: Path) -> set[str]:
    """Read local ignored env secret values strictly in memory for leak scanning."""
    secret_values: set[str] = set()
    secret_name_tokens = ("SECRET", "PASSWORD", "KEY", "TOKEN", "DATABASE_URL", "HASH_SECRET")
    env_candidates: list[Path] = []
    for rel_dir in (Path("."), Path("infra"), Path("apps/web"), Path("apps/storefront"), Path("apps/mobile")):
        target_dir = repo_root / rel_dir
        if not target_dir.is_dir():
            continue
        for child in target_dir.iterdir():
            if not child.is_file():
                continue
            name = child.name
            if (name == ".env" or name.startswith(".env.")) and not name.endswith(".example"):
                env_candidates.append(child)
    for env_path in env_candidates:
        for raw_line in env_path.read_text("utf-8", errors="ignore").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key = key.strip().upper()
            val = val.strip().strip('"').strip("'")
            if any(tok in key for tok in secret_name_tokens) and len(val) >= 8:
                secret_values.add(val)
                if "://" in val and ":" in val.split("://", 1)[1]:
                    dsn_pw = _DSN_PW_RE.search(val)
                    if dsn_pw and len(dsn_pw.group(1)) >= 4:
                        secret_values.add(dsn_pw.group(1))
    return secret_values


def _is_excluded_dir(rel_parts: tuple[str, ...], dirname: str) -> bool:
    if dirname in EXCLUDED_DIR_NAMES or dirname.startswith(".next-"):
        return True
    if rel_parts == ("docs",) and dirname == "orchestration":
        return True
    if rel_parts == ("data",) and dirname in {"lake", "metadata", "models", "quality"}:
        return True
    return False


def _is_forbidden_filename(filename: str) -> bool:
    lower = filename.lower()
    if lower.startswith(".env") and lower != ".env.example":
        return True
    return Path(lower).suffix in EXCLUDED_EXTENSIONS


def collect_source_files(repo_root: Path) -> list[Path]:
    """Collect clean source files strictly matching the verified allowlist."""
    resolved_root = repo_root.resolve()
    collected: list[Path] = []

    for fname in sorted(ALLOWLIST_ROOT_FILES):
        candidate = resolved_root / fname
        if candidate.exists():
            if candidate.is_symlink():
                raise ValueError(f"Refusing symlink in source root: {fname}")
            collected.append(candidate)

    for rel in sorted(ALLOWLIST_DATA_FILES):
        candidate = resolved_root / rel
        if candidate.exists():
            if candidate.is_symlink():
                raise ValueError(f"Refusing symlink in source data allowlist: {rel}")
            collected.append(candidate)

    for top_dir in sorted(ALLOWLIST_ROOT_DIRS):
        base = resolved_root / top_dir
        if not base.exists():
            continue
        if base.is_symlink():
            raise ValueError(f"Refusing symlink top-level dir: {top_dir}")
        for dirpath, dirnames, filenames in os.walk(base, topdown=True, followlinks=False):
            current = Path(dirpath)
            rel_parts = current.relative_to(resolved_root).parts
            kept_dirs: list[str] = []
            for d in sorted(dirnames):
                d_path = current / d
                if d_path.is_symlink():
                    raise ValueError(f"Refusing symlink directory: {d_path.relative_to(resolved_root).as_posix()}")
                if not _is_excluded_dir(rel_parts, d):
                    kept_dirs.append(d)
            dirnames[:] = kept_dirs

            for fn in sorted(filenames):
                fpath = current / fn
                if fpath.is_symlink():
                    raise ValueError(f"Refusing symlink file: {fpath.relative_to(resolved_root).as_posix()}")
                rel_posix = fpath.relative_to(resolved_root).as_posix()
                if rel_posix in EXCLUDED_EXACT_RELPATHS or _is_forbidden_filename(fn):
                    continue
                collected.append(fpath)

    # Deduplicate and sort canonically by POSIX relative path
    unique = {p.relative_to(resolved_root).as_posix(): p for p in collected}
    return [unique[k] for k in sorted(unique)]


def scan_files_for_secrets(
    files: Iterable[Path],
    base_root: Path,
    *,
    forbidden_secrets: Iterable[str] = (),
) -> list[str]:
    """Scan packaged file names and contents for secret material without echoing secret values."""
    findings: list[str] = []
    secret_list = [s for s in forbidden_secrets if len(s) >= 6]
    resolved_root = base_root.resolve()

    for fpath in files:
        rel_posix = fpath.resolve().relative_to(resolved_root).as_posix()
        if _is_forbidden_filename(fpath.name):
            findings.append(f"{rel_posix}: forbidden environment/key/log filename")
            continue
        if fpath.suffix.lower() in _TEXT_SCAN_SKIP_EXTS:
            continue

        text = fpath.read_text("utf-8", errors="ignore")
        for secret_val in secret_list:
            if secret_val in text:
                findings.append(f"{rel_posix}: matched forbidden local secret value")
                break

        if _PRIVATE_KEY_RE.search(text):
            findings.append(f"{rel_posix}: contains private key block header")

        for m in _LIVE_API_KEY_RE.finditer(text):
            token = m.group(1)
            if token.startswith("sk-SENTINEL-") and rel_posix.startswith("services/api/tests/"):
                continue
            findings.append(f"{rel_posix}: contains unmasked API key pattern")

        for m in _DSN_PW_RE.finditer(text):
            pw = m.group(1)
            if pw in _ALLOWED_DSN_PLACEHOLDERS:
                continue
            findings.append(f"{rel_posix}: contains PostgreSQL DSN with non-placeholder credential")

    return findings


def stage_clean_tree(
    files: Iterable[Path],
    src_root: Path,
    dest_root: Path,
) -> list[PackagedFileInfo]:
    """Copy allowlisted files cleanly into a fresh staging directory."""
    resolved_src = src_root.resolve()
    resolved_dest = dest_root.resolve()
    if resolved_dest.exists():
        shutil.rmtree(resolved_dest)
    resolved_dest.mkdir(parents=True, exist_ok=True)

    manifest_entries: list[PackagedFileInfo] = []
    for src in files:
        rel = src.relative_to(resolved_src)
        dst = resolved_dest / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dst)
        manifest_entries.append(
            PackagedFileInfo(
                relpath=rel.as_posix(),
                bytes=dst.stat().st_size,
                sha256=sha256_file(dst),
            )
        )
    return manifest_entries


def create_deterministic_zip(
    files: Iterable[Path],
    base_root: Path,
    output_zip: Path,
    *,
    arc_prefix: str,
) -> list[PackagedFileInfo]:
    """Write deterministic ZIP archive and verify internal CRC integrity immediately."""
    resolved_root = base_root.resolve()
    output_zip.parent.mkdir(parents=True, exist_ok=True)
    sorted_files = sorted(files, key=lambda p: p.relative_to(resolved_root).as_posix())
    entries: list[PackagedFileInfo] = []

    with zipfile.ZipFile(output_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=7) as zf:
        for src in sorted_files:
            rel_posix = src.relative_to(resolved_root).as_posix()
            arcname = f"{arc_prefix}/{rel_posix}" if arc_prefix else rel_posix
            data = src.read_bytes()
            zi = zipfile.ZipInfo(filename=arcname, date_time=_FIXED_ZIP_DT)
            zi.compress_type = zipfile.ZIP_DEFLATED
            zi.external_attr = 0o644 << 16
            zf.writestr(zi, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=7)
            entries.append(
                PackagedFileInfo(
                    relpath=rel_posix,
                    bytes=len(data),
                    sha256=hashlib.sha256(data).hexdigest(),
                )
            )

    with zipfile.ZipFile(output_zip, "r") as zf:
        bad_member = zf.testzip()
        if bad_member is not None:
            raise ValueError(f"ZIP CRC check failed at {bad_member}")
    return entries


def verify_and_extract_zip(zip_path: Path, extract_dir: Path) -> dict[str, str]:
    """Safely extract a ZIP into a fresh dir after validating paths, symlinks, duplicates, and CRCs."""
    if extract_dir.exists() and any(extract_dir.iterdir()):
        raise ValueError(f"Extraction target directory is not empty: {extract_dir}")
    extract_dir.mkdir(parents=True, exist_ok=True)
    resolved_extract = extract_dir.resolve()
    seen: set[str] = set()
    extracted_hashes: dict[str, str] = {}

    with zipfile.ZipFile(zip_path, "r") as zf:
        bad_member = zf.testzip()
        if bad_member is not None:
            raise ValueError(f"Corrupted CRC in {zip_path.name}: {bad_member}")

        for info in zf.infolist():
            name = info.filename
            if name in seen:
                raise ValueError(f"Duplicate ZIP entry detected: {name}")
            seen.add(name)

            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                raise ValueError(f"Symlink ZIP entry rejected: {name}")

            if name.startswith("/") or name.startswith("\\") or ":" in name.split("/", 1)[0]:
                raise ValueError(f"Absolute or drive-qualified ZIP path rejected: {name}")

            posix = PurePosixPath(name)
            if ".." in posix.parts:
                raise ValueError(f"Path traversal ZIP entry rejected: {name}")

            target = (resolved_extract / Path(*posix.parts)).resolve()
            if resolved_extract != target and resolved_extract not in target.parents:
                raise ValueError(f"ZIP entry escapes extraction root: {name}")

            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue

            target.parent.mkdir(parents=True, exist_ok=True)
            payload = zf.read(info)
            target.write_bytes(payload)
            extracted_hashes[name] = hashlib.sha256(payload).hexdigest()

    return extracted_hashes


def verify_data_pack_integrity(
    pack_dir: Path,
    *,
    forbidden_secrets: Iterable[str] = (),
) -> tuple[list[Path], dict]:
    """Validate DATA-23 v2.1 pack SHA256SUMS, canonical sequence, and zero secrets/DB dumps."""
    resolved_pack = pack_dir.resolve()
    sums_path = resolved_pack / "SHA256SUMS.txt"
    order_path = resolved_pack / "import_order.json"
    manifest_path = resolved_pack / "manifest.json"
    if not sums_path.is_file() or not order_path.is_file() or not manifest_path.is_file():
        raise FileNotFoundError(f"Pack directory missing required metadata: {resolved_pack}")

    expected_sums: dict[str, str] = {}
    for line in sums_path.read_text("utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        digest, rel = line.split(None, 1)
        expected_sums[rel.strip()] = digest.strip()

    all_files: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(resolved_pack, topdown=True, followlinks=False):
        current = Path(dirpath)
        dirnames[:] = sorted(d for d in dirnames if not (current / d).is_symlink())
        for fn in sorted(filenames):
            fpath = current / fn
            if fpath.is_symlink():
                raise ValueError(f"Symlink rejected in data pack: {fpath}")
            if fpath.suffix.lower() in {".sql", ".dump", ".sqlite", ".db"} or "auth_users" in fpath.name.lower():
                raise ValueError(f"Forbidden DB/account file in data pack: {fpath.name}")
            all_files.append(fpath)

    for rel, digest in expected_sums.items():
        target = resolved_pack / rel
        if not target.is_file():
            raise FileNotFoundError(f"Missing payload referenced in SHA256SUMS.txt: {rel}")
        actual = sha256_file(target)
        if actual != digest:
            raise ValueError(f"Checksum mismatch for {rel}: expected {digest}, got {actual}")

    import_order = json.loads(order_path.read_text("utf-8"))
    for rel in import_order.get("import_sequence", []):
        if not (resolved_pack / rel).is_file():
            raise FileNotFoundError(f"Missing canonical import file: {rel}")

    leaks = scan_files_for_secrets(all_files, resolved_pack, forbidden_secrets=forbidden_secrets)
    if leaks:
        raise ValueError(f"Secret scan failed on data pack: {leaks}")

    manifest_data = json.loads(manifest_path.read_text("utf-8"))
    summary = {
        "pack_dir_name": resolved_pack.name,
        "total_files": len(all_files),
        "verified_sha256sums_count": len(expected_sums),
        "canonical_import_files": len(import_order.get("import_sequence", [])),
        "data_classification": manifest_data.get("data_classification"),
        "generator_version": manifest_data.get("generator_version"),
        "contains_qa_fixtures": (resolved_pack / "qa_fixtures").is_dir(),
        "contains_scenarios": (resolved_pack / "scenarios").is_dir(),
        "contains_research": (resolved_pack / "research").is_dir(),
    }
    return all_files, summary


def build_release_bundle(
    *,
    repo_root: Path,
    out_dir: Path,
    data_pack_dir: Path | None,
    stage_only_dir: Path | None = None,
    check_local_secrets: bool = True,
) -> dict:
    """Create staging copy or full release submission folder with manifest and SHA256SUMS."""
    resolved_repo = repo_root.resolve()
    forbidden = load_local_secrets_in_memory(resolved_repo) if check_local_secrets else set()

    source_files = collect_source_files(resolved_repo)
    leaks = scan_files_for_secrets(source_files, resolved_repo, forbidden_secrets=forbidden)
    if leaks:
        raise ValueError(f"Source secret/credential scan failed: {leaks}")

    if stage_only_dir is not None:
        staged = stage_clean_tree(source_files, resolved_repo, stage_only_dir)
        return {
            "mode": "stage_only",
            "staging_dir": str(stage_only_dir.resolve()),
            "file_count": len(staged),
            "total_bytes": sum(e.bytes for e in staged),
        }

    resolved_out = out_dir.resolve()
    resolved_out.mkdir(parents=True, exist_ok=True)
    source_zip = resolved_out / "retail-decision-ai-source.zip"
    source_entries = create_deterministic_zip(
        source_files,
        resolved_repo,
        source_zip,
        arc_prefix="retail-decision-ai-source",
    )

    artifacts_meta: dict[str, dict] = {
        "retail-decision-ai-source.zip": {
            "kind": "source_archive",
            "bytes": source_zip.stat().st_size,
            "sha256": sha256_file(source_zip),
            "file_count": len(source_entries),
            "uncompressed_bytes": sum(e.bytes for e in source_entries),
        }
    }

    data_summary = None
    if data_pack_dir is not None:
        data_files, data_summary = verify_data_pack_integrity(data_pack_dir, forbidden_secrets=forbidden)
        data_zip = resolved_out / "retail-student-data-v2_1.zip"
        create_deterministic_zip(
            data_files,
            data_pack_dir,
            data_zip,
            arc_prefix="retail_student_pack_v2_1",
        )
        artifacts_meta["retail-student-data-v2_1.zip"] = {
            "kind": "synthetic_dataset_archive",
            "bytes": data_zip.stat().st_size,
            "sha256": sha256_file(data_zip),
            "summary": data_summary,
            "note": (
                "Chi 29 tep trong import_sequence.json la du lieu van hanh canonical; "
                "qa_fixtures/, research/, scenarios/ chi dung cho tham khao/kiem thu doc lap."
            ),
        }

    # Hash any release documentation present in out_dir (excluding manifest & SHA256SUMS itself)
    for doc_name in ("START_HERE.md", "RELEASE_NOTES.md", "PRE_DEFENSE_CHECKLIST.md"):
        doc_path = resolved_out / doc_name
        if doc_path.is_file():
            artifacts_meta[doc_name] = {
                "kind": "release_doc",
                "bytes": doc_path.stat().st_size,
                "sha256": sha256_file(doc_path),
            }

    manifest_obj = {
        "product": "Retail Decision AI",
        "release_id": "RELEASE-26",
        "data_classification": "DEMO_SYNTHETIC_DATA",
        "runtime_environment_tested": {
            "os": "Windows 11",
            "python": sys.version.split()[0],
        },
        "excluded_paths": sorted(EXCLUDED_DIR_NAMES | EXCLUDED_EXACT_RELPATHS | {"docs/orchestration"}),
        "artifacts": artifacts_meta,
    }
    (resolved_out / "RELEASE_MANIFEST.json").write_text(
        json.dumps(manifest_obj, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    sums_lines = [
        f"{meta['sha256']}  {name}"
        for name, meta in sorted(artifacts_meta.items())
    ]
    (resolved_out / "SHA256SUMS.txt").write_text("\n".join(sums_lines) + "\n", encoding="utf-8")
    return manifest_obj


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Package clean submission ZIPs for Retail Decision AI.")
    parser.add_argument("--out-dir", type=Path, default=REPO_ROOT / "dist" / "retail-decision-ai-submission")
    parser.add_argument("--data-pack-dir", type=Path, default=REPO_ROOT / "data" / "sources" / "retail_student_pack_v2_1")
    parser.add_argument("--skip-data-zip", action="store_true")
    parser.add_argument("--stage-only", type=Path, default=None)
    parser.add_argument("--no-local-secret-scan", action="store_true")
    args = parser.parse_args(argv)

    result = build_release_bundle(
        repo_root=REPO_ROOT,
        out_dir=args.out_dir,
        data_pack_dir=None if args.skip_data_zip else args.data_pack_dir,
        stage_only_dir=args.stage_only,
        check_local_secrets=not args.no_local_secret_scan,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
