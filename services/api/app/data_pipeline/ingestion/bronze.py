from __future__ import annotations

import csv
import hashlib
import json
import logging
import os
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.core.config import REPO_ROOT
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.schemas import BronzeBatchMetadata, DataClassification

logger = logging.getLogger(__name__)


def compute_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file in streaming chunks."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def count_csv_data_rows(file_path: Path) -> int:
    """Count non-empty data rows excluding the header line."""
    with file_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        header = next(reader, None)
        if header is None:
            return 0
        return sum(1 for row in reader if any(cell.strip() for cell in row))


def format_source_name(source_path: Path) -> str:
    """Return repository-relative source name when inside repo, else file basename."""
    resolved = source_path.resolve()
    try:
        return resolved.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return resolved.name


def _atomic_write_text(target: Path, content: str) -> None:
    tmp_path = target.with_name(f".{target.name}.{secrets.token_hex(4)}.tmp")
    with tmp_path.open("w", encoding="utf-8") as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target)


def _load_bronze_index(index_path: Path) -> list[dict[str, object]]:
    if not index_path.is_file():
        return []
    try:
        raw = json.loads(index_path.read_text(encoding="utf-8"))
        return raw if isinstance(raw, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def ingest_csv_to_bronze(
    source_path: Path,
    paths: PipelinePaths,
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA",
    force_new_batch: bool = False,
    source_name_override: str | None = None,
) -> BronzeBatchMetadata:
    """Ingest a CSV source into an immutable Bronze batch directory without modifying source."""
    if not source_path.is_file():
        raise FileNotFoundError(f"Không tìm thấy tệp nguồn CSV: {source_path.name}")

    paths.ensure_directories()

    checksum = compute_sha256(source_path)
    source_name = source_name_override or format_source_name(source_path)

    # Check if identical source checksum + classification was already captured intact
    if not force_new_batch:
        index_entries = _load_bronze_index(paths.bronze_index_path)
        for entry in reversed(index_entries):
            if (
                entry.get("source_checksum_sha256") == checksum
                and entry.get("data_classification") == data_classification
                and entry.get("source_name") == source_name
            ):
                relpath = str(entry.get("raw_file_relpath", ""))
                existing_raw = paths.lakehouse_dir / relpath
                if existing_raw.is_file() and compute_sha256(existing_raw) == checksum:
                    reused = BronzeBatchMetadata.model_validate(
                        {**entry, "status": "REUSED_EXISTING_BATCH"}
                    )
                    logger.info(
                        "Bronze batch reused: batch_id=%s source=%s rows=%d",
                        reused.batch_id,
                        reused.source_name,
                        reused.input_row_count,
                    )
                    return reused

    now = datetime.now(timezone.utc)
    batch_id = f"batch_{now.strftime('%Y%m%dT%H%M%S%fZ')}_{checksum[:8]}"
    batch_dir = paths.bronze_sales_dir / f"batch={batch_id}"
    batch_dir.mkdir(parents=True, exist_ok=False)

    raw_dest = batch_dir / "raw.csv"
    shutil.copyfile(source_path, raw_dest)

    row_count = count_csv_data_rows(raw_dest)
    raw_relpath = raw_dest.relative_to(paths.lakehouse_dir).as_posix()

    metadata = BronzeBatchMetadata(
        batch_id=batch_id,
        source_name=source_name,
        source_format="csv",
        data_classification=data_classification,
        source_checksum_sha256=checksum,
        input_row_count=row_count,
        ingested_at=now,
        status="INGESTED",
        raw_file_relpath=raw_relpath,
    )

    _atomic_write_text(
        batch_dir / "bronze_metadata.json",
        metadata.model_dump_json(indent=2),
    )

    index_entries = _load_bronze_index(paths.bronze_index_path)
    index_entries.append(metadata.model_dump(mode="json"))
    _atomic_write_text(
        paths.bronze_index_path,
        json.dumps(index_entries, ensure_ascii=False, indent=2),
    )

    logger.info(
        "Bronze batch ingested: batch_id=%s source=%s checksum=%s rows=%d",
        metadata.batch_id,
        metadata.source_name,
        metadata.source_checksum_sha256[:12],
        metadata.input_row_count,
    )
    return metadata
