from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from app.core.config import Settings, get_settings


@dataclass(frozen=True)
class PipelinePaths:
    """Resolved directories for Bronze, Silver, Gold, metadata, and quality artifacts."""

    lakehouse_dir: Path
    bronze_sales_dir: Path
    silver_sales_dir: Path
    gold_dir: Path
    gold_versions_dir: Path
    gold_staging_dir: Path
    metadata_dir: Path
    lineage_dir: Path
    quality_dir: Path

    @classmethod
    def from_settings(cls, settings: Settings | None = None) -> PipelinePaths:
        resolved = settings or get_settings()
        return cls(
            lakehouse_dir=resolved.lakehouse_dir,
            bronze_sales_dir=resolved.lakehouse_dir / "bronze" / "sales",
            silver_sales_dir=resolved.lakehouse_dir / "silver" / "sales",
            gold_dir=resolved.lakehouse_dir / "gold",
            gold_versions_dir=resolved.lakehouse_dir / "gold" / "versions",
            gold_staging_dir=resolved.lakehouse_dir / "gold" / "_staging",
            metadata_dir=resolved.metadata_dir,
            lineage_dir=resolved.metadata_dir / "lineage",
            quality_dir=resolved.quality_dir,
        )

    @property
    def bronze_index_path(self) -> Path:
        return self.metadata_dir / "bronze_index.json"

    @property
    def published_gold_manifest_path(self) -> Path:
        return self.metadata_dir / "published_gold_manifest.json"

    @property
    def latest_quality_report_path(self) -> Path:
        return self.quality_dir / "latest_quality_report.json"

    def ensure_directories(self) -> None:
        """Create required Medallion Lakehouse directories if missing."""
        for directory in (
            self.bronze_sales_dir,
            self.silver_sales_dir,
            self.gold_dir,
            self.gold_versions_dir,
            self.gold_staging_dir,
            self.metadata_dir,
            self.lineage_dir,
            self.quality_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
