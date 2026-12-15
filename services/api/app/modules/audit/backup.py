"""Consistent PostgreSQL + Gold + ML Model backup bundler and isolated restore verifier (AUDIT-67)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import tempfile
from typing import Any

import duckdb
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AuditConflictError, AuditResourceNotFoundError, AuditValidationError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import compute_file_sha256, load_active_gold_snapshot
from app.db.base import Base
from app.db.session import normalize_postgres_dsn
from app.modules.audit.models import (
    BackupRecoveryManifest,
    PrivacyAccessReviewPolicy,
)
from app.modules.audit.redaction import mask_ip_address
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.sources.security import decrypt_source_secret, encrypt_source_secret

_ISOLATED_RESTORE_SCHEMA_RE = re.compile(r"^audit_restore_[0-9a-f]{12,24}$")
_SECRET_LEAK_PATTERNS = (
    re.compile(r"postgres(?:ql)?(?:\+[a-z0-9_]+)?://[^:\s/]+:([^@\s/]+)@", re.IGNORECASE),
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----", re.IGNORECASE),
    re.compile(r"(AIzaSy[0-9A-Za-z_-]{16,}|sk-[A-Za-z0-9_-]{16,}|rdai_live_[0-9a-f]{12,})"),
)
_AUTH_EXCLUDED_FROM_PLAINTEXT = frozenset(
    {
        "auth_users",
        "auth_sessions",
        "alembic_version",
        "identity_recovery_tokens",
        "identity_mfa_credentials",
        "identity_auth_challenges",
        "identity_session_metadata",
        "identity_oidc_providers",
        "identity_sso_links",
        "identity_registration_requests",
        "tenant_user_active_contexts",
        "saas_billing_provider_configs",
        "integration_api_keys",
        "mobile_push_subscriptions",
        "storefront_customer_accounts",
        "storefront_customer_sessions",
        "commerce_pickup_tokens",
    }
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _resolve_backups_root(settings: Settings) -> Path:
    root = (settings.lakehouse_dir.parent / "backups").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _json_encode_val(val: Any) -> Any:
    if isinstance(val, datetime):
        dt = val.astimezone(timezone.utc) if val.tzinfo else val.replace(tzinfo=timezone.utc)
        return {"__type__": "datetime", "v": dt.isoformat()}
    if isinstance(val, date):
        return {"__type__": "date", "v": val.isoformat()}
    if isinstance(val, Decimal):
        return {"__type__": "decimal", "v": str(val)}
    if isinstance(val, bytes):
        raise AuditValidationError("Không hỗ trợ đóng gói trường nhị phân thô vào JSON sao lưu.")
    return val


def _json_decode_val(val: Any) -> Any:
    if isinstance(val, dict) and "__type__" in val:
        t = val["__type__"]
        raw = val["v"]
        if t == "datetime":
            return datetime.fromisoformat(raw)
        if t == "date":
            return date.fromisoformat(raw)
        if t == "decimal":
            return Decimal(raw)
    return val


def _assert_no_secrets_in_text(text_blob: str, *, context_label: str) -> None:
    for pat in _SECRET_LEAK_PATTERNS:
        m = pat.search(text_blob)
        if m:
            if pat is _SECRET_LEAK_PATTERNS[0] and m.group(1) in {
                "CHANGE_ME",
                "retail_ci_password",
                "retail_test_local_only",
                "[REDACTED]",
            }:
                continue
            raise AuditValidationError(
                f"Phát hiện dấu hiệu rò rỉ thông tin nhạy cảm trong {context_label}; đã chặn xuất sao lưu."
            )


def _encrypt_chunked_auth_payload(raw_json: str, *, settings: Settings) -> str:
    """Encrypt auth partition in <=1800-char authenticated CTR-HMAC-SHA256 segments without saving raw secrets."""
    chunks = [raw_json[i : i + 1600] for i in range(0, len(raw_json), 1600)] or [""]
    sealed = [encrypt_source_secret(ch or " ", settings=settings) for ch in chunks]
    return json.dumps({"format": "rdai-auth-enc-v1", "segments": sealed}, ensure_ascii=False)


def _decrypt_chunked_auth_payload(envelope_json: str, *, settings: Settings) -> dict[str, Any]:
    doc = json.loads(envelope_json)
    if doc.get("format") != "rdai-auth-enc-v1" or not isinstance(doc.get("segments"), list):
        raise AuditConflictError(
            "Định dạng phân vùng xác thực mã hóa không hợp lệ.",
            error_code="BACKUP_AUTH_DECRYPT_FAILED",
        )
    parts = [decrypt_source_secret(seg, settings=settings) for seg in doc["segments"]]
    joined = "".join(parts).strip()
    return dict(json.loads(joined))


def _resolve_active_model_artifacts(
    settings: Settings,
    *,
    source_namespace: str,
) -> tuple[str | None, str | None, list[tuple[str, Path]]]:
    models_base = (
        settings.forecast_models_dir.resolve()
        if settings.forecast_models_dir is not None
        else (settings.metadata_dir.parent / "models").resolve()
    )
    ns_dir = (
        (models_base / source_namespace).resolve()
        if source_namespace != "default_retail" and (models_base / source_namespace).is_dir()
        else models_base
    )
    active_file = ns_dir / "active_model.json"
    if not active_file.is_file():
        return None, None, []
    active_sha = compute_file_sha256(active_file)
    try:
        meta = json.loads(active_file.read_text(encoding="utf-8"))
        run_id = str(meta.get("active_model_run_id") or meta.get("run_id") or "")
    except Exception:  # noqa: BLE001
        run_id = ""
    artifacts: list[tuple[str, Path]] = [("active_model.json", active_file)]
    scoped_file = ns_dir / "scoped" / "active_scoped_suite.json"
    if scoped_file.is_file():
        artifacts.append(("scoped/active_scoped_suite.json", scoped_file))
    for sub in ("published_model.joblib", "champion_model.joblib", "detector_reference.json"):
        cand = ns_dir / sub
        if cand.is_file():
            artifacts.append((sub, cand))
    return run_id or None, active_sha, artifacts


def create_consistent_backup_bundle(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_namespace: str,
    bundle_scope: str,
    include_auth_partition: bool,
) -> BackupRecoveryManifest:
    """Create a repeatable-read consistent DB + Gold + ML Model backup bundle with encrypted auth partition."""
    bind = session.get_bind()
    if bind is None:
        raise AuditValidationError("Chưa cấu hình kết nối cơ sở dữ liệu vận hành.")

    now = _utc_now()
    bundle_code = f"bk_{now.strftime('%Y%m%dT%H%M%SZ')}_{secrets.token_hex(3)}"
    backups_root = _resolve_backups_root(settings)
    bundle_dir = (backups_root / source_namespace / bundle_code).resolve()
    bundle_dir.relative_to(backups_root)
    bundle_dir.mkdir(parents=True, exist_ok=True)

    current_schema: str | None = None
    if bind.dialect.name == "postgresql":
        current_schema = str(session.execute(text("SELECT current_schema()")).scalar() or "public")

    insp = inspect(session.connection())
    existing_tables = set(insp.get_table_names(schema=current_schema))

    exported_tables: dict[str, list[dict[str, Any]]] = {}
    table_counts: dict[str, int] = {}
    auth_users_export: list[dict[str, Any]] = []
    auth_sessions_meta_export: list[dict[str, Any]] = []

    # Open dedicated REPEATABLE READ snapshot connection so all tables reflect exact consistent point-in-time.
    with bind.connect() as snap_conn:
        if bind.dialect.name == "postgresql":
            snap_conn.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        try:
            for tbl in Base.metadata.sorted_tables:
                if tbl.name not in existing_tables:
                    continue
                if tbl.name in _AUTH_EXCLUDED_FROM_PLAINTEXT:
                    continue
                live_col_names = {
                    col_info["name"]
                    for col_info in insp.get_columns(tbl.name, schema=current_schema)
                }
                selected_cols = [c for c in tbl.columns if c.name in live_col_names]
                if not selected_cols:
                    continue
                rows = snap_conn.execute(select(*selected_cols)).mappings().all()
                encoded_rows = []
                for r in rows:
                    row_encoded = {col: _json_encode_val(val) for col, val in dict(r).items()}
                    if tbl.name == "data_sources":
                        row_encoded["secret_ciphertext"] = None
                        row_encoded["secret_configured"] = False
                    encoded_rows.append(row_encoded)
                exported_tables[tbl.name] = encoded_rows
                table_counts[tbl.name] = len(encoded_rows)

            if include_auth_partition:
                if "auth_users" in existing_tables:
                    u_tbl = Base.metadata.tables["auth_users"]
                    u_rows = snap_conn.execute(select(u_tbl)).mappings().all()
                    auth_users_export = [
                        {col: _json_encode_val(val) for col, val in dict(r).items()}
                        for r in u_rows
                    ]
                if "auth_sessions" in existing_tables:
                    s_tbl = Base.metadata.tables["auth_sessions"]
                    s_rows = snap_conn.execute(select(s_tbl)).mappings().all()
                    # Never serialize live session token hashes into backups; store scrubbed metadata only.
                    for r in s_rows:
                        row_dict = {col: _json_encode_val(val) for col, val in dict(r).items()}
                        pub = str(row_dict.get("public_id") or secrets.token_hex(8))
                        row_dict["token_hash"] = hashlib.sha256(
                            f"BACKUP_REVOKED_SESSION:{pub}".encode("utf-8")
                        ).hexdigest()
                        row_dict["client_ip"] = mask_ip_address(
                            row_dict.get("client_ip"), mask_enabled=True
                        )
                        auth_sessions_meta_export.append(row_dict)
        finally:
            snap_conn.rollback()

    db_payload = json.dumps(
        {
            "format": "rdai-db-snap-v1",
            "source_namespace": source_namespace,
            "captured_at": now.isoformat(),
            "table_order": list(exported_tables.keys()),
            "table_counts": table_counts,
            "tables": exported_tables,
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    _assert_no_secrets_in_text(db_payload, context_label="business_tables")

    db_gz_path = bundle_dir / "business_tables.json.gz"
    with gzip.open(db_gz_path, "wt", encoding="utf-8") as gz:
        gz.write(db_payload)
    db_dump_sha256 = compute_file_sha256(db_gz_path)

    file_checksums: dict[str, str] = {"business_tables.json.gz": db_dump_sha256}
    total_bytes = db_gz_path.stat().st_size

    auth_policy_note = "Không bao gồm phân vùng tài khoản/phiên trong gói sao lưu."
    if include_auth_partition:
        auth_plain = json.dumps(
            {
                "auth_users_count": len(auth_users_export),
                "auth_sessions_meta_count": len(auth_sessions_meta_export),
                "auth_users": auth_users_export,
                "auth_sessions": auth_sessions_meta_export,
            },
            ensure_ascii=False,
            sort_keys=True,
        )
        auth_enc_text = _encrypt_chunked_auth_payload(auth_plain, settings=settings)
        auth_enc_path = bundle_dir / "auth_partition.enc"
        auth_enc_path.write_text(auth_enc_text, encoding="utf-8")
        file_checksums["auth_partition.enc"] = compute_file_sha256(auth_enc_path)
        total_bytes += auth_enc_path.stat().st_size
        auth_policy_note = (
            "Đã tách riêng và mã hóa CTR-HMAC-SHA256; token phiên được thu hồi trước khi đóng gói."
        )

    # Copy Gold snapshot artifacts read-only
    gold_snapshot_id: str | None = None
    gold_manifest_sha256: str | None = None
    gold_copied_files: list[str] = []
    if bundle_scope in ("FULL_SYSTEM_CONSISTENT", "ANALYTICAL_GOLD_MODELS"):
        paths = PipelinePaths.from_settings(settings)
        if paths.published_gold_manifest_path.is_file():
            snap = load_active_gold_snapshot(paths, verify_checksums=True)
            gold_snapshot_id = snap.manifest.gold_run_id
            gold_dir = bundle_dir / "gold_snapshot"
            gold_dir.mkdir(parents=True, exist_ok=True)
            for label, src_path in (
                ("sales_summary.parquet", snap.summary_parquet),
                ("daily_revenue.parquet", snap.daily_parquet),
                ("product_performance.parquet", snap.product_parquet),
                ("category_performance.parquet", snap.category_parquet),
            ):
                if src_path is not None and src_path.is_file():
                    dst = gold_dir / label
                    shutil.copy2(src_path, dst)
                    rel = f"gold_snapshot/{label}"
                    file_checksums[rel] = compute_file_sha256(dst)
                    total_bytes += dst.stat().st_size
                    gold_copied_files.append(rel)
            dst_m = gold_dir / "published_gold_manifest.json"
            shutil.copy2(paths.published_gold_manifest_path, dst_m)
            gold_manifest_sha256 = compute_file_sha256(dst_m)
            file_checksums["gold_snapshot/published_gold_manifest.json"] = gold_manifest_sha256
            total_bytes += dst_m.stat().st_size

    # Copy active ML model artifacts read-only
    active_model_run_id, active_model_sha256, model_files = _resolve_active_model_artifacts(
        settings, source_namespace=source_namespace
    )
    if bundle_scope in ("FULL_SYSTEM_CONSISTENT", "ANALYTICAL_GOLD_MODELS") and model_files:
        model_dir = bundle_dir / "model_snapshot"
        for rel_name, src_p in model_files:
            dst = model_dir / rel_name
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_p, dst)
            rel_key = f"model_snapshot/{rel_name}"
            file_checksums[rel_key] = compute_file_sha256(dst)
            total_bytes += dst.stat().st_size

    # Copy internal messaging attachments read-only into FULL_SYSTEM_CONSISTENT backups
    msg_copied_count = 0
    if bundle_scope == "FULL_SYSTEM_CONSISTENT" and settings.messaging_storage_dir.is_dir():
        msg_root = settings.messaging_storage_dir.resolve()
        msg_dst_root = bundle_dir / "messaging_attachments"
        for src_file in sorted(msg_root.rglob("*")):
            if not src_file.is_file():
                continue
            rel_sub = src_file.relative_to(msg_root).as_posix()
            dst = msg_dst_root / rel_sub
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_file, dst)
            rel_key = f"messaging_attachments/{rel_sub}"
            file_checksums[rel_key] = compute_file_sha256(dst)
            total_bytes += dst.stat().st_size
            msg_copied_count += 1

    # Copy commerce media, CSKH attachments & user avatars read-only into FULL_SYSTEM_CONSISTENT backups
    commerce_copied_count = 0
    cskh_copied_count = 0
    avatars_copied_count = 0
    if bundle_scope == "FULL_SYSTEM_CONSISTENT":
        for src_root, dst_folder in (
            (settings.commerce_storage_dir, "commerce_media"),
            (settings.cskh_storage_dir, "cskh_attachments"),
            (settings.avatar_storage_dir, "user_avatars"),
        ):
            if not src_root.is_dir():
                continue
            resolved_src = src_root.resolve()
            dst_root = bundle_dir / dst_folder
            for src_file in sorted(resolved_src.rglob("*")):
                if not src_file.is_file():
                    continue
                rel_sub = src_file.relative_to(resolved_src).as_posix()
                dst = dst_root / rel_sub
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_file, dst)
                rel_key = f"{dst_folder}/{rel_sub}"
                file_checksums[rel_key] = compute_file_sha256(dst)
                total_bytes += dst.stat().st_size
                if dst_folder == "commerce_media":
                    commerce_copied_count += 1
                elif dst_folder == "cskh_attachments":
                    cskh_copied_count += 1
                else:
                    avatars_copied_count += 1

    manifest_doc = {
        "bundle_code": bundle_code,
        "source_namespace": source_namespace,
        "bundle_scope": bundle_scope,
        "created_at": now.isoformat(),
        "created_by": current_user.username,
        "db_tables_count": len(table_counts),
        "db_total_rows": sum(table_counts.values()),
        "table_counts": table_counts,
        "auth_partition_included": bool(include_auth_partition),
        "auth_partition_encrypted": bool(include_auth_partition),
        "auth_users_count": len(auth_users_export),
        "gold_snapshot_id": gold_snapshot_id,
        "gold_manifest_sha256": gold_manifest_sha256,
        "gold_copied_files": gold_copied_files,
        "active_model_run_id": active_model_run_id,
        "active_model_sha256": active_model_sha256,
        "messaging_attachments_count": msg_copied_count,
        "commerce_media_count": commerce_copied_count,
        "cskh_attachments_count": cskh_copied_count,
        "user_avatars_count": avatars_copied_count,
        "files": file_checksums,
        "secrets_included": False,
        "env_files_included": False,
    }
    manifest_text = json.dumps(manifest_doc, ensure_ascii=False, indent=2, sort_keys=True)
    _assert_no_secrets_in_text(manifest_text, context_label="manifest.json")

    manifest_path = bundle_dir / "manifest.json"
    manifest_path.write_text(manifest_text, encoding="utf-8")
    manifest_sha256 = compute_file_sha256(manifest_path)

    sums_lines = [f"{digest}  {rel}" for rel, digest in sorted(file_checksums.items())]
    sums_lines.append(f"{manifest_sha256}  manifest.json")
    sums_path = bundle_dir / "SHA256SUMS.txt"
    sums_path.write_text("\n".join(sums_lines) + "\n", encoding="utf-8")

    relpath = os.path.relpath(bundle_dir, settings.lakehouse_dir.parent).replace("\\", "/")
    manifest_row = BackupRecoveryManifest(
        public_id=_gen_id("bkup"),
        source_namespace=source_namespace,
        bundle_code=bundle_code,
        bundle_scope=bundle_scope,
        status="VERIFIED",
        bundle_relpath=relpath,
        manifest_sha256=manifest_sha256,
        db_dump_sha256=db_dump_sha256,
        auth_partition_included=bool(include_auth_partition),
        auth_partition_encrypted=bool(include_auth_partition),
        auth_partition_policy_note=auth_policy_note,
        gold_snapshot_id=gold_snapshot_id,
        gold_manifest_sha256=gold_manifest_sha256,
        active_model_run_id=active_model_run_id,
        active_model_sha256=active_model_sha256,
        db_tables_count=len(table_counts),
        db_total_rows=int(sum(table_counts.values())),
        artifact_bytes=int(total_bytes),
        restore_verification_status="NOT_TESTED",
        restore_report_json="{}",
        created_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(manifest_row)
    record_central_audit_event(
        session,
        source_namespace=source_namespace,
        event_domain="BACKUP_RECOVERY",
        event_action="BACKUP_CREATED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="BACKUP_BUNDLE",
        target_id=bundle_code,
        outcome="SUCCEEDED",
        summary_vi=f"Đã tạo gói sao lưu đồng bộ {bundle_code} ({len(table_counts)} bảng, {manifest_row.db_total_rows} dòng).",
        details={
            "bundle_scope": bundle_scope,
            "auth_partition_included": bool(include_auth_partition),
            "auth_partition_encrypted": bool(include_auth_partition),
            "gold_snapshot_id": gold_snapshot_id,
            "active_model_run_id": active_model_run_id,
        },
        now=now,
    )
    session.commit()
    session.refresh(manifest_row)
    return manifest_row


def run_isolated_restore_verification(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    source_namespace: str,
    backup_public_id: str,
) -> BackupRecoveryManifest:
    """Restore bundle into a strict temporary schema & temp dir, verify counts/checksums/Gold, then clean temp only."""
    row = session.scalar(
        select(BackupRecoveryManifest).where(
            BackupRecoveryManifest.public_id == backup_public_id,
            BackupRecoveryManifest.source_namespace == source_namespace,
        )
    )
    if row is None:
        raise AuditResourceNotFoundError("Không tìm thấy gói sao lưu trong phạm vi hiện tại.")

    base_data_dir = settings.lakehouse_dir.parent.resolve()
    bundle_dir = (base_data_dir / row.bundle_relpath).resolve()
    try:
        bundle_dir.relative_to(_resolve_backups_root(settings))
    except ValueError as exc:
        raise AuditValidationError("Đường dẫn gói sao lưu nằm ngoài vùng cho phép.") from exc

    manifest_path = bundle_dir / "manifest.json"
    if not manifest_path.is_file() or compute_file_sha256(manifest_path) != row.manifest_sha256:
        row.status = "INVALID_CHECKSUM"
        row.restore_verification_status = "FAILED"
        row.restore_tested_at = _utc_now()
        row.restore_report_json = json.dumps(
            {"error": "MANIFEST_SHA256_MISMATCH", "passed": False}, ensure_ascii=False
        )
        record_central_audit_event(
            session,
            source_namespace=source_namespace,
            event_domain="BACKUP_RECOVERY",
            event_action="BACKUP_RESTORE_TESTED",
            severity="HIGH",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="BACKUP_BUNDLE",
            target_id=row.bundle_code,
            outcome="FAILED",
            summary_vi=f"Kiểm thử khôi phục gói {row.bundle_code} thất bại do sai lệch mã kiểm tra manifest.",
            details={"reason": "MANIFEST_SHA256_MISMATCH"},
        )
        session.commit()
        session.refresh(row)
        return row

    manifest_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    files_map: dict[str, str] = dict(manifest_doc.get("files") or {})
    for rel_path, expected_sha in files_map.items():
        candidate = (bundle_dir / rel_path).resolve()
        candidate.relative_to(bundle_dir)
        if not candidate.is_file() or compute_file_sha256(candidate) != expected_sha:
            row.status = "INVALID_CHECKSUM"
            row.restore_verification_status = "FAILED"
            row.restore_tested_at = _utc_now()
            row.restore_report_json = json.dumps(
                {"error": "FILE_SHA256_MISMATCH", "failed_file": rel_path, "passed": False},
                ensure_ascii=False,
            )
            record_central_audit_event(
                session,
                source_namespace=source_namespace,
                event_domain="BACKUP_RECOVERY",
                event_action="BACKUP_RESTORE_TESTED",
                severity="HIGH",
                actor_user_id=current_user.id,
                actor_username=current_user.username,
                actor_role=current_user.role,
                target_type="BACKUP_BUNDLE",
                target_id=row.bundle_code,
                outcome="FAILED",
                summary_vi=f"Kiểm thử khôi phục gói {row.bundle_code} phát hiện hỏng toàn vẹn tệp {rel_path}.",
                details={"failed_file": rel_path},
            )
            session.commit()
            session.refresh(row)
            return row

    with gzip.open(bundle_dir / "business_tables.json.gz", "rt", encoding="utf-8") as gz:
        db_doc = json.loads(gz.read())
    table_order: list[str] = list(db_doc.get("table_order") or [])
    expected_counts: dict[str, int] = dict(db_doc.get("table_counts") or {})
    tables_data: dict[str, list[dict[str, Any]]] = dict(db_doc.get("tables") or {})

    auth_payload: dict[str, Any] = {}
    if row.auth_partition_included:
        auth_payload = _decrypt_chunked_auth_payload(
            (bundle_dir / "auth_partition.enc").read_text(encoding="utf-8"),
            settings=settings,
        )

    # Restore strictly into an isolated PostgreSQL test schema (prefer TEST_DATABASE_URL if set).
    raw_target_dsn = os.getenv("TEST_DATABASE_URL", "").strip() or settings.database_url
    target_url = make_url(normalize_postgres_dsn(raw_target_dsn))
    clean_query = {k: v for k, v in dict(target_url.query).items() if k != "options"}
    target_dsn = target_url.set(query=clean_query).render_as_string(hide_password=False)
    temp_schema = f"audit_restore_{secrets.token_hex(8)}"
    assert _ISOLATED_RESTORE_SCHEMA_RE.fullmatch(temp_schema)

    restore_engine = create_engine(target_dsn, pool_pre_ping=True, future=True)
    restored_counts: dict[str, int] = {}
    gold_duckdb_verified = False
    model_checksums_verified = True
    try:
        with restore_engine.connect() as conn:
            conn.execute(text(f"CREATE SCHEMA {temp_schema}"))
            conn.commit()
            scoped_conn = conn.execution_options(schema_translate_map={None: temp_schema})
            Base.metadata.create_all(bind=scoped_conn)
            scoped_conn.commit()

            # Insert auth_users (either decrypted or scrubbed inactive FK placeholders) before business FKs
            if "auth_users" in Base.metadata.tables:
                u_tbl = Base.metadata.tables["auth_users"]
                if auth_payload.get("auth_users"):
                    u_rows = [
                        {k: _json_decode_val(v) for k, v in r.items()}
                        for r in auth_payload["auth_users"]
                    ]
                    if u_rows:
                        scoped_conn.execute(u_tbl.insert(), u_rows)
                else:
                    # Dynamically discover all ForeignKey("auth_users.id") columns across Base.metadata
                    ref_ids: set[int] = set()
                    fk_cols_by_table: dict[str, list[str]] = {}
                    for tbl in Base.metadata.sorted_tables:
                        if tbl.name == "auth_users":
                            continue
                        cols = [
                            col.name
                            for col in tbl.columns
                            if any(
                                fk.column.table.name == "auth_users" and fk.column.name == "id"
                                for fk in col.foreign_keys
                            )
                        ]
                        if cols:
                            fk_cols_by_table[tbl.name] = cols
                    for tname_key, rows_list in tables_data.items():
                        fk_cols = fk_cols_by_table.get(tname_key, [])
                        if not fk_cols:
                            continue
                        for r in rows_list:
                            for fk_col in fk_cols:
                                val = _json_decode_val(r.get(fk_col))
                                if isinstance(val, int) and val > 0:
                                    ref_ids.add(val)
                    if ref_ids:
                        now_dt = _utc_now()
                        stubs = [
                            {
                                "id": uid,
                                "username": f"restore_stub_{uid}",
                                "display_name": "Tài khoản mô phỏng khôi phục",
                                "password_hash": "!RESTORE_SCRUBBED!",
                                "is_active": False,
                                "is_admin": False,
                                "role": "viewer",
                                "location_access_mode": "SCOPED",
                                "must_change_password": True,
                                "created_at": now_dt,
                                "updated_at": now_dt,
                            }
                            for uid in sorted(ref_ids)
                        ]
                        scoped_conn.execute(u_tbl.insert(), stubs)

            # Insert scrubbed inactive placeholder rows for excluded storefront_customer_accounts FKs
            if "storefront_customer_accounts" in Base.metadata.tables:
                cust_tbl = Base.metadata.tables["storefront_customer_accounts"]
                cust_ref_ids: set[int] = set()
                cust_fk_cols: dict[str, list[str]] = {}
                for tbl in Base.metadata.sorted_tables:
                    if tbl.name == "storefront_customer_accounts":
                        continue
                    cols = [
                        col.name
                        for col in tbl.columns
                        if any(
                            fk.column.table.name == "storefront_customer_accounts" and fk.column.name == "id"
                            for fk in col.foreign_keys
                        )
                    ]
                    if cols:
                        cust_fk_cols[tbl.name] = cols
                for tname_key, rows_list in tables_data.items():
                    fk_cols = cust_fk_cols.get(tname_key, [])
                    if not fk_cols:
                        continue
                    for r in rows_list:
                        for fk_col in fk_cols:
                            val = _json_decode_val(r.get(fk_col))
                            if isinstance(val, int) and val > 0:
                                cust_ref_ids.add(val)
                if cust_ref_ids:
                    now_dt = _utc_now()
                    cust_stubs = [
                        {
                            "id": cid,
                            "public_id": f"cust_rst_{cid}",
                            "source_namespace": source_namespace,
                            "email_normalized": f"restored_stub_{cid}@invalid.local",
                            "full_name": "Tài khoản khách mô phỏng khôi phục",
                            "password_hash": "!RESTORE_SCRUBBED!",
                            "email_verified": False,
                            "phone_verified": False,
                            "status": "DELETED",
                            "created_at": now_dt,
                            "updated_at": now_dt,
                        }
                        for cid in sorted(cust_ref_ids)
                    ]
                    scoped_conn.execute(cust_tbl.insert(), cust_stubs)

            for tname in table_order:
                if tname not in Base.metadata.tables:
                    continue
                t_obj = Base.metadata.tables[tname]
                raw_rows = tables_data.get(tname, [])
                if raw_rows:
                    decoded = [
                        {k: _json_decode_val(v) for k, v in r.items()}
                        for r in raw_rows
                    ]
                    scoped_conn.execute(t_obj.insert(), decoded)
                cnt = int(
                    scoped_conn.execute(text(f'SELECT COUNT(*) FROM "{temp_schema}"."{tname}"')).scalar()
                    or 0
                )
                restored_counts[tname] = cnt

            scoped_conn.commit()
    finally:
        with restore_engine.connect() as cleanup_conn:
            cleanup_conn.execute(text(f"DROP SCHEMA IF EXISTS {temp_schema} CASCADE"))
            cleanup_conn.commit()
        restore_engine.dispose()

    # Verify restored Gold + Model files inside a fresh temporary directory
    with tempfile.TemporaryDirectory(prefix="rdai_restore_test_") as tmp_dir_str:
        tmp_dir = Path(tmp_dir_str)
        if (bundle_dir / "gold_snapshot").is_dir():
            shutil.copytree(bundle_dir / "gold_snapshot", tmp_dir / "gold_snapshot")
            summary_pq = tmp_dir / "gold_snapshot" / "sales_summary.parquet"
            if summary_pq.is_file():
                dconn = duckdb.connect(":memory:")
                try:
                    lit = "'" + summary_pq.as_posix().replace("'", "''") + "'"
                    row_cnt = dconn.execute(f"SELECT COUNT(*) FROM read_parquet({lit})").fetchone()
                    gold_duckdb_verified = row_cnt is not None and int(row_cnt[0]) >= 0
                finally:
                    dconn.close()
        else:
            gold_duckdb_verified = row.gold_snapshot_id is None

        if (bundle_dir / "model_snapshot").is_dir():
            shutil.copytree(bundle_dir / "model_snapshot", tmp_dir / "model_snapshot")
            restored_active = tmp_dir / "model_snapshot" / "active_model.json"
            if row.active_model_sha256 and restored_active.is_file():
                model_checksums_verified = (
                    compute_file_sha256(restored_active) == row.active_model_sha256
                )

        commerce_media_verified = 0
        if (bundle_dir / "commerce_media").is_dir():
            shutil.copytree(bundle_dir / "commerce_media", tmp_dir / "commerce_media")
            commerce_media_verified = sum(
                1 for p in (tmp_dir / "commerce_media").rglob("*") if p.is_file()
            )
        cskh_attachments_verified = 0
        if (bundle_dir / "cskh_attachments").is_dir():
            shutil.copytree(bundle_dir / "cskh_attachments", tmp_dir / "cskh_attachments")
            cskh_attachments_verified = sum(
                1 for p in (tmp_dir / "cskh_attachments").rglob("*") if p.is_file()
            )

    expected_commerce_media = int(manifest_doc.get("commerce_media_count") or 0)
    expected_cskh_attachments = int(manifest_doc.get("cskh_attachments_count") or 0)
    media_counts_ok = (
        commerce_media_verified == expected_commerce_media
        and cskh_attachments_verified == expected_cskh_attachments
    )
    mismatched_tables = [
        t for t, exp in expected_counts.items() if restored_counts.get(t, -1) != exp
    ]
    all_passed = (
        (not mismatched_tables)
        and gold_duckdb_verified
        and model_checksums_verified
        and media_counts_ok
    )

    report = {
        "passed": all_passed,
        "isolated_schema_tested": temp_schema,
        "tables_verified": len(restored_counts),
        "total_rows_expected": int(sum(expected_counts.values())),
        "total_rows_restored": int(sum(restored_counts.values())),
        "mismatched_tables": mismatched_tables,
        "auth_partition_decrypted_ok": bool(auth_payload) if row.auth_partition_included else True,
        "gold_duckdb_verified": gold_duckdb_verified,
        "model_checksums_verified": model_checksums_verified,
        "commerce_media_count": commerce_media_verified,
        "cskh_attachments_count": cskh_attachments_verified,
        "canonical_db_untouched": True,
    }

    tested_at = _utc_now()
    row.restore_tested_at = tested_at
    row.restore_verification_status = "PASSED" if all_passed else "FAILED"
    row.status = "RESTORE_TEST_PASSED" if all_passed else "RESTORE_TEST_FAILED"
    row.restore_report_json = json.dumps(report, ensure_ascii=False, sort_keys=True)
    row.updated_at = tested_at

    record_central_audit_event(
        session,
        source_namespace=source_namespace,
        event_domain="BACKUP_RECOVERY",
        event_action="BACKUP_RESTORE_TESTED",
        severity="INFO" if all_passed else "HIGH",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="BACKUP_BUNDLE",
        target_id=row.bundle_code,
        outcome="SUCCEEDED" if all_passed else "FAILED",
        summary_vi=(
            f"Kiểm thử khôi phục cô lập gói {row.bundle_code} ĐẠT "
            f"({report['tables_verified']} bảng, {report['total_rows_restored']} dòng khớp)."
            if all_passed
            else f"Kiểm thử khôi phục cô lập gói {row.bundle_code} KHÔNG ĐẠT."
        ),
        details=report,
        now=tested_at,
    )
    session.commit()
    session.refresh(row)
    return row
