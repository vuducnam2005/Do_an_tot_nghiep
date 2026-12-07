"""Controlled namespace-isolated pack importer using existing service/worker workflows."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_API_DIR = ROOT / "services" / "api"
sys.path.insert(0, str(_API_DIR if (_API_DIR / "app").is_dir() else ROOT))

from sqlalchemy import select

from app.core.config import get_settings
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.products.schemas import (
    InventoryImportPreviewRequest,
    ProductImportPreviewRequest,
)
from app.modules.products.service import (
    commit_inventory_import_preview,
    commit_product_import_preview,
    create_inventory_import_preview,
    create_product_import_preview,
)
from app.modules.sales.models import SalesImportBatch, SalesImportJob
from app.modules.sales.schemas import SalesImportPreviewRequest
from app.modules.sales.service import create_import_preview, enqueue_import_commit
from app.modules.sales.worker import SalesImportWorker


def _load_env(env_file: Path) -> None:
    if not env_file.is_file():
        return
    from dotenv import dotenv_values

    for k, v in dotenv_values(env_file).items():
        if v is not None:
            os.environ.setdefault(k, v)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser(description="Import student retail pack into isolated namespace")
    parser.add_argument("--pack-dir", type=Path, required=True)
    parser.add_argument("--namespace", type=str, required=True)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env.auth.local")
    parser.add_argument("--actor-username", type=str, default="admin")
    parser.add_argument("--checkpoint-file", type=Path, default=ROOT / "tmp" / "data23" / "m3_import_checkpoint.json")
    args = parser.parse_args()

    _load_env(args.env_file)
    pack_dir = args.pack_dir.resolve()
    import_order = json.loads((pack_dir / "import_order.json").read_text(encoding="utf-8"))
    sequence: list[str] = import_order["import_sequence"]
    total_files = len(sequence)
    assert sequence[0] == "products_master.csv" and sequence[1] == "inventory_snapshot.csv"

    base_settings = get_settings()
    ns = args.namespace.strip()
    staging_settings = replace(
        base_settings,
        sales_default_namespace=ns,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        sales_provenance_confirmed_by=f"DATA-23:{args.actor_username}",
        lakehouse_dir=ROOT / "data" / "lake" / ns,
        metadata_dir=ROOT / "data" / "metadata" / ns,
        quality_dir=ROOT / "data" / "quality" / ns,
        forecast_models_dir=ROOT / "data" / "models" / ns,
        analytics_source_mode="gold",
    )

    checkpoint: dict = {
        "namespace": ns,
        "pack_dir": str(pack_dir),
        "total_files": total_files,
        "completed_files": 0,
        "steps": [],
    }
    args.checkpoint_file.parent.mkdir(parents=True, exist_ok=True)

    def save_cp() -> None:
        args.checkpoint_file.write_text(json.dumps(checkpoint, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    with session_scope(staging_settings) as session:
        user_row = session.scalar(select(AuthUser).where(AuthUser.username == args.actor_username))
        if user_row is None or not user_row.is_active or user_row.role != "admin":
            raise RuntimeError(f"Actor '{args.actor_username}' missing, inactive, or not admin")
        actor = AuthUserPublic.model_validate(user_row)

    worker = SalesImportWorker(lambda: staging_settings, worker_id=f"m3_importer_{ns}")

    for idx, rel_file in enumerate(sequence, start=1):
        fpath = pack_dir / rel_file
        raw_bytes = fpath.read_bytes()
        csv_text = raw_bytes.decode("utf-8")
        fhash = _sha256(fpath)

        if rel_file == "products_master.csv":
            with session_scope(staging_settings) as session:
                prev = create_product_import_preview(
                    session,
                    settings=staging_settings,
                    current_user=actor,
                    payload=ProductImportPreviewRequest(
                        filename="products_master.csv",
                        csv_text=csv_text,
                        source_confirmed=True,
                    ),
                )
                if not prev.can_commit:
                    raise RuntimeError(f"Products preview invalid: {prev.errors_preview}")
                comm = commit_product_import_preview(
                    session,
                    settings=staging_settings,
                    current_user=actor,
                    import_id=prev.import_id,
                )
                step_info = {
                    "index": idx,
                    "file": rel_file,
                    "sha256": fhash,
                    "kind": "products",
                    "import_id": prev.import_id,
                    "inserted": comm.batch.inserted_products_count,
                    "skipped": comm.batch.skipped_duplicate_products_count,
                    "status": comm.batch.import_status,
                }
        elif rel_file == "inventory_snapshot.csv":
            with session_scope(staging_settings) as session:
                prev = create_inventory_import_preview(
                    session,
                    settings=staging_settings,
                    current_user=actor,
                    payload=InventoryImportPreviewRequest(
                        filename="inventory_snapshot.csv",
                        csv_text=csv_text,
                        source_confirmed=True,
                    ),
                )
                if not prev.can_commit:
                    raise RuntimeError(f"Inventory preview invalid: {prev.errors_preview}")
                comm = commit_inventory_import_preview(
                    session,
                    settings=staging_settings,
                    current_user=actor,
                    import_id=prev.import_id,
                )
                step_info = {
                    "index": idx,
                    "file": rel_file,
                    "sha256": fhash,
                    "kind": "inventory",
                    "import_id": prev.import_id,
                    "updated_products": comm.batch.updated_products_count,
                    "total_quantity": comm.batch.total_quantity_in_file,
                    "status": comm.batch.import_status,
                }
        else:
            with session_scope(staging_settings) as session:
                prev = create_import_preview(
                    session,
                    settings=staging_settings,
                    current_user=actor,
                    payload=SalesImportPreviewRequest(
                        filename=Path(rel_file).name,
                        csv_text=csv_text,
                        source_confirmed=True,
                    ),
                )
                if prev.import_status != "PREVIEW_VALID":
                    raise RuntimeError(f"Sales preview invalid for {rel_file}: {prev.error_code} {prev.error_message}")
                comm = enqueue_import_commit(
                    session,
                    settings=staging_settings,
                    current_user=actor,
                    import_public_id=prev.import_id,
                )

            ran = worker.run_once(staging_settings)
            if not ran:
                raise RuntimeError(f"Worker did not claim queued job for {rel_file} ({prev.import_id})")

            with session_scope(staging_settings) as session:
                batch_row = session.scalar(
                    select(SalesImportBatch).where(SalesImportBatch.public_id == prev.import_id)
                )
                job_row = session.scalar(
                    select(SalesImportJob).where(SalesImportJob.public_id == comm.job_id)
                )
                assert batch_row is not None and job_row is not None
                if batch_row.import_status != "COMMITTED" or batch_row.publish_status != "PUBLISHED" or job_row.status != "SUCCEEDED":
                    raise RuntimeError(
                        f"Sales import failed for {rel_file}: import={batch_row.import_status}, "
                        f"publish={batch_row.publish_status}, job={job_row.status}, err={batch_row.error_code}"
                    )
                step_info = {
                    "index": idx,
                    "file": rel_file,
                    "sha256": fhash,
                    "kind": "sales",
                    "import_id": batch_row.public_id,
                    "job_id": job_row.public_id,
                    "checkpoint": job_row.checkpoint,
                    "inserted_orders": batch_row.inserted_orders_count,
                    "inserted_items": batch_row.inserted_items_count,
                    "skipped_duplicates": batch_row.skipped_duplicate_orders_count,
                    "snapshot_id": batch_row.snapshot_id,
                    "gold_run_id": batch_row.gold_run_id,
                    "snapshot_watermark": batch_row.snapshot_watermark,
                }

        checkpoint["completed_files"] = idx
        checkpoint["steps"].append(step_info)
        save_cp()
        print(f"[{idx}/{total_files}] OK: {rel_file}", flush=True)

    print(f"DONE_IMPORT: {checkpoint['completed_files']}/{total_files} files into namespace={ns}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
