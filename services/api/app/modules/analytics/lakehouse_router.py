from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.config import Settings, get_settings
from app.core.errors import GoldDatasetNotReadyError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.schemas import DataQualityReport
from app.modules.analytics.repository import (
    GoldDuckDbAnalyticsRepository,
    read_lakehouse_status,
)
from app.modules.analytics.schemas import (
    LakehouseStatusResponse,
    RevenueTrendPoint,
    TopProductItem,
)
from app.modules.auth.dependencies import require_permission

lakehouse_router = APIRouter(
    prefix="/api/v1/lakehouse",
    tags=["Lakehouse Analytics"],
    dependencies=[Depends(require_permission("data_quality:view"))],
)


@lakehouse_router.get(
    "/status",
    response_model=LakehouseStatusResponse,
    summary="Kiểm tra trạng thái Medallion Lakehouse và báo cáo chất lượng dữ liệu",
)
def get_lakehouse_status(
    settings: Annotated[Settings, Depends(get_settings)],
) -> LakehouseStatusResponse:
    """Return read-only manifest, lineage, and quality report status without running pipeline."""
    return read_lakehouse_status(settings)


@lakehouse_router.get(
    "/gold/daily-revenue",
    response_model=list[RevenueTrendPoint],
    summary="Truy vấn trực tiếp dataset Gold daily_revenue.parquet qua DuckDB",
)
def get_gold_daily_revenue(
    settings: Annotated[Settings, Depends(get_settings)],
    days: Annotated[
        int | None,
        Query(ge=1, le=365, description="Giới hạn N ngày gần nhất"),
    ] = None,
) -> list[RevenueTrendPoint]:
    """Query published Gold daily_revenue.parquet via DuckDB."""
    repo = GoldDuckDbAnalyticsRepository(PipelinePaths.from_settings(settings))
    return repo.get_revenue_trend(days=days).points


@lakehouse_router.get(
    "/gold/products",
    response_model=list[TopProductItem],
    summary="Truy vấn trực tiếp dataset Gold product_performance.parquet qua DuckDB",
)
def get_gold_products(
    settings: Annotated[Settings, Depends(get_settings)],
    limit: Annotated[
        int,
        Query(ge=1, le=100, description="Số sản phẩm tối đa cần trả về"),
    ] = 20,
) -> list[TopProductItem]:
    """Query published Gold product_performance.parquet via DuckDB."""
    repo = GoldDuckDbAnalyticsRepository(PipelinePaths.from_settings(settings))
    return repo.get_summary(top_limit=limit).top_products


@lakehouse_router.get(
    "/quality/latest",
    response_model=DataQualityReport,
    summary="Đọc báo cáo chất lượng dữ liệu Silver gần nhất",
)
def get_latest_quality_report(
    settings: Annotated[Settings, Depends(get_settings)],
) -> DataQualityReport:
    """Return latest Silver data quality report or 503 if not yet generated."""
    status_data = read_lakehouse_status(settings)
    if status_data.latest_quality_report is None:
        raise GoldDatasetNotReadyError(
            "Chưa có báo cáo chất lượng dữ liệu Silver. Hãy chạy pipeline trước."
        )
    return status_data.latest_quality_report
