from __future__ import annotations

import re
from datetime import datetime, timezone

from app.ai.schemas import (
    AiContextCategoryItem,
    AiContextInventoryAlertItem,
    AiContextProductItem,
    AiContextSummary,
    AiDecisionContextSummary,
    AiDecisionForecastSummary,
    AiReportContextSummary,
)
from app.core.errors import AiContextEmptyError, AiContextTooLargeError
from app.modules.analytics.reports_schemas import (
    ReportDailyRevenueRow,
    ReportDataQualityRow,
    ReportForecastRow,
    ReportInventoryRow,
    ReportPeriodRevenueRow,
    ReportPreviewResponse,
    ReportProductPerformanceRow,
    ReportRowItem,
    ReportStorePerformanceRow,
    ReportVarianceComparisonRow,
)
from app.modules.analytics.schemas import (
    AnalyticsFilterState,
    BusinessAnalyticsResponse,
)
from app.modules.metrics.registry import (
    METRIC_REGISTRY_VERSION,
    build_metric_references,
    compute_average_order_value_nullable,
)
from app.modules.recommendations.schemas import RecommendationsOverviewResponse

MAX_CONTEXT_PRODUCTS = 5
MAX_CONTEXT_CATEGORIES = 5
MAX_DECISION_ALERTS = 5
MAX_LABEL_CHARS = 120
MAX_CONTEXT_JSON_CHARS = 12_000

_CONTROL_CHARS_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def sanitize_context_label(raw_value: str, max_length: int = MAX_LABEL_CHARS) -> str:
    """Normalize untrusted dataset labels and cap length without touching numeric metrics."""
    without_ctrl = _CONTROL_CHARS_RE.sub("", raw_value)
    collapsed = re.sub(r"\s+", " ", without_ctrl).strip()
    if len(collapsed) <= max_length:
        return collapsed
    return collapsed[: max_length - 3].rstrip() + "..."


def build_ai_decision_context(
    overview: RecommendationsOverviewResponse,
) -> AiDecisionContextSummary:
    """Project decision overview into a bounded, raw-order-free summary for Gemini."""
    attention_items = [
        item
        for item in overview.product_alerts
        if item.alert_type != "HEALTHY"
    ][:MAX_DECISION_ALERTS]

    top_attention_products = [
        AiContextInventoryAlertItem(
            product_id=sanitize_context_label(item.product_id),
            product_name=sanitize_context_label(item.product_name),
            category=sanitize_context_label(item.category),
            alert_type=item.alert_type,
            on_hand_quantity=item.on_hand_quantity,
            reorder_point=item.reorder_point,
            units_sold_in_window=item.units_sold_in_window,
            revenue_in_window=item.revenue_in_window,
            estimated_days_of_cover=item.estimated_days_of_cover,
        )
        for item in attention_items
    ]

    fc = overview.forecast_context
    forecast_summary = (
        AiDecisionForecastSummary(
            status=fc.status,
            forecast_horizon=fc.forecast_horizon,
            forecast_start_date=fc.forecast_start_date,
            forecast_end_date=fc.forecast_end_date,
            total_forecast_revenue=fc.total_forecast_revenue,
            currency=fc.currency,
        )
        if fc.status == "READY"
        else AiDecisionForecastSummary(status=fc.status)
    )

    inv = overview.inventory_summary
    return AiDecisionContextSummary(
        window_days=overview.applied_filters.window_days,
        inventory_status=inv.status,
        total_active_products=inv.total_active_products,
        total_on_hand_units=inv.total_on_hand_units,
        out_of_stock_count=inv.out_of_stock_count,
        low_stock_count=inv.low_stock_count,
        missing_data_count=inv.missing_data_count,
        top_attention_products=top_attention_products,
        forecast_summary=forecast_summary,
    )


