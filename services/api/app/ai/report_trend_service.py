"""Grounded, citation-backed, RBAC-scoped embedded AI trend analysis for /reports (V5-P4)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
import time
from typing import Any, Literal

from sqlalchemy import select

from app.ai.conversational_schemas import AssistantCitationItem, AssistantToolId
from app.ai.llmops_service import (
    build_scope_security_hashes_in_tx,
    build_scoped_cache_key,
    check_quota_and_budget_in_tx,
    ensure_default_prompts_and_governance_in_tx,
    lookup_valid_cache_entry_in_tx,
    record_request_trace_in_tx,
    store_cache_entry_in_tx,
)
from app.ai.providers.base import AiProvider
from app.ai.providers.gemini import read_provider_usage_telemetry
from app.ai.rate_limiter import LocalAiRateLimiter
from app.ai.report_trend_schemas import (
    ReportTrendAiRequest,
    ReportTrendAiResponse,
    ReportTrendAnalysisMode,
)
from app.ai.verifier import (
    EvidenceLedger,
    evaluate_pre_generation_abstain,
    extract_structured_llm_payload,
    sanitize_assistant_prose,
    verify_grounded_assistant_output,
)
from app.core.config import Settings
from app.core.errors import (
    AiProviderError,
    AiProviderTimeoutError,
    AiQuotaExceededError,
    AppServiceError,
    LocationAccessDeniedError,
)
from app.db.session import session_scope
from app.modules.analytics.branch_reports_builder import build_branch_profitability_report
from app.modules.analytics.reports_schemas import (
    ReportBranchProfitabilityRow,
    ReportDailyRevenueRow,
    ReportDataQualityRow,
    ReportFilterState,
    ReportForecastRow,
    ReportInventoryRow,
    ReportMultiBranchRow,
    ReportPeriodRevenueRow,
    ReportPreviewResponse,
    ReportProductPerformanceRow,
    ReportStorePerformanceRow,
    ReportVarianceComparisonRow,
)
from app.modules.analytics.reports_service import (
    build_report_preview,
    ensure_user_can_access_report,
)
from app.modules.analytics.repository import (
    repository_has_direct_location_ids,
    resolve_analytics_repository,
)
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.profitability import user_can_view_cost
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.tenant.context import (
    enforce_tenant_quota,
    resolve_execution_tenant_context,
)

_REPORT_TREND_DISCLAIMER = (
    "Nhận định xu hướng được AI tổng hợp trực tiếp từ số liệu báo cáo đã đối chiếu trong kỳ chọn "
    "và chỉ mang tính hỗ trợ ra quyết định điều hành."
)

_MODE_QUESTIONS_VI: dict[ReportTrendAnalysisMode, str] = {
    "trend_overview": (
        "Phân tích xu hướng tăng giảm doanh thu, đơn hàng và diễn biến nổi bật trong báo cáo hiện tại."
    ),
    "branch_comparison": (
        "So sánh hiệu suất doanh thu, đơn hàng và đóng góp giữa các chi nhánh trong phạm vi báo cáo."
    ),
    "margin_drivers": (
        "Phân tích động lực biên lợi nhuận gộp, giá vốn và rủi ro các nhóm sản phẩm hoặc chi nhánh biên mỏng."
    ),
    "executive_pdf_brief": (
        "Tạo tóm tắt điều hành súc tích, mạch lạc cho bản in PDF báo cáo gửi ban lãnh đạo."
    ),
    "custom": "Phân tích xu hướng số liệu báo cáo hiện tại.",
}

_MODE_QUESTIONS_SCOPED_VI: dict[ReportTrendAnalysisMode, str] = {
    **_MODE_QUESTIONS_VI,
    "branch_comparison": (
        "Đánh giá điểm mạnh, điểm yếu và biến động doanh thu của chi nhánh đang phụ trách."
    ),
}

_SALES_TREND_REPORT_TYPES = frozenset(
    {
        "multi_branch_consolidated",
        "branch_profitability",
        "daily_revenue",
        "period_revenue",
        "product_performance",
        "store_performance",
        "variance_comparison",
    }
)

_REPORT_TREND_SYSTEM_INSTRUCTION = """Bạn là chuyên gia phân tích tài chính và vận hành chuỗi bán lẻ viết bằng tiếng Việt chuẩn mực cho lãnh đạo và quản lý chi nhánh.

NHIỆM VỤ:
Dựa DUY NHẤT vào dữ liệu xác thực trong thẻ <GROUNDED_REPORT_FACTS_JSON>, hãy phân tích xu hướng và trả về DUY NHẤT một đối tượng JSON hợp lệ (không thêm markdown bao ngoài, không viết lời mở đầu) theo đúng cấu trúc:
{
  "headline_vi": "1-2 câu kết luận điều hành sắc nét nhất kèm số liệu và mã trích dẫn [C1]",
  "key_trends": ["2-4 gạch đầu dòng ngắn gọn về xu hướng doanh thu, đơn hàng, biến động theo ngày hoặc theo kỳ"],
  "branch_highlights": ["2-4 gạch đầu dòng về hiệu suất chi nhánh/hạng mục dẫn đầu và nhóm cần chú ý"],
  "margin_and_risk_notes": ["1-3 gạch đầu dòng về giá vốn, lợi nhuận gộp, biên lợi nhuận hoặc rủi ro vận hành (nếu có dữ liệu)"],
  "recommended_actions": ["2-3 hành động cụ thể, thực tế có thể triển khai ngay"],
  "cited_ids": ["C1", "C2"]
}

