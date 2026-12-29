from __future__ import annotations

from dataclasses import dataclass
import hashlib
from pathlib import Path

from app.core.errors import GoldDatasetNotReadyError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.schemas import GoldDatasetArtifact, LineageRecord


@dataclass(frozen=True)
class ResolvedGoldSnapshot:
    """Validated paths resolved atomically from a single published Gold manifest read."""

    manifest: LineageRecord
    manifest_version: int
    version_dir: Path | None
    summary_parquet: Path
    daily_parquet: Path
    product_parquet: Path
    category_parquet: Path | None
    forecasting_parquet: Path | None
    silver_valid_parquet: Path | None
    silver_rejected_parquet: Path | None
    branch_summary_parquet: Path | None = None
    branch_daily_parquet: Path | None = None
    branch_product_parquet: Path | None = None
    # None when the snapshot was published before returns were included: returns are then unknown, not zero.
    returns_parquet: Path | None = None


def compute_file_sha256(file_path: Path) -> str:
    """Compute SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(65536):
            digest.update(chunk)
    return digest.hexdigest()


def resolve_safe_lakehouse_path(root_dir: Path, relpath: str) -> Path:
    """Resolve a relative artifact path strictly within root_dir, blocking traversal/escapes."""
    if not isinstance(relpath, str) or not relpath.strip() or "\x00" in relpath:
        raise GoldDatasetNotReadyError("Đường dẫn tệp dữ liệu Gold không hợp lệ.")
    normalized = relpath.strip().replace("\\", "/")
    candidate_rel = Path(normalized)
    if candidate_rel.is_absolute() or ".." in candidate_rel.parts:
        raise GoldDatasetNotReadyError("Đường dẫn tệp dữ liệu Gold nằm ngoài phạm vi cho phép.")

    root_resolved = root_dir.resolve()
    resolved = (root_resolved / candidate_rel).resolve()
    try:
        resolved.relative_to(root_resolved)
    except ValueError as exc:
        raise GoldDatasetNotReadyError(
            "Đường dẫn tệp dữ liệu Gold vượt ra ngoài thư mục Lakehouse."
        ) from exc
    return resolved


def _resolve_artifact_path(
    *,
    paths: PipelinePaths,
    artifact: GoldDatasetArtifact | None,
    manifest: LineageRecord,
    version_dir: Path | None,
    verify_checksums: bool,
    required: bool,
) -> Path | None:
    if artifact is None or artifact.status != "PUBLISHED":
        if required:
            raise GoldDatasetNotReadyError()
        return None
    if not artifact.parquet_relpath:
        raise GoldDatasetNotReadyError("Manifest dữ liệu Gold thiếu đường dẫn artifact.")

    resolved = resolve_safe_lakehouse_path(paths.lakehouse_dir, artifact.parquet_relpath)
    if version_dir is not None:
        try:
            resolved.relative_to(version_dir)
        except ValueError as exc:
            raise GoldDatasetNotReadyError(
                "Tệp Gold không nằm trong thư mục phiên bản được khai báo."
            ) from exc

    if not resolved.is_file():
        raise GoldDatasetNotReadyError()

    if verify_checksums and artifact.sha256:
        if compute_file_sha256(resolved) != artifact.sha256:
            raise GoldDatasetNotReadyError(
                "Tệp dữ liệu Gold không khớp mã kiểm tra toàn vẹn."
            )
    return resolved


def load_active_gold_snapshot(
    paths: PipelinePaths,
    *,
    verify_checksums: bool = False,
) -> ResolvedGoldSnapshot:
    """Read published_gold_manifest.json once and resolve all dataset paths from that version."""
    manifest_path = paths.published_gold_manifest_path
    if not manifest_path.is_file():
        raise GoldDatasetNotReadyError()

    try:
        manifest = LineageRecord.model_validate_json(
            manifest_path.read_text(encoding="utf-8")
        )
    except Exception as exc:
        raise GoldDatasetNotReadyError(
            "Manifest dữ liệu Gold Layer không hợp lệ hoặc chưa sẵn sàng."
        ) from exc

    if not manifest.gold_checks_passed:
        raise GoldDatasetNotReadyError(
            "Phiên dữ liệu Gold chưa vượt qua kiểm tra toàn vẹn."
        )

    version_dir: Path | None = None
    if manifest.manifest_version >= 2:
        if not manifest.gold_version_dir_relpath:
            raise GoldDatasetNotReadyError("Manifest Gold v2 thiếu thư mục phiên bản.")
        version_dir = resolve_safe_lakehouse_path(
            paths.lakehouse_dir,
            manifest.gold_version_dir_relpath,
        )
        if not version_dir.is_dir():
            raise GoldDatasetNotReadyError()

    artifacts_by_name = {ds.dataset_name: ds for ds in manifest.datasets}

    summary_parquet = _resolve_artifact_path(
        paths=paths,
        artifact=artifacts_by_name.get("sales_summary"),
        manifest=manifest,
        version_dir=version_dir,
        verify_checksums=verify_checksums,
        required=True,
    )
    daily_parquet = _resolve_artifact_path(
        paths=paths,
        artifact=artifacts_by_name.get("daily_revenue"),
        manifest=manifest,
        version_dir=version_dir,
        verify_checksums=verify_checksums,
        required=True,
    )
    product_parquet = _resolve_artifact_path(
        paths=paths,
        artifact=artifacts_by_name.get("product_performance"),
        manifest=manifest,
        version_dir=version_dir,
        verify_checksums=verify_checksums,
        required=True,
    )
    assert summary_parquet is not None and daily_parquet is not None and product_parquet is not None

    category_parquet = _resolve_artifact_path(
        paths=paths,
        artifact=artifacts_by_name.get("category_performance"),
        manifest=manifest,
        version_dir=version_dir,
        verify_checksums=verify_checksums,
        required=False,
    )
    forecasting_parquet = _resolve_artifact_path(
        paths=paths,
        artifact=artifacts_by_name.get("forecasting_dataset"),
        manifest=manifest,
        version_dir=version_dir,
        verify_checksums=verify_checksums,
        required=False,
    )
    branch_summary_parquet = _resolve_artifact_path(
        paths=paths,
        artifact=artifacts_by_name.get("branch_summary"),
        manifest=manifest,
        version_dir=version_dir,
        verify_checksums=verify_checksums,
        required=False,
    )
    branch_daily_parquet = _resolve_artifact_path(
        paths=paths,
        artifact=artifacts_by_name.get("branch_daily_revenue"),
        manifest=manifest,
        version_dir=version_dir,
        verify_checksums=verify_checksums,
        required=False,
    )
    branch_product_parquet = _resolve_artifact_path(
        paths=paths,
        artifact=artifacts_by_name.get("branch_product_performance"),
        manifest=manifest,
        version_dir=version_dir,
        verify_checksums=verify_checksums,
        required=False,
    )

    returns_parquet = _resolve_artifact_path(
        paths=paths,
        artifact=artifacts_by_name.get("customer_returns"),
        manifest=manifest,
        version_dir=version_dir,
        verify_checksums=verify_checksums,
        required=False,
    )

    silver_rel = (
        manifest.silver_valid_parquet_relpath
        or f"silver/sales/batch={manifest.bronze_batch_id}/valid_sales.parquet"
    )
    silver_valid_parquet: Path | None = None
    try:
        cand_valid = resolve_safe_lakehouse_path(paths.lakehouse_dir, silver_rel)
        if cand_valid.is_file():
            silver_valid_parquet = cand_valid
    except GoldDatasetNotReadyError:
        silver_valid_parquet = None

    silver_rejected_parquet: Path | None = None
    if manifest.silver_rejected_parquet_relpath:
        try:
            cand_rej = resolve_safe_lakehouse_path(
                paths.lakehouse_dir,
                manifest.silver_rejected_parquet_relpath,
            )
            if cand_rej.is_file():
                silver_rejected_parquet = cand_rej
        except GoldDatasetNotReadyError:
            silver_rejected_parquet = None

    return ResolvedGoldSnapshot(
        manifest=manifest,
        manifest_version=manifest.manifest_version,
        version_dir=version_dir,
        summary_parquet=summary_parquet,
        daily_parquet=daily_parquet,
        product_parquet=product_parquet,
        category_parquet=category_parquet,
        forecasting_parquet=forecasting_parquet,
        silver_valid_parquet=silver_valid_parquet,
        silver_rejected_parquet=silver_rejected_parquet,
        branch_summary_parquet=branch_summary_parquet,
        branch_daily_parquet=branch_daily_parquet,
        branch_product_parquet=branch_product_parquet,
        returns_parquet=returns_parquet,
    )