def build_ai_context_with_json(
    analytics: BusinessAnalyticsResponse,
    *,
    decision_summary: AiDecisionContextSummary | None = None,
    forecast_summary: AiDecisionForecastSummary | None = None,
    max_json_chars: int = MAX_CONTEXT_JSON_CHARS,
) -> tuple[AiContextSummary, str]:
    """Project analytics into a bounded, provenance-preserving context and its JSON form."""
    if analytics.total_records <= 0:
        raise AiContextEmptyError()

    period_start = (
        analytics.applied_filters.start_date
        or (
            analytics.available_date_range.start_date
            if analytics.available_date_range
            else None
        )
    )
    period_end = (
        analytics.applied_filters.end_date
        or (
            analytics.available_date_range.end_date
            if analytics.available_date_range
            else None
        )
    )

    sanitized_filter_cat = (
        sanitize_context_label(analytics.applied_filters.category)
        if analytics.applied_filters.category
        else None
    )

    top_products = [
        AiContextProductItem(
            rank=item.rank,
            product_id=sanitize_context_label(item.product_id),
            product_name=sanitize_context_label(item.product_name),
            category=sanitize_context_label(item.category),
            units_sold=item.units_sold,
            revenue=item.revenue,
        )
        for item in analytics.product_breakdown[:MAX_CONTEXT_PRODUCTS]
    ]

    top_categories = [
        AiContextCategoryItem(
            category=sanitize_context_label(item.category),
            revenue=item.revenue,
            share_percent=item.share_percent,
        )
        for item in analytics.category_breakdown[:MAX_CONTEXT_CATEGORIES]
    ]

    aov_nullable, _ = compute_average_order_value_nullable(
        analytics.total_revenue,
        analytics.total_orders,
    )
    metric_references = build_metric_references(
        total_revenue=analytics.total_revenue,
        total_orders=analytics.total_orders,
        total_units_sold=analytics.total_units_sold,
        average_order_value=aov_nullable,
        currency=analytics.currency,
        period_start=period_start,
        period_end=period_end,
        scope="analytics_overview",
    )

    context = AiContextSummary(
        data_classification=analytics.data_mode,
        is_demo=analytics.is_demo,
        source_label=analytics.source_label,
        source_layer=analytics.source_layer,
        currency=analytics.currency,
        period_start=period_start,
        period_end=period_end,
        applied_filters=AnalyticsFilterState(
            start_date=analytics.applied_filters.start_date,
            end_date=analytics.applied_filters.end_date,
            category=sanitized_filter_cat,
        ),
        context_built_at=datetime.now(timezone.utc),
        total_revenue=analytics.total_revenue,
        total_orders=analytics.total_orders,
        total_units_sold=analytics.total_units_sold,
        total_records=analytics.total_records,
        average_order_value=analytics.average_order_value,
        daily_points_count=len(analytics.daily_trend),
        top_products=top_products,
        top_categories=top_categories,
        metric_registry_version=METRIC_REGISTRY_VERSION,
        metric_references=metric_references,
        decision_summary=decision_summary,
        forecast_summary=forecast_summary,
    )

    serialized = context.model_dump_json(indent=2)
    if len(serialized) > max_json_chars:
        raise AiContextTooLargeError()
    return context, serialized


def build_ai_context_from_analytics(
    analytics: BusinessAnalyticsResponse,
) -> AiContextSummary:
    """Build bounded AiContextSummary from verified BusinessAnalyticsResponse."""
    context, _ = build_ai_context_with_json(analytics)
    return context


def _project_report_row(
    row: ReportRowItem,
) -> dict[str, str | int | float | None]:
    if isinstance(row, ReportDailyRevenueRow):
        return {
            "date": row.date.isoformat(),
            "revenue": row.revenue,
            "distinct_orders": row.distinct_orders,
            "units_sold": row.units_sold,
        }
    if isinstance(row, ReportPeriodRevenueRow):
        return {
            "period": sanitize_context_label(row.period_label),
            "bucket_start": row.bucket_start.isoformat(),
            "bucket_end": row.bucket_end.isoformat(),
            "completeness": sanitize_context_label(row.completeness_label),
            "revenue": row.revenue,
            "distinct_orders": row.distinct_orders,
            "units_sold": row.units_sold,
            "delta_revenue_vnd": row.delta_revenue_vnd,
            "pct_change": row.pct_change,
            "comparison_status": sanitize_context_label(row.comparison_status_label),
        }
    if isinstance(row, ReportProductPerformanceRow):
        return {
            "rank": row.rank,
            "product_id": sanitize_context_label(row.product_id),
            "product_name": sanitize_context_label(row.product_name),
            "category": sanitize_context_label(row.category),
            "units_sold": row.units_sold,
            "revenue": row.revenue,
            "distinct_orders": row.distinct_orders,
        }
    if isinstance(row, ReportStorePerformanceRow):
        return {
            "store_name": sanitize_context_label(row.store_name),
            "store_code": sanitize_context_label(row.store_code),
            "mapping": sanitize_context_label(row.mapping_label),
            "revenue": row.revenue,
            "share_pct": row.share_pct,
            "distinct_orders": row.distinct_orders,
            "units_sold": row.units_sold,
            "delta_revenue_vnd": row.delta_revenue_vnd,
            "pct_change": row.pct_change,
        }
    if isinstance(row, ReportVarianceComparisonRow):
        return {
            "group": sanitize_context_label(row.bridge_group),
            "item": sanitize_context_label(row.item_label),
            "previous_revenue_vnd": row.previous_revenue_vnd,
            "current_revenue_vnd": row.current_revenue_vnd,
            "delta_revenue_vnd": row.delta_revenue_vnd,
            "pct_change": row.pct_change,
            "share_of_change_pct": row.share_of_change_pct,
            "note": sanitize_context_label(row.interpretation_note),
        }
    if isinstance(row, ReportDataQualityRow):
        return {
            "dataset": sanitize_context_label(row.dataset_label),
            "contract_version": sanitize_context_label(row.contract_version),
            "compliance": sanitize_context_label(row.compliance_label),
            "row_count": row.row_count,
            "max_null_pct": row.max_null_pct,
            "duplicate_key_rows": row.duplicate_key_rows,
            "freshness": sanitize_context_label(row.freshness_label),
        }
    if isinstance(row, ReportInventoryRow):
        return {
            "snapshot_date": row.snapshot_date.isoformat() if row.snapshot_date else None,
            "product_id": sanitize_context_label(row.product_id),
            "product_name": sanitize_context_label(row.product_name),
            "category": sanitize_context_label(row.category),
            "location": sanitize_context_label(row.location),
            "quantity_on_hand": row.quantity_on_hand,
            "reorder_level": row.reorder_level,
            "stock_status": row.stock_status_label,
        }
    assert isinstance(row, ReportForecastRow)
    return {
        "step": row.step,
        "forecast_date": row.forecast_date.isoformat(),
        "predicted_revenue": row.predicted_revenue,
        "lower_bound": row.lower_bound,
        "upper_bound": row.upper_bound,
    }


