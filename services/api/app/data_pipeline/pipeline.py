from __future__ import annotations

import logging
from pathlib import Path

from typing import TYPE_CHECKING

from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import (
    DEFAULT_MIN_FORECASTING_DAYS,
    build_and_publish_gold,
)
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.schemas import DataClassification, PipelineRunResult
from app.data_pipeline.transformation.silver import transform_bronze_to_silver

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def run_medallion_pipeline(
    source_path: Path | None = None,
    settings: Settings | None = None,
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA",
    force_new_batch: bool = False,
    max_rejection_rate: float = 0.5,
    min_forecasting_days: int = DEFAULT_MIN_FORECASTING_DAYS,
    contract_session: "Session | None" = None,
    source_namespace: str | None = None,
) -> PipelineRunResult:
    """Execute Bronze -> Silver -> Gold batch pipeline with quality gates."""
    resolved_settings = settings or get_settings()
    resolved_source = source_path or resolved_settings.data_source_path
    paths = PipelinePaths.from_settings(resolved_settings)

    logger.info(
        "Starting Medallion pipeline: source=%s classification=%s",
        resolved_source.name,
        data_classification,
    )

    bronze = ingest_csv_to_bronze(
        source_path=resolved_source,
        paths=paths,
        data_classification=data_classification,
        force_new_batch=force_new_batch,
    )

    silver = transform_bronze_to_silver(
        bronze=bronze,
        paths=paths,
        max_rejection_rate=max_rejection_rate,
    )

    if not silver.quality_report.quality_gate_passed:
        reason = (
            silver.quality_report.failure_reason
            or "Silver quality gate không đạt."
        )
        logger.warning(
            "Pipeline halted before Gold publish: batch_id=%s reason=%s",
            bronze.batch_id,
            reason,
        )
        return PipelineRunResult(
            status="FAILED",
            bronze=bronze,
            silver=silver,
            lineage=None,
            error_message=reason,
        )

    if contract_session is not None:
        from app.modules.quality.service import enforce_active_contract_on_silver

        eff_ns = source_namespace or resolved_settings.sales_default_namespace
        contract_ok, contract_reason = enforce_active_contract_on_silver(
            contract_session,
            source_namespace=eff_ns,
            silver=silver,
            paths=paths,
        )
        if not contract_ok:
            reason_msg = contract_reason or "Vi phạm hợp đồng cấu trúc dữ liệu đang hoạt động."
            halted_qr = silver.quality_report.model_copy(
                update={
                    "quality_gate_passed": False,
                    "failure_reason": reason_msg,
                }
            )
            halted_json = halted_qr.model_dump_json(indent=2) + "\n"
            (paths.quality_dir / f"{bronze.batch_id}_quality_report.json").write_text(
                halted_json,
                encoding="utf-8",
            )
            paths.latest_quality_report_path.write_text(halted_json, encoding="utf-8")
            silver = silver.model_copy(update={"quality_report": halted_qr})
            return PipelineRunResult(
                status="FAILED",
                bronze=bronze,
                silver=silver,
                lineage=None,
                error_message=reason_msg,
            )

    lineage = build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        min_forecasting_days=min_forecasting_days,
    )

    return PipelineRunResult(
        status="SUCCEEDED",
        bronze=bronze,
        silver=silver,
        lineage=lineage,
        error_message=None,
    )