QUY TẮC BẮT BUỘC (VI PHẠM SẼ BỊ HỆ THỐNG CHẶN):
1. MỌI con số bạn nêu (tiền tệ, số đơn, sản lượng, tỷ lệ %, tăng trưởng) PHẢI lấy NGUYÊN VẸN từ <GROUNDED_REPORT_FACTS_JSON>.
2. KHÔNG tự quy đổi tiền tệ sang đơn vị nghìn/triệu/tỷ hay tự cộng/trừ/chia ra số mới không có trong dữ liệu nguồn. Luôn viết đầy đủ số tiền dạng 1.234.567 ₫ hoặc giữ nguyên số phần trăm như nguồn (ví dụ 28,45% hoặc 28.45%).
3. Gắn mã trích dẫn [C1], [C2]... tương ứng vào cuối mỗi câu chứa số liệu và liệt kê chúng trong "cited_ids".
4. Nếu người dùng không có dữ liệu giá vốn/lợi nhuận trong ngữ cảnh, tuyệt đối không bịa con số biên lợi nhuận; ghi rõ trong margin_and_risk_notes rằng báo cáo hiện tại tập trung vào doanh thu và đơn hàng.
5. Không suy đoán chi phí mặt bằng, lương nhân viên hay lợi nhuận ròng sau thuế. Trong "recommended_actions", dùng hướng dẫn định tính cụ thể và KHÔNG tự đặt con số mục tiêu % hay tiền tệ mới ngoài dữ liệu nguồn.
6. Dùng ngôn ngữ kinh doanh tiếng Việt tự nhiên, tuyệt đối không dùng từ kỹ thuật hoặc từ cấm như API, SKU, KPI, WAPE, PostgreSQL, DuckDB, Parquet, WAC, demo, giả lập, mock, synthetic.
"""


def _fmt_vnd(value: int | None) -> str:
    if value is None:
        return "Chưa có dữ liệu"
    return f"{value:,}".replace(",", ".") + " ₫"


def _fmt_pct(value: float | None) -> str:
    if value is None:
        return "Chưa có dữ liệu"
    return f"{value:.2f}%"


def _pct_delta(current: int, previous: int) -> float | None:
    if previous == 0:
        return None
    val = (Decimal(current - previous) * Decimal(100)) / Decimal(previous)
    return float(val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _make_citation(
    *,
    cite_id: str,
    fact_id: str,
    label_vi: str,
    formatted_value: str,
    raw_value: int | float | None,
    kind: Literal["currency", "percent", "count"],
    scope_label_vi: str,
    snapshot_id: str,
    report_type: str,
    source_tool: AssistantToolId = "preview_business_report",
    source_tool_label_vi: str = "Báo cáo kinh doanh đối chiếu",
    period_label: str | None = None,
) -> AssistantCitationItem:
    unit = "VND" if kind == "currency" else ("%" if kind == "percent" else "đơn vị")
    return AssistantCitationItem(
        cite_id=cite_id,
        fact_id=fact_id,
        source_tool=source_tool,
        source_tool_label_vi=source_tool_label_vi,
        label_vi=label_vi,
        formatted_value=formatted_value,
        raw_value=float(raw_value) if raw_value is not None else None,
        unit=unit,
        currency="VND" if kind == "currency" else None,
        period_label=period_label,
        scope_label_vi=scope_label_vi,
        snapshot_id=snapshot_id,
        deep_link_href=f"/reports?report_type={report_type}",
    )


def _resolve_scope_label_vi(
    settings: Settings,
    *,
    source_namespace: str,
    requested_location_id: str | None,
    is_scoped_restricted: bool,
    allowed_location_public_ids: tuple[str, ...],
) -> str:
    if not settings.database_url.strip():
        if is_scoped_restricted:
            return "Phạm vi chi nhánh được phân công"
        if requested_location_id:
            return f"Chi nhánh {requested_location_id}"
        return "Toàn bộ chuỗi chi nhánh"

    with session_scope(settings) as session:
        if requested_location_id:
            loc = session.scalar(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == source_namespace,
                    OrgLocation.public_id == requested_location_id,
                )
            )
            if loc is not None:
                return f"Chi nhánh: {loc.location_name}"
        if is_scoped_restricted:
            locs = list(
                session.scalars(
                    select(OrgLocation).where(
                        OrgLocation.source_namespace == source_namespace,
                        OrgLocation.public_id.in_(allowed_location_public_ids),
                    )
                )
            )
            names = [loc.location_name for loc in locs]
            if len(names) == 1:
                return f"Chi nhánh: {names[0]}"
            if names:
                return f"Phạm vi chi nhánh: {', '.join(names)}"
            return "Phạm vi chi nhánh được phân công"
    return "Toàn bộ chuỗi chi nhánh"


def _extract_snapshot_id(preview: ReportPreviewResponse) -> str:
    label = (preview.snapshot_label or "").strip()
    if " " in label:
        tail = label.split()[-1].strip()
        if len(tail) >= 6:
            return tail[:64]
    return f"rpt_{preview.snapshot_token[:16]}"


def _format_period_label(preview: ReportPreviewResponse) -> str | None:
    f = preview.applied_filters
    if f.start_date and f.end_date:
        return f"{f.start_date.isoformat()} đến {f.end_date.isoformat()}"
    if preview.available_filters.date_range:
        dr = preview.available_filters.date_range
        return f"{dr.start_date.isoformat()} đến {dr.end_date.isoformat()}"
    return None


def _register_preview_into_ledger(
    preview: ReportPreviewResponse,
    *,
    can_view_cost: bool,
    scope_label_vi: str,
    snapshot_id: str,
    ledger: EvidenceLedger,
) -> dict[str, Any]:
    """Register all deterministic report summary & row metrics into EvidenceLedger and JSON context."""
    cite_counter = [0]
    period_label = _format_period_label(preview)

    def _next_cite_id() -> str:
        cite_counter[0] += 1
        return f"C{cite_counter[0]}"

    s = preview.summary
    summary_payload: dict[str, Any] = {
        "report_type": preview.report_type,
        "report_title": preview.report_title,
        "scope_label": scope_label_vi,
        "snapshot_label": preview.snapshot_label,
        "total_rows": s.total_rows,
    }

    def _add_summary_fact(
        key: str,
        label_vi: str,
        val: int | float | None,
        kind: Literal["currency", "percent", "count"],
        display_val: str,
    ) -> None:
        if val is None:
            return
        cid = _next_cite_id()
        fid = f"summary_{key}"
        summary_payload[key] = display_val
        summary_payload[f"{key}_cite"] = cid
        ledger.add_fact(
            fact_id=fid,
            cite=_make_citation(
                cite_id=cid,
                fact_id=fid,
                label_vi=label_vi,
                formatted_value=display_val,
                raw_value=val,
                kind=kind,
                scope_label_vi=scope_label_vi,
                snapshot_id=snapshot_id,
                report_type=preview.report_type,
                period_label=period_label,
            ),
            value=val,
            kind=kind,
        )

    _add_summary_fact(
        "total_revenue",
        "Tổng doanh thu báo cáo",
        s.total_revenue,
        "currency",
        _fmt_vnd(s.total_revenue),
    )
    _add_summary_fact(
        "total_distinct_orders",
        "Tổng số đơn hàng duy nhất",
        s.total_distinct_orders,
        "count",
        f"{s.total_distinct_orders:,} đơn".replace(",", ".")
        if s.total_distinct_orders is not None
        else "",
    )
    _add_summary_fact(
        "total_units_sold",
        "Tổng sản lượng bán",
        s.total_units_sold,
        "count",
        f"{s.total_units_sold:,} sản phẩm".replace(",", ".")
        if s.total_units_sold is not None
        else "",
    )
    _add_summary_fact(
        "average_order_value",
        "Giá trị đơn hàng trung bình",
        s.average_order_value,
        "currency",
        _fmt_vnd(s.average_order_value),
    )
    if can_view_cost and s.cost_visibility != "RESTRICTED":
        _add_summary_fact(
            "total_cogs",
            "Tổng giá vốn hàng bán",
            s.total_cogs,
            "currency",
            _fmt_vnd(s.total_cogs),
        )
        _add_summary_fact(
            "total_gross_profit",
            "Tổng lợi nhuận gộp",
            s.total_gross_profit,
            "currency",
            _fmt_vnd(s.total_gross_profit),
        )
        _add_summary_fact(
            "gross_margin_pct",
            "Biên lợi nhuận gộp toàn phạm vi",
            s.gross_margin_pct,
            "percent",
            _fmt_pct(s.gross_margin_pct),
        )
        _add_summary_fact(
            "cost_coverage_pct",
            "Độ phủ dữ liệu giá vốn",
            s.cost_coverage_pct,
            "percent",
            _fmt_pct(s.cost_coverage_pct),
        )
    if s.previous_revenue is not None:
        _add_summary_fact(
            "previous_revenue",
            "Doanh thu kỳ đối chiếu",
            s.previous_revenue,
            "currency",
            _fmt_vnd(s.previous_revenue),
        )
    if s.delta_revenue_vnd is not None:
        _add_summary_fact(
            "delta_revenue_vnd",
            "Chênh lệch doanh thu so với kỳ trước",
            s.delta_revenue_vnd,
            "currency",
            _fmt_vnd(s.delta_revenue_vnd),
        )
    if s.pct_change is not None:
        _add_summary_fact(
            "pct_change",
            "Tỷ lệ biến động doanh thu so với kỳ trước",
            s.pct_change,
            "percent",
            _fmt_pct(s.pct_change),
        )
    if s.total_forecast_revenue is not None:
        _add_summary_fact(
            "total_forecast_revenue",
            "Tổng doanh thu dự báo 7 ngày",
            s.total_forecast_revenue,
            "currency",
            _fmt_vnd(s.total_forecast_revenue),
        )

    base_cite = ledger.citations[0].cite_id if ledger.citations else "C1"
    if s.total_locations is not None:
        ledger.add_supporting_value(
            fact_id="summary_total_locations",
            cite_id=base_cite,
            label_vi="Số chi nhánh trong báo cáo",
            value=s.total_locations,
            kind="count",
            source_tool="preview_business_report",
        )
        summary_payload["total_locations"] = s.total_locations
    if s.total_products is not None:
        ledger.add_supporting_value(
            fact_id="summary_total_products",
            cite_id=base_cite,
            label_vi="Số sản phẩm trong báo cáo",
            value=s.total_products,
            kind="count",
            source_tool="preview_business_report",
        )
        summary_payload["total_products"] = s.total_products
    if s.reconciliation_delta_vnd is not None:
        ledger.add_supporting_value(
            fact_id="summary_reconciliation_delta",
            cite_id=base_cite,
            label_vi="Sai lệch đối soát chi nhánh và tổng",
            value=s.reconciliation_delta_vnd,
            kind="currency",
            source_tool="preview_business_report",
        )

    rows_payload: list[dict[str, Any]] = []
    for idx, row in enumerate(preview.rows[:25], start=1):
        cid = _next_cite_id()
        if isinstance(row, ReportMultiBranchRow):
            fid = f"branch_{idx}_rev"
            row_dict: dict[str, Any] = {
                "cite_id": cid,
                "rank": row.rank,
                "location_code": row.location_code,
                "location_name": row.location_name,
                "location_type": row.location_type,
                "revenue": _fmt_vnd(row.revenue),
                "orders_count": row.orders_count,
                "units_sold": row.units_sold,
                "aov": _fmt_vnd(row.aov),
                "revenue_share_pct": _fmt_pct(row.revenue_share_pct),
                "latest_closing_status": row.latest_closing_status,
            }
            val_disp = (
                f"Doanh thu {_fmt_vnd(row.revenue)} · Tỷ trọng {_fmt_pct(row.revenue_share_pct)}"
                + (
                    f" · Lợi nhuận gộp {_fmt_vnd(row.gross_profit)} (biên {_fmt_pct(row.gross_margin_pct)})"
                    if can_view_cost and row.gross_profit is not None
                    else ""
                )
            )
            ledger.add_fact(
                fact_id=fid,
                cite=_make_citation(
                    cite_id=cid,
                    fact_id=fid,
                    label_vi=f"Chi nhánh {row.location_name}",
                    formatted_value=val_disp,
                    raw_value=row.revenue,
                    kind="currency",
                    scope_label_vi=row.location_name,
                    snapshot_id=snapshot_id,
                    report_type=preview.report_type,
                    period_label=period_label,
                ),
                value=row.revenue,
                kind="currency",
            )
            ledger.add_entity_label(row.location_name)
            ledger.add_entity_label(row.location_code)
            for fk, fv, fkind in (
                ("orders", row.orders_count, "count"),
                ("units", row.units_sold, "count"),
                ("aov", row.aov, "currency"),
                ("rev_share", row.revenue_share_pct, "percent"),
                ("rev_growth", row.revenue_growth_pct, "percent"),
                ("prev_rev", row.previous_revenue, "currency"),
            ):
                ledger.add_supporting_value(
                    fact_id=f"branch_{idx}_{fk}",
                    cite_id=cid,
                    label_vi=f"{row.location_name} {fk}",
                    value=fv,
                    kind=fkind,  # type: ignore[arg-type]
                    source_tool="preview_business_report",
                )
            if row.revenue_growth_pct is not None:
                row_dict["revenue_growth_pct"] = _fmt_pct(row.revenue_growth_pct)
            if can_view_cost and s.cost_visibility != "RESTRICTED":
                row_dict["cogs"] = _fmt_vnd(row.cogs)
                row_dict["gross_profit"] = _fmt_vnd(row.gross_profit)
                row_dict["gross_margin_pct"] = _fmt_pct(row.gross_margin_pct)
                row_dict["profit_share_pct"] = _fmt_pct(row.profit_share_pct)
                for fk, fv, fkind in (
                    ("cogs", row.cogs, "currency"),
                    ("gp", row.gross_profit, "currency"),
                    ("gm", row.gross_margin_pct, "percent"),
                    ("pshare", row.profit_share_pct, "percent"),
                ):
                    ledger.add_supporting_value(
                        fact_id=f"branch_{idx}_{fk}",
                        cite_id=cid,
                        label_vi=f"{row.location_name} {fk}",
                        value=fv,
                        kind=fkind,  # type: ignore[arg-type]
                        source_tool="preview_business_report",
                    )
            rows_payload.append(row_dict)
        elif isinstance(row, ReportBranchProfitabilityRow):
            fid = f"prof_{idx}_gp"
            row_dict = {
                "cite_id": cid,
                "rank": row.rank,
                "location_name": row.location_name,
                "product_id": row.product_id,
                "product_name": row.product_name,
                "category": row.category,
                "quantity_sold": row.quantity_sold,
                "avg_selling_price": _fmt_vnd(row.avg_selling_price),
                "avg_cost_price": _fmt_vnd(row.avg_cost_price),
                "revenue": _fmt_vnd(row.revenue),
                "cogs": _fmt_vnd(row.cogs),
                "gross_profit": _fmt_vnd(row.gross_profit),
                "gross_margin_pct": _fmt_pct(row.gross_margin_pct),
                "margin_band": row.margin_band,
            }
            val_disp = (
                f"Doanh thu {_fmt_vnd(row.revenue)} · Lợi nhuận gộp {_fmt_vnd(row.gross_profit)} "
                f"· Biên {_fmt_pct(row.gross_margin_pct)}"
            )
            primary_val = row.gross_profit if row.gross_profit is not None else row.revenue
            ledger.add_fact(
                fact_id=fid,
                cite=_make_citation(
                    cite_id=cid,
                    fact_id=fid,
                    label_vi=f"{row.product_name} ({row.location_name})",
                    formatted_value=val_disp,
                    raw_value=primary_val,
                    kind="currency",
                    scope_label_vi=row.location_name,
                    snapshot_id=snapshot_id,
                    report_type=preview.report_type,
                    period_label=period_label,
                ),
                value=primary_val,
                kind="currency",
            )
            ledger.add_entity_label(row.product_name)
            ledger.add_entity_label(row.location_name)
            ledger.add_entity_label(row.category)
            for fk, fv, fkind in (
                ("qty", row.quantity_sold, "count"),
                ("sp", row.avg_selling_price, "currency"),
                ("cp", row.avg_cost_price, "currency"),
                ("rev", row.revenue, "currency"),
                ("cogs", row.cogs, "currency"),
                ("gm", row.gross_margin_pct, "percent"),
            ):
                ledger.add_supporting_value(
                    fact_id=f"prof_{idx}_{fk}",
                    cite_id=cid,
                    label_vi=f"{row.product_name} {fk}",
                    value=fv,
                    kind=fkind,  # type: ignore[arg-type]
                    source_tool="preview_business_report",
                )
            rows_payload.append(row_dict)
        elif isinstance(row, ReportDailyRevenueRow):
            fid = f"daily_{idx}"
            ledger.add_fact(
                fact_id=fid,
                cite=_make_citation(
                    cite_id=cid,
                    fact_id=fid,
                    label_vi=f"Ngày {row.date.isoformat()}",
                    formatted_value=f"Doanh thu {_fmt_vnd(row.revenue)} ({row.distinct_orders} đơn)",
                    raw_value=row.revenue,
                    kind="currency",
                    scope_label_vi=scope_label_vi,
                    snapshot_id=snapshot_id,
                    report_type=preview.report_type,
                    period_label=row.date.isoformat(),
                ),
                value=row.revenue,
                kind="currency",
            )
            ledger.add_supporting_value(
                fact_id=f"daily_{idx}_ord",
                cite_id=cid,
                label_vi="Số đơn",
                value=row.distinct_orders,
                kind="count",
                source_tool="preview_business_report",
            )
            ledger.add_supporting_value(
                fact_id=f"daily_{idx}_qty",
                cite_id=cid,
                label_vi="Sản lượng",
                value=row.units_sold,
                kind="count",
                source_tool="preview_business_report",
            )
            rows_payload.append(
                {
                    "cite_id": cid,
                    "date": row.date.isoformat(),
                    "revenue": _fmt_vnd(row.revenue),
                    "distinct_orders": row.distinct_orders,
                    "units_sold": row.units_sold,
                }
            )
        elif isinstance(row, ReportPeriodRevenueRow):
            fid = f"period_{idx}"
            ledger.add_fact(
                fact_id=fid,
                cite=_make_citation(
                    cite_id=cid,
                    fact_id=fid,
                    label_vi=row.period_label,
                    formatted_value=f"Doanh thu {_fmt_vnd(row.revenue)}",
                    raw_value=row.revenue,
                    kind="currency",
                    scope_label_vi=scope_label_vi,
                    snapshot_id=snapshot_id,
                    report_type=preview.report_type,
                    period_label=row.period_label,
                ),
                value=row.revenue,
                kind="currency",
            )
            for fk, fv, fkind in (
                ("ord", row.distinct_orders, "count"),
                ("qty", row.units_sold, "count"),
                ("aov", row.average_order_value, "currency"),
                ("cmp", row.comparison_revenue, "currency"),
                ("delta", row.delta_revenue_vnd, "currency"),
                ("pct", row.pct_change, "percent"),
            ):
                ledger.add_supporting_value(
                    fact_id=f"period_{idx}_{fk}",
                    cite_id=cid,
                    label_vi=f"{row.period_label} {fk}",
                    value=fv,
                    kind=fkind,  # type: ignore[arg-type]
                    source_tool="preview_business_report",
                )
            rows_payload.append(
                {
                    "cite_id": cid,
                    "period_label": row.period_label,
                    "revenue": _fmt_vnd(row.revenue),
                    "distinct_orders": row.distinct_orders,
                    "pct_change": _fmt_pct(row.pct_change),
                }
            )
        elif isinstance(row, ReportProductPerformanceRow):
            fid = f"prod_{idx}"
            ledger.add_fact(
                fact_id=fid,
                cite=_make_citation(
                    cite_id=cid,
                    fact_id=fid,
                    label_vi=row.product_name,
                    formatted_value=f"Doanh thu {_fmt_vnd(row.revenue)} · {row.units_sold} sản phẩm",
                    raw_value=row.revenue,
                    kind="currency",
                    scope_label_vi=row.category,
                    snapshot_id=snapshot_id,
                    report_type=preview.report_type,
                    period_label=period_label,
                ),
                value=row.revenue,
                kind="currency",
            )
            ledger.add_entity_label(row.product_name)
            ledger.add_entity_label(row.category)
            ledger.add_supporting_value(
                fact_id=f"prod_{idx}_qty",
                cite_id=cid,
                label_vi=row.product_name,
                value=row.units_sold,
                kind="count",
                source_tool="preview_business_report",
            )
            ledger.add_supporting_value(
                fact_id=f"prod_{idx}_ord",
                cite_id=cid,
                label_vi=row.product_name,
                value=row.distinct_orders,
                kind="count",
                source_tool="preview_business_report",
            )
            rows_payload.append(
                {
                    "cite_id": cid,
                    "product_name": row.product_name,
                    "category": row.category,
                    "revenue": _fmt_vnd(row.revenue),
                    "units_sold": row.units_sold,
                }
            )
        elif isinstance(row, ReportStorePerformanceRow):
            fid = f"store_{idx}"
            ledger.add_fact(
                fact_id=fid,
                cite=_make_citation(
                    cite_id=cid,
                    fact_id=fid,
                    label_vi=row.store_name,
                    formatted_value=f"Doanh thu {_fmt_vnd(row.revenue)} ({_fmt_pct(row.share_pct)})",
                    raw_value=row.revenue,
                    kind="currency",
                    scope_label_vi=row.store_name,
                    snapshot_id=snapshot_id,
                    report_type=preview.report_type,
                    period_label=period_label,
                ),
                value=row.revenue,
                kind="currency",
            )
            ledger.add_entity_label(row.store_name)
            for fk, fv, fkind in (
                ("share", row.share_pct, "percent"),
                ("ord", row.distinct_orders, "count"),
                ("qty", row.units_sold, "count"),
                ("prev", row.previous_revenue, "currency"),
                ("delta", row.delta_revenue_vnd, "currency"),
                ("pct", row.pct_change, "percent"),
            ):
                ledger.add_supporting_value(
                    fact_id=f"store_{idx}_{fk}",
                    cite_id=cid,
                    label_vi=f"{row.store_name} {fk}",
                    value=fv,
                    kind=fkind,  # type: ignore[arg-type]
                    source_tool="preview_business_report",
                )
            rows_payload.append(
                {
                    "cite_id": cid,
                    "store_name": row.store_name,
                    "revenue": _fmt_vnd(row.revenue),
                    "share_pct": _fmt_pct(row.share_pct),
                    "pct_change": _fmt_pct(row.pct_change),
                }
            )
        elif isinstance(row, ReportVarianceComparisonRow):
            fid = f"var_{idx}"
            ledger.add_fact(
                fact_id=fid,
                cite=_make_citation(
                    cite_id=cid,
                    fact_id=fid,
                    label_vi=f"{row.bridge_group}: {row.item_label}",
                    formatted_value=f"Chênh lệch {_fmt_vnd(row.delta_revenue_vnd)}",
                    raw_value=row.delta_revenue_vnd,
                    kind="currency",
                    scope_label_vi=scope_label_vi,
                    snapshot_id=snapshot_id,
                    report_type=preview.report_type,
                    period_label=period_label,
                ),
                value=row.delta_revenue_vnd,
                kind="currency",
            )
            ledger.add_entity_label(row.item_label)
            for fk, fv, fkind in (
                ("cur", row.current_revenue_vnd, "currency"),
                ("prev", row.previous_revenue_vnd, "currency"),
                ("pct", row.pct_change, "percent"),
                ("share", row.share_of_change_pct, "percent"),
            ):
                ledger.add_supporting_value(
                    fact_id=f"var_{idx}_{fk}",
                    cite_id=cid,
                    label_vi=row.item_label,
                    value=fv,
                    kind=fkind,  # type: ignore[arg-type]
                    source_tool="preview_business_report",
                )
            rows_payload.append(
                {
                    "cite_id": cid,
                    "bridge_group": row.bridge_group,
                    "item_label": row.item_label,
                    "current_revenue": _fmt_vnd(row.current_revenue_vnd),
                    "previous_revenue": _fmt_vnd(row.previous_revenue_vnd),
                    "delta_revenue": _fmt_vnd(row.delta_revenue_vnd),
                    "pct_change": _fmt_pct(row.pct_change),
                }
            )
        elif isinstance(row, ReportInventoryRow):
            fid = f"inv_{idx}"
            ledger.add_fact(
                fact_id=fid,
                cite=_make_citation(
                    cite_id=cid,
                    fact_id=fid,
                    label_vi=f"{row.product_name} ({row.location})",
                    formatted_value=f"Tồn {row.quantity_on_hand} / ngưỡng {row.reorder_level} ({row.stock_status_label})",
                    raw_value=row.quantity_on_hand,
                    kind="count",
                    scope_label_vi=row.location,
                    snapshot_id=snapshot_id,
                    report_type=preview.report_type,
                ),
                value=row.quantity_on_hand,
                kind="count",
            )
            ledger.add_entity_label(row.product_name)
            ledger.add_entity_label(row.location)
            ledger.add_supporting_value(
                fact_id=f"inv_{idx}_reorder",
                cite_id=cid,
                label_vi=row.product_name,
                value=row.reorder_level,
                kind="count",
                source_tool="preview_business_report",
            )
            rows_payload.append(
                {
                    "cite_id": cid,
                    "product_name": row.product_name,
                    "location": row.location,
                    "quantity_on_hand": row.quantity_on_hand,
                    "reorder_level": row.reorder_level,
                    "status": row.stock_status_label,
                }
            )
        elif isinstance(row, ReportForecastRow):
            fid = f"fc_{idx}"
            ledger.add_fact(
                fact_id=fid,
                cite=_make_citation(
                    cite_id=cid,
                    fact_id=fid,
                    label_vi=f"Dự báo ngày {row.forecast_date.isoformat()}",
                    formatted_value=_fmt_vnd(row.predicted_revenue),
                    raw_value=row.predicted_revenue,
                    kind="currency",
                    scope_label_vi="Toàn hệ thống",
                    snapshot_id=snapshot_id,
                    report_type=preview.report_type,
                    source_tool="query_scoped_forecast",
                    source_tool_label_vi="Dự báo doanh thu 7 ngày",
                    period_label=row.forecast_date.isoformat(),
                ),
                value=row.predicted_revenue,
                kind="currency",
            )
            for fk, fv in (("lo", row.lower_bound), ("hi", row.upper_bound)):
                ledger.add_supporting_value(
                    fact_id=f"fc_{idx}_{fk}",
                    cite_id=cid,
                    label_vi=row.forecast_date.isoformat(),
                    value=fv,
                    kind="currency",
                    source_tool="query_scoped_forecast",
                )
            rows_payload.append(
                {
                    "cite_id": cid,
                    "forecast_date": row.forecast_date.isoformat(),
                    "predicted_revenue": _fmt_vnd(row.predicted_revenue),
                    "lower_bound": _fmt_vnd(row.lower_bound),
                    "upper_bound": _fmt_vnd(row.upper_bound),
                }
            )
        elif isinstance(row, ReportDataQualityRow):
            fid = f"dq_{idx}"
            ledger.add_fact(
                fact_id=fid,
                cite=_make_citation(
                    cite_id=cid,
                    fact_id=fid,
                    label_vi=row.dataset_label,
                    formatted_value=f"{row.row_count} dòng · {row.compliance_label}",
                    raw_value=row.row_count,
                    kind="count",
                    scope_label_vi="Toàn hệ thống",
                    snapshot_id=snapshot_id,
                    report_type=preview.report_type,
                    source_tool="query_data_quality_and_source_trust",
                    source_tool_label_vi="Kiểm định chất lượng dữ liệu",
                ),
                value=row.row_count,
                kind="count",
            )
            ledger.add_supporting_value(
                fact_id=f"dq_{idx}_null",
                cite_id=cid,
                label_vi=row.dataset_label,
                value=row.max_null_pct,
                kind="percent",
                source_tool="query_data_quality_and_source_trust",
            )
            rows_payload.append(
                {
                    "cite_id": cid,
                    "dataset_label": row.dataset_label,
                    "row_count": row.row_count,
                    "compliance_label": row.compliance_label,
                    "max_null_pct": _fmt_pct(row.max_null_pct),
                }
            )

    return {
        "summary": summary_payload,
        "rows_shown": len(rows_payload),
        "rows": rows_payload,
        "_next_cite_num": cite_counter[0],
    }


def _enrich_trend_and_profit_products(
    settings: Settings,
    *,
    payload: ReportTrendAiRequest,
    current_user: AuthUserPublic,
    can_view_cost: bool,
    allowed_location_ids: tuple[str, ...] | None,
    scope_label_vi: str,
    snapshot_id: str,
    ledger: EvidenceLedger,
    cite_start: int,
) -> dict[str, Any]:
    """Attach bounded daily trend (<=30 pts) & top 5 high-profit / thin-margin products."""
    cite_num = cite_start
    enriched: dict[str, Any] = {}

    if payload.report_type not in _SALES_TREND_REPORT_TYPES:
        return enriched

    try:
        repo = resolve_analytics_repository(settings)
        has_direct_loc = repository_has_direct_location_ids(repo)
        ba = repo.get_business_analytics(
            start_date=payload.start_date,
            end_date=payload.end_date,
            category=payload.category,
            channel=payload.channel,
            location_id=payload.location_id if has_direct_loc else None,
            allowed_location_ids=allowed_location_ids if has_direct_loc else None,
        )
        pts = ba.daily_trend[-30:]
        if pts:
            cite_num += 1
            trend_cid = f"C{cite_num}"
            peak = max(pts, key=lambda p: p.revenue)
            trough = min(pts, key=lambda p: p.revenue)
            avg_daily = int(round(sum(p.revenue for p in pts) / len(pts)))
            mid = max(1, len(pts) // 2)
            first_half_rev = sum(p.revenue for p in pts[:mid])
            second_half_rev = sum(p.revenue for p in pts[mid:])
            half_pct = (
                _pct_delta(second_half_rev, first_half_rev) if len(pts) >= 2 else None
            )

            ledger.add_fact(
                fact_id="trend_peak_rev",
                cite=_make_citation(
                    cite_id=trend_cid,
                    fact_id="trend_peak_rev",
                    label_vi=f"Đỉnh doanh thu ngày ({peak.date.isoformat()})",
                    formatted_value=(
                        f"{_fmt_vnd(peak.revenue)} (đáy {_fmt_vnd(trough.revenue)} ngày {trough.date.isoformat()})"
                    ),
                    raw_value=peak.revenue,
                    kind="currency",
                    scope_label_vi=scope_label_vi,
                    snapshot_id=snapshot_id,
                    report_type=payload.report_type,
                    source_tool="query_deep_analytics_breakdown",
                    source_tool_label_vi="Chuỗi xu hướng doanh thu theo ngày",
                    period_label=f"{pts[0].date.isoformat()} đến {pts[-1].date.isoformat()}",
                ),
                value=peak.revenue,
                kind="currency",
            )
            for fk, fv, fkind in (
                ("trough", trough.revenue, "currency"),
                ("avg_daily", avg_daily, "currency"),
                ("first_half", first_half_rev, "currency"),
                ("second_half", second_half_rev, "currency"),
                ("half_pct", half_pct, "percent"),
                ("days_cnt", len(pts), "count"),
            ):
                ledger.add_supporting_value(
                    fact_id=f"trend_{fk}",
                    cite_id=trend_cid,
                    label_vi=f"Xu hướng theo ngày {fk}",
                    value=fv,
                    kind=fkind,  # type: ignore[arg-type]
                    source_tool="query_deep_analytics_breakdown",
                )
            for idx_p, pt in enumerate(pts):
                ledger.add_supporting_value(
                    fact_id=f"trend_pt_{idx_p}_rev",
                    cite_id=trend_cid,
                    label_vi=pt.date.isoformat(),
                    value=pt.revenue,
                    kind="currency",
                    source_tool="query_deep_analytics_breakdown",
                )
                ledger.add_supporting_value(
                    fact_id=f"trend_pt_{idx_p}_ord",
                    cite_id=trend_cid,
                    label_vi=pt.date.isoformat(),
                    value=pt.orders_count,
                    kind="count",
                    source_tool="query_deep_analytics_breakdown",
                )
                if can_view_cost and pt.total_gross_profit is not None:
                    ledger.add_supporting_value(
                        fact_id=f"trend_pt_{idx_p}_gp",
                        cite_id=trend_cid,
                        label_vi=pt.date.isoformat(),
                        value=pt.total_gross_profit,
                        kind="currency",
                        source_tool="query_deep_analytics_breakdown",
                    )

            enriched["daily_trend_summary"] = {
                "cite_id": trend_cid,
                "points_count": len(pts),
                "first_date": pts[0].date.isoformat(),
                "last_date": pts[-1].date.isoformat(),
                "average_daily_revenue": _fmt_vnd(avg_daily),
                "peak_date": peak.date.isoformat(),
                "peak_revenue": _fmt_vnd(peak.revenue),
                "trough_date": trough.date.isoformat(),
                "trough_revenue": _fmt_vnd(trough.revenue),
                "first_half_revenue": _fmt_vnd(first_half_rev),
                "second_half_revenue": _fmt_vnd(second_half_rev),
                "half_over_half_change_pct": _fmt_pct(half_pct),
            }
    except Exception:
        pass

    if can_view_cost and payload.report_type in (
        "multi_branch_consolidated",
        "branch_profitability",
    ):
        try:
            prof_filters = ReportFilterState(
                start_date=payload.start_date,
                end_date=payload.end_date,
                category=payload.category,
                channel=payload.channel,
                location_id=payload.location_id,
                product_id=payload.product_id,
                margin_band="ALL",
                q=payload.q,
            )
            prof_preview = build_branch_profitability_report(
                settings,
                prof_filters,
                page=1,
                page_size=60,
                include_all_rows=False,
                current_user=current_user,
            )
            prof_rows = [
                r
                for r in prof_preview.rows
                if isinstance(r, ReportBranchProfitabilityRow)
                and r.gross_profit is not None
                and r.gross_margin_pct is not None
            ]
            top_profit = sorted(
                prof_rows, key=lambda r: (r.gross_profit or 0, r.revenue), reverse=True
            )[:5]
            thin_margin = sorted(
                prof_rows, key=lambda r: (r.gross_margin_pct or 0.0, -(r.revenue))
            )[:5]

            def _pack_prof(
                items: list[ReportBranchProfitabilityRow], tag: str
            ) -> list[dict[str, Any]]:
                nonlocal cite_num
                out_list: list[dict[str, Any]] = []
                for idx_i, item in enumerate(items, start=1):
                    cite_num += 1
                    cid = f"C{cite_num}"
                    fid = f"{tag}_{idx_i}_gp"
                    ledger.add_fact(
                        fact_id=fid,
                        cite=_make_citation(
                            cite_id=cid,
                            fact_id=fid,
                            label_vi=f"{item.product_name} ({item.location_name})",
                            formatted_value=(
                                f"Lợi nhuận gộp {_fmt_vnd(item.gross_profit)} · Biên {_fmt_pct(item.gross_margin_pct)}"
                            ),
                            raw_value=item.gross_profit,
                            kind="currency",
                            scope_label_vi=item.location_name,
                            snapshot_id=snapshot_id,
                            report_type="branch_profitability",
                        ),
                        value=item.gross_profit,
                        kind="currency",
                    )
                    ledger.add_entity_label(item.product_name)
                    ledger.add_entity_label(item.location_name)
                    for fk, fv, fkind in (
                        ("rev", item.revenue, "currency"),
                        ("gm", item.gross_margin_pct, "percent"),
                        ("qty", item.quantity_sold, "count"),
                    ):
                        ledger.add_supporting_value(
                            fact_id=f"{tag}_{idx_i}_{fk}",
                            cite_id=cid,
                            label_vi=item.product_name,
                            value=fv,
                            kind=fkind,  # type: ignore[arg-type]
                            source_tool="preview_business_report",
                        )
                    out_list.append(
                        {
                            "cite_id": cid,
                            "location_name": item.location_name,
                            "product_name": item.product_name,
                            "revenue": _fmt_vnd(item.revenue),
                            "gross_profit": _fmt_vnd(item.gross_profit),
                            "gross_margin_pct": _fmt_pct(item.gross_margin_pct),
                            "margin_band": item.margin_band,
                        }
                    )
                return out_list

            if top_profit:
                enriched["top_profit_products"] = _pack_prof(top_profit, "top_profit")
            if thin_margin:
                enriched["thin_margin_products"] = _pack_prof(thin_margin, "thin_margin")
        except Exception:
            pass

    return enriched


def _as_clean_str_list(raw: Any, *, max_items: int = 5) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        if isinstance(item, str):
            cleaned = sanitize_assistant_prose(item).strip()
            if cleaned:
                out.append(cleaned)
        if len(out) >= max_items:
            break
    return out


def execute_report_trend_analysis(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    provider: AiProvider,
    rate_limiter: LocalAiRateLimiter,
    payload: ReportTrendAiRequest,
) -> ReportTrendAiResponse:
    """Run grounded, RBAC-scoped, cached & verifier-checked AI trend analysis on a report."""
    t_start = time.perf_counter()
    now = datetime.now(timezone.utc)

    # 1. Fail-closed RBAC + ORG-45 location scope
    ensure_user_can_access_report(current_user, payload.report_type)
    profile = resolve_sales_source_profile(settings)
    loc_scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    req_loc = (
        payload.location_id.strip()
        if payload.location_id and payload.location_id.strip()
        else None
    )
    if req_loc:
        assert_location_id_permitted(loc_scope, req_loc)

    is_scoped_restricted = loc_scope.enforced and not loc_scope.has_all_access
    if is_scoped_restricted and not loc_scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    can_view_cost = user_can_view_cost(current_user)
    scope_label_vi = _resolve_scope_label_vi(
        settings,
        source_namespace=profile.source_namespace,
        requested_location_id=req_loc,
        is_scoped_restricted=is_scoped_restricted,
        allowed_location_public_ids=loc_scope.allowed_location_public_ids,
    )

    # 2. Build authoritative deterministic report preview (bounded <= 25 rows)
    preview = build_report_preview(
        settings,
        report_type=payload.report_type,
        start_date=payload.start_date,
        end_date=payload.end_date,
        category=payload.category,
        channel=payload.channel,
        product_id=payload.product_id,
        location_id=req_loc,
        location=payload.location,
        grain=payload.grain,
        compare_mode=payload.compare_mode,
        stock_level=payload.stock_level,
        status=payload.status,
        margin_band=payload.margin_band,
        q=payload.q,
        page=1,
        page_size=25,
        include_all_rows=False,
        current_user=current_user,
    )
    snapshot_id = _extract_snapshot_id(preview)

    mode_questions = (
        _MODE_QUESTIONS_SCOPED_VI if is_scoped_restricted else _MODE_QUESTIONS_VI
    )
    effective_question = (
        payload.custom_question
        if payload.analysis_mode == "custom" and payload.custom_question
        else mode_questions[payload.analysis_mode]
    )

    def _record_trace_safe(
        *,
        outcome_status: str,
        verification_status: str | None,
        cache_hit: bool,
        provider_called: bool,
        citations_count: int,
    ) -> None:
        if not settings.database_url.strip():
            return
        try:
            with session_scope(settings) as session:
                p_map, _ = ensure_default_prompts_and_governance_in_tx(
                    session,
                    source_namespace=profile.source_namespace,
                    provider=provider,
                    actor_user_id=current_user.id,
                )
                record_request_trace_in_tx(
                    session,
                    source_namespace=profile.source_namespace,
                    owner_user_id=current_user.id,
                    surface="INSIGHT_SUMMARY",
                    conversation_public_id=None,
                    prompt_version=p_map.get("INSIGHT_SUMMARY"),
                    provider_name=provider.provider_name if provider_called else None,
                    model_name=provider.model_name if provider_called else None,
                    snapshot_id=snapshot_id,
                    raw_question=f"[REPORT_TREND_AI:{payload.report_type}:{payload.analysis_mode}] {effective_question}",
                    outcome_status=outcome_status,
                    verification_status=verification_status,
                    cache_hit=cache_hit,
                    provider_called=provider_called,
                    latency_ms=max(1, int(round((time.perf_counter() - t_start) * 1000))),
                    tool_calls_count=1,
                    citations_count=citations_count,
                    telemetry=read_provider_usage_telemetry(provider) if provider_called else None,
                )
                session.commit()
        except Exception:
            pass

    # 3. Zero-row guard -> 0 LLM call!
    if preview.summary.total_rows == 0:
        _record_trace_safe(
            outcome_status="ABSTAINED",
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            cache_hit=False,
            provider_called=False,
            citations_count=0,
        )
        return ReportTrendAiResponse(
            status="NO_DATA",
            analysis_mode=payload.analysis_mode,
            report_type=payload.report_type,
            report_title=preview.report_title,
            scope_label_vi=scope_label_vi,
            headline_vi=(
                "Không có bản ghi nào khớp với bộ lọc hiện tại nên hệ thống không chạy phân tích AI."
            ),
            recommended_actions=[
                "Mở rộng khoảng ngày lọc hoặc đặt lại bộ lọc danh mục, chi nhánh để có dữ liệu đối chiếu."
            ],
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            verification_summary_vi="Không phát sinh lượt gọi AI do tập dữ liệu báo cáo đang trống.",
            citations=[],
            disclaimer=_REPORT_TREND_DISCLAIMER,
            snapshot_id=snapshot_id,
            snapshot_token=preview.snapshot_token,
            cached=False,
            generated_at=now,
        )

    # 4. Pre-generation abstain guard with dynamic profit-ledger unlock -> 0 LLM call if blocked!
    has_profit_evidence = bool(
        can_view_cost
        and preview.summary.cost_visibility != "RESTRICTED"
        and (
            preview.summary.total_gross_profit is not None
            or preview.summary.gross_margin_pct is not None
            or payload.report_type in ("multi_branch_consolidated", "branch_profitability")
        )
    )
    abstain_decision = evaluate_pre_generation_abstain(
        effective_question,
        has_profit_evidence=has_profit_evidence,
    )
    if abstain_decision.should_abstain:
        _record_trace_safe(
            outcome_status="ABSTAINED",
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            cache_hit=False,
            provider_called=False,
            citations_count=0,
        )
        return ReportTrendAiResponse(
            status="ABSTAINED",
            analysis_mode=payload.analysis_mode,
            report_type=payload.report_type,
            report_title=preview.report_title,
            scope_label_vi=scope_label_vi,
            headline_vi=abstain_decision.reason_vi,
            margin_and_risk_notes=[abstain_decision.reason_vi],
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            verification_summary_vi="Đã từ chối suy đoán ngoài phạm vi dữ liệu hệ thống (0 lượt gọi AI).",
            citations=[],
            disclaimer=_REPORT_TREND_DISCLAIMER,
            snapshot_id=snapshot_id,
            snapshot_token=preview.snapshot_token,
            cached=False,
            generated_at=now,
        )

    # 5. Cache lookup & LLMOps / Tenant Quota check
    cache_key: str | None = None
    perms_hash = ""
    loc_scope_hash = ""
    prompt_ver_id: int | None = None
    cache_enabled = False
    cache_ttl_seconds = 900

    canonical_scope_json = json.dumps(
        {
            "report_type": payload.report_type,
            "filters": json.loads(preview.applied_filters.model_dump_json(exclude_none=True)),
            "mode": payload.analysis_mode,
        },
        ensure_ascii=False,
        sort_keys=True,
    )

    if settings.database_url.strip():
        try:
            with session_scope(settings) as session:
                t_ctx = resolve_execution_tenant_context(
                    session,
                    settings=settings,
                    current_user=current_user,
                )
                p_map, g_pol = ensure_default_prompts_and_governance_in_tx(
                    session,
                    source_namespace=profile.source_namespace,
                    provider=provider,
                    actor_user_id=current_user.id,
                )
                insight_prompt = p_map.get("INSIGHT_SUMMARY")
                prompt_ver_id = insight_prompt.id if insight_prompt else None
                cache_enabled = bool(g_pol.cache_enabled)
                cache_ttl_seconds = int(g_pol.cache_ttl_seconds)

                perms_hash, loc_scope_hash = build_scope_security_hashes_in_tx(
                    session,
                    current_user=current_user,
                    loc_scope=loc_scope,
                    source_namespace=profile.source_namespace,
                )
                cache_key = build_scoped_cache_key(
                    source_namespace=profile.source_namespace,
                    surface="INSIGHT_SUMMARY",
                    owner_user_id=current_user.id,
                    permissions_hash=perms_hash,
                    location_scope_hash=loc_scope_hash,
                    prompt_version_id=prompt_ver_id,
                    model_name=provider.model_name,
                    snapshot_id=snapshot_id,
                    source_fingerprint=preview.snapshot_token,
                    active_suite_id="report_trend_v5",
                    normalized_question=effective_question,
                    canonical_scope_json=canonical_scope_json,
                    extra_flags_sig=f"REPORT_TREND_AI|mode={payload.analysis_mode}|cost={int(can_view_cost)}",
                    tenant_context_key=t_ctx.tenant_public_id,
                )
                if cache_enabled:
                    cached_dict = lookup_valid_cache_entry_in_tx(
                        session,
                        cache_key_sha256=cache_key,
                        source_namespace=profile.source_namespace,
                        owner_user_id=current_user.id,
                        permissions_hash=perms_hash,
                        location_scope_hash=loc_scope_hash,
                        snapshot_id=snapshot_id,
                        source_fingerprint=preview.snapshot_token,
                        prompt_version_id=prompt_ver_id,
                        now=now,
                    )
                    if cached_dict is not None:
                        record_request_trace_in_tx(
                            session,
                            source_namespace=profile.source_namespace,
                            owner_user_id=current_user.id,
                            surface="INSIGHT_SUMMARY",
                            prompt_version=insight_prompt,
                            provider_name=provider.provider_name,
                            model_name=provider.model_name,
                            snapshot_id=snapshot_id,
                            raw_question=f"[REPORT_TREND_AI:{payload.report_type}:{payload.analysis_mode}] {effective_question}",
                            outcome_status="CACHE_HIT",
                            verification_status=str(
                                cached_dict.get("verification_status", "VERIFIED_GROUNDED")
                            ),
                            cache_hit=True,
                            provider_called=False,
                            latency_ms=max(
                                1, int(round((time.perf_counter() - t_start) * 1000))
                            ),
                            tool_calls_count=1,
                            citations_count=len(cached_dict.get("citations") or []),
                        )
                        session.commit()
                        return ReportTrendAiResponse.model_validate(
                            {**cached_dict, "cached": True}
                        )

                # Cache miss -> enforce tenant & LLMOps quota
                enforce_tenant_quota(
                    session,
                    tenant_ctx=t_ctx,
                    resource_kind="ai_request",
                )
                allowed_q, q_reason = check_quota_and_budget_in_tx(
                    session,
                    source_namespace=profile.source_namespace,
                    owner_user_id=current_user.id,
                    policy=g_pol,
                    now=now,
                )
                if not allowed_q:
                    record_request_trace_in_tx(
                        session,
                        source_namespace=profile.source_namespace,
                        owner_user_id=current_user.id,
                        surface="INSIGHT_SUMMARY",
                        prompt_version=insight_prompt,
                        snapshot_id=snapshot_id,
                        raw_question=f"[REPORT_TREND_AI:{payload.report_type}] {effective_question}",
                        outcome_status="QUOTA_EXCEEDED",
                        verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
                        cache_hit=False,
                        provider_called=False,
                        latency_ms=max(1, int(round((time.perf_counter() - t_start) * 1000))),
                    )
                    session.commit()
                    raise AiQuotaExceededError(q_reason)
                session.commit()
        except AiQuotaExceededError:
            raise
        except AppServiceError:
            raise
        except Exception:
            pass

    # 6. Build EvidenceLedger + Grounded Facts Bundle
    ledger = EvidenceLedger()
    facts_bundle = _register_preview_into_ledger(
        preview,
        can_view_cost=can_view_cost,
        scope_label_vi=scope_label_vi,
        snapshot_id=snapshot_id,
        ledger=ledger,
    )
    next_cite = int(facts_bundle.pop("_next_cite_num", 0))
    enriched = _enrich_trend_and_profit_products(
        settings,
        payload=payload,
        current_user=current_user,
        can_view_cost=can_view_cost,
        allowed_location_ids=(
            loc_scope.allowed_location_public_ids if is_scoped_restricted else None
        ),
        scope_label_vi=scope_label_vi,
        snapshot_id=snapshot_id,
        ledger=ledger,
        cite_start=next_cite,
    )
    facts_bundle.update(enriched)

    # 7. Check provider readiness & rate limit
    provider_status = provider.get_status()
    if not provider_status.can_generate:
        _record_trace_safe(
            outcome_status="PROVIDER_UNAVAILABLE",
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            cache_hit=False,
            provider_called=False,
            citations_count=len(ledger.citations[:6]),
        )
        return ReportTrendAiResponse(
            status="PROVIDER_UNAVAILABLE",
            analysis_mode=payload.analysis_mode,
            report_type=payload.report_type,
            report_title=preview.report_title,
            scope_label_vi=scope_label_vi,
            headline_vi=(
                "Dịch vụ phân tích AI hiện chưa sẵn sàng. Bạn vẫn có thể xem đầy đủ bảng số liệu đối chiếu và tải tệp báo cáo."
            ),
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            verification_summary_vi=provider_status.message,
            citations=list(ledger.citations[:6]),
            disclaimer=_REPORT_TREND_DISCLAIMER,
            snapshot_id=snapshot_id,
            snapshot_token=preview.snapshot_token,
            cached=False,
            generated_at=now,
        )

    # 8. Build grounded prompt & call Gemini under exclusive rate-limited slot
    user_prompt = (
        f"CHẾ ĐỘ PHÂN TÍCH: {payload.analysis_mode}\n"
        f"YÊU CẦU NGƯỜI DÙNG: {effective_question}\n"
        f"PHẠM VI DỮ LIỆU: {scope_label_vi}\n"
        f"QUYỀN XEM GIÁ VỐN & LỢI NHUẬN: {'CÓ' if has_profit_evidence else 'KHÔNG'}\n"
        "<GROUNDED_REPORT_FACTS_JSON>\n"
        f"{json.dumps(facts_bundle, ensure_ascii=False, indent=2)}\n"
        "</GROUNDED_REPORT_FACTS_JSON>\n"
        "Hãy trả về duy nhất một đối tượng JSON theo đúng schema yêu cầu."
    )

    try:
        with rate_limiter.acquire():
            raw_output = provider.generate_insight(
                _REPORT_TREND_SYSTEM_INSTRUCTION,
                user_prompt,
            )
    except AiProviderTimeoutError:
        _record_trace_safe(
            outcome_status="PROVIDER_TIMEOUT",
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            cache_hit=False,
            provider_called=True,
            citations_count=len(ledger.citations[:6]),
        )
        return ReportTrendAiResponse(
            status="PROVIDER_UNAVAILABLE",
            analysis_mode=payload.analysis_mode,
            report_type=payload.report_type,
            report_title=preview.report_title,
            scope_label_vi=scope_label_vi,
            headline_vi=(
                "Dịch vụ AI phản hồi quá thời gian chờ. Vui lòng thử lại sau ít giây hoặc xem trực tiếp bảng số liệu báo cáo."
            ),
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            verification_summary_vi="Quá thời gian chờ phản hồi từ dịch vụ AI.",
            citations=list(ledger.citations[:6]),
            disclaimer=_REPORT_TREND_DISCLAIMER,
            snapshot_id=snapshot_id,
            snapshot_token=preview.snapshot_token,
            cached=False,
            generated_at=now,
        )
    except AiProviderError:
        _record_trace_safe(
            outcome_status="PROVIDER_ERROR",
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            cache_hit=False,
            provider_called=True,
            citations_count=len(ledger.citations[:6]),
        )
        return ReportTrendAiResponse(
            status="PROVIDER_UNAVAILABLE",
            analysis_mode=payload.analysis_mode,
            report_type=payload.report_type,
            report_title=preview.report_title,
            scope_label_vi=scope_label_vi,
            headline_vi=(
                "Dịch vụ phân tích AI tạm thời gián đoạn. Các số liệu bảng báo cáo và tính năng xuất tệp vẫn hoạt động bình thường."
            ),
            verification_status="ABSTAINED_INSUFFICIENT_EVIDENCE",
            verification_summary_vi="Lỗi kết nối dịch vụ AI khi phân tích báo cáo.",
            citations=list(ledger.citations[:6]),
            disclaimer=_REPORT_TREND_DISCLAIMER,
            snapshot_id=snapshot_id,
            snapshot_token=preview.snapshot_token,
            cached=False,
            generated_at=now,
        )

    # 9. Parse structured JSON & verify every numeric claim against EvidenceLedger
    parsed = extract_structured_llm_payload(raw_output)
    headline_raw = str(
        parsed.get("headline_vi") or parsed.get("answer_text") or ""
    ).strip()
    headline_clean = sanitize_assistant_prose(headline_raw)
    key_trends = _as_clean_str_list(parsed.get("key_trends"), max_items=5)
    branch_highlights = _as_clean_str_list(parsed.get("branch_highlights"), max_items=5)
    margin_notes = _as_clean_str_list(parsed.get("margin_and_risk_notes"), max_items=4)
    actions = _as_clean_str_list(parsed.get("recommended_actions"), max_items=4)
    raw_cited = parsed.get("cited_ids")
    cited_ids_model = (
        [str(c).strip() for c in raw_cited if isinstance(c, str) and c.strip()]
        if isinstance(raw_cited, list)
        else []
    )

    combined_sections = "\n".join(
        [
            headline_clean,
            *key_trends,
            *branch_highlights,
            *margin_notes,
            *actions,
        ]
    ).strip()
    if not combined_sections:
        combined_sections = sanitize_assistant_prose(raw_output)
        headline_clean = combined_sections

    verified_text, verification_status, verification_report, selected_citations = (
        verify_grounded_assistant_output(
            raw_answer_text=combined_sections,
            ledger=ledger,
            cited_ids_from_model=cited_ids_model,
            question=effective_question,
        )
    )

    if verification_status == "NUMERIC_MISMATCH_BLOCKED":
        headline_clean = verified_text
        key_trends = []
        branch_highlights = []
        margin_notes = list(abstain_decision.partial_unavailability_notes)
        actions = [
            "Đối chiếu trực tiếp bảng số liệu và danh sách dẫn chứng bên dưới hoặc thử chạy lại chế độ phân tích khác."
        ]
    else:
        if abstain_decision.partial_unavailability_notes:
            for note in abstain_decision.partial_unavailability_notes:
                if note not in margin_notes:
                    margin_notes.append(note)

    response = ReportTrendAiResponse(
        status="OK",
        analysis_mode=payload.analysis_mode,
        report_type=payload.report_type,
        report_title=preview.report_title,
        scope_label_vi=scope_label_vi,
        headline_vi=headline_clean,
        key_trends=key_trends,
        branch_highlights=branch_highlights,
        margin_and_risk_notes=margin_notes,
        recommended_actions=actions,
        verification_status=verification_status,
        verification_summary_vi=verification_report.summary_vi,
        citations=selected_citations,
        disclaimer=_REPORT_TREND_DISCLAIMER,
        snapshot_id=snapshot_id,
        snapshot_token=preview.snapshot_token,
        cached=False,
        generated_at=now,
    )

    # 10. Persist verified cache entry + audit trace
    if settings.database_url.strip():
        try:
            with session_scope(settings) as session:
                p_map, _ = ensure_default_prompts_and_governance_in_tx(
                    session,
                    source_namespace=profile.source_namespace,
                    provider=provider,
                    actor_user_id=current_user.id,
                )
                if (
                    cache_enabled
                    and cache_key is not None
                    and verification_status == "VERIFIED_GROUNDED"
                ):
                    store_cache_entry_in_tx(
                        session,
                        cache_key_sha256=cache_key,
                        source_namespace=profile.source_namespace,
                        surface="INSIGHT_SUMMARY",
                        owner_user_id=current_user.id,
                        permissions_hash=perms_hash,
                        location_scope_hash=loc_scope_hash,
                        prompt_version_id=prompt_ver_id,
                        model_name=provider.model_name,
                        snapshot_id=snapshot_id,
                        source_fingerprint=preview.snapshot_token,
                        payload_dict=response.model_dump(mode="json"),
                        cache_ttl_seconds=cache_ttl_seconds,
                        retention_days=30,
                        now=now,
                    )
                record_request_trace_in_tx(
                    session,
                    source_namespace=profile.source_namespace,
                    owner_user_id=current_user.id,
                    surface="INSIGHT_SUMMARY",
                    prompt_version=p_map.get("INSIGHT_SUMMARY"),
                    provider_name=provider.provider_name,
                    model_name=provider.model_name,
                    snapshot_id=snapshot_id,
                    raw_question=f"[REPORT_TREND_AI:{payload.report_type}:{payload.analysis_mode}] {effective_question}",
                    outcome_status="ANSWERED",
                    verification_status=verification_status,
                    cache_hit=False,
                    provider_called=True,
                    latency_ms=max(1, int(round((time.perf_counter() - t_start) * 1000))),
                    tool_calls_count=1,
                    citations_count=len(selected_citations),
                    telemetry=read_provider_usage_telemetry(provider),
                )
                session.commit()
        except Exception:
            pass

    return response