def build_ai_context_from_report_preview(
    preview: ReportPreviewResponse,
    *,
    max_json_chars: int = MAX_CONTEXT_JSON_CHARS,
) -> tuple[AiContextSummary, str]:
    """Build a bounded, report-scoped AI context strictly matching the active report preview."""
    if preview.summary.total_rows <= 0 or not preview.rows:
        raise AiContextEmptyError(
            "Không có dữ liệu phù hợp trong báo cáo hiện tại để trợ lý AI diễn giải."
        )

    sanitized_cat = (
        sanitize_context_label(preview.applied_filters.category)
        if preview.applied_filters.category
        else None
    )
    sample_rows = [_project_report_row(row) for row in preview.rows[:7]]

    top_products: list[AiContextProductItem] = []
    if preview.report_type == "product_performance":
        for row in preview.rows[:MAX_CONTEXT_PRODUCTS]:
            if isinstance(row, ReportProductPerformanceRow):
                top_products.append(
                    AiContextProductItem(
                        rank=row.rank,
                        product_id=sanitize_context_label(row.product_id),
                        product_name=sanitize_context_label(row.product_name),
                        category=sanitize_context_label(row.category),
                        units_sold=row.units_sold,
                        revenue=row.revenue,
                    )
                )

    period_start = preview.applied_filters.start_date
    period_end = preview.applied_filters.end_date
    sales_report_types = (
        "daily_revenue",
        "period_revenue",
        "product_performance",
        "store_performance",
        "variance_comparison",
    )
    if preview.report_type in sales_report_types:
        if period_start is None and preview.available_filters.date_range is not None:
            period_start = preview.available_filters.date_range.start_date
        if period_end is None and preview.available_filters.date_range is not None:
            period_end = preview.available_filters.date_range.end_date
    elif preview.report_type == "current_inventory":
        period_start = preview.summary.snapshot_date_min
        period_end = preview.summary.snapshot_date_max
    elif preview.report_type == "revenue_forecast_7d":
        period_start = preview.summary.forecast_start_date
        period_end = preview.summary.forecast_end_date
    else:
        period_start = None
        period_end = None

    report_summary = AiReportContextSummary(
        report_type=preview.report_type,
        report_title=preview.report_title,
        snapshot_label=sanitize_context_label(preview.snapshot_label),
        summary=preview.summary,
        sample_rows=sample_rows,
    )

    report_metric_refs = []
    if preview.report_type in sales_report_types:
        rep_rev = preview.summary.total_revenue or 0
        rep_orders = preview.summary.total_distinct_orders or 0
        rep_units = preview.summary.total_units_sold or 0
        rep_aov, _ = compute_average_order_value_nullable(rep_rev, rep_orders)
        report_metric_refs = build_metric_references(
            total_revenue=rep_rev,
            total_orders=rep_orders,
            total_units_sold=rep_units,
            average_order_value=rep_aov,
            currency=preview.currency,
            period_start=period_start,
            period_end=period_end,
            scope=f"report_{preview.report_type}",
        )

    context = AiContextSummary(
        data_classification=preview.data_classification,
        is_demo=preview.is_demo,
        source_label="Dữ liệu tổng hợp" if preview.is_demo else "Dữ liệu thực tế",
        source_layer=preview.source_layer,
        currency=preview.currency,
        period_start=period_start,
        period_end=period_end,
        applied_filters=AnalyticsFilterState(
            start_date=preview.applied_filters.start_date,
            end_date=preview.applied_filters.end_date,
            category=sanitized_cat,
        ),
        context_built_at=datetime.now(timezone.utc),
        total_revenue=(
            preview.summary.total_revenue
            if preview.summary.total_revenue is not None
            else (preview.summary.total_forecast_revenue or 0)
        ),
        total_orders=preview.summary.total_distinct_orders or 0,
        total_units_sold=preview.summary.total_units_sold or 0,
        total_records=preview.summary.total_rows,
        average_order_value=preview.summary.average_order_value or 0,
        daily_points_count=(
            preview.summary.total_rows
            if preview.report_type in ("daily_revenue", "revenue_forecast_7d")
            else 0
        ),
        top_products=top_products,
        top_categories=[],
        metric_registry_version=METRIC_REGISTRY_VERSION,
        metric_references=report_metric_refs,
        report_summary=report_summary,
    )

    serialized = context.model_dump_json(indent=2)
    if len(serialized) > max_json_chars:
        raise AiContextTooLargeError()
    return context, serialized
