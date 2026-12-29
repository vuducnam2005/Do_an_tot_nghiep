from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
import json
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import func, select

from app.ai.context_builder import _project_report_row, sanitize_context_label
from app.ai.conversational_schemas import (
    AssistantChartDraft,
    AssistantChartPoint,
    AssistantCitationItem,
    AssistantOriginSurface,
    AssistantReportDraft,
    AssistantReportDraftColumn,
    AssistantScopeState,
    AssistantToolCallAudit,
    AssistantToolCatalogItem,
    AssistantToolCatalogResponse,
    AssistantToolId,
)
from app.ai.knowledge_schemas import AssistantDocumentCitationItem, KnowledgeDocType
from app.ai.knowledge_service import (
    build_safe_untrusted_excerpt_for_llm,
    search_accessible_knowledge_in_tx,
)
from app.ai.live_ops_tools import (
    run_live_inventory_and_product_lookup,
    run_live_sales_and_products_snapshot,
    run_online_orders_reviews_and_cskh,
    run_purchasing_and_cashflow_overview,
)
from app.ai.question_scope import (
    DEFAULT_PERIOD_DAYS,
    QuestionPlace,
    asks_about_every_store,
    fold,
    period_named_in,
    stores_named_in,
)
from app.ai.verifier import EvidenceLedger, numbers_in_text
from app.core.config import Settings
from app.core.errors import AppServiceError, LocationAccessDeniedError
from app.data_pipeline.schemas import DataClassification
from app.db.session import session_scope
from app.ml.registry_service import get_forecast_monitoring
from app.ml.scoped import ScopedForecastRepository
from app.modules.alerts.service import get_inbox_summary
from app.modules.analytics.deep_service import query_deep_analytics
from app.modules.analytics.profit_overview import get_profit_overview
from app.modules.analytics.profit_schemas import ProfitFigures
from app.modules.analytics.reports_schemas import ReportType
from app.modules.analytics.reports_service import (
    build_report_preview,
    ensure_user_can_access_report,
)
from app.modules.analytics.repository import resolve_analytics_repository
from app.modules.auth.schemas import AuthUserPublic
from app.modules.health.service import get_business_health_overview
from app.modules.metrics.schemas import (
    ALL_METRIC_IDS,
    MetricCompareMode,
    MetricGrain,
    MetricId,
    MetricQueryFilters,
    MetricQueryRequest,
)
from app.modules.metrics.service import execute_metric_query
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope,
)
from app.modules.organization.models import OrgChannelLocationMapping
from app.modules.organization.service import compute_branch_performance
from app.modules.quality.service import get_quality_overview
from app.modules.recommendations.policy_board import get_policy_board
from app.modules.recommendations.policy_schemas import PolicyLane
from app.modules.recommendations.service import build_forecast_context_summary
from app.modules.sales.models import SalesImportMappingProfile
from app.modules.sales.profiles import resolve_sales_source_profile

MAX_TOOL_CALLS_PER_TURN = 5
MAX_LLM_ROUNDS_PER_TURN = 2
MAX_TOOL_FACTS_JSON_CHARS = 28_000


def _fmt_vnd(amount: int | float | None, currency: str = "VND") -> str:
    if amount is None:
        return "Chưa xác định"
    rounded = int(round(float(amount)))
    formatted = f"{rounded:,}".replace(",", ".")
    return f"{formatted} ₫" if currency == "VND" else f"{formatted} {currency}"


def _fmt_int(val: int | float | None, suffix: str = "") -> str:
    if val is None:
        return "Chưa xác định"
    rounded = int(round(float(val)))
    formatted = f"{rounded:,}".replace(",", ".")
    return f"{formatted}{(' ' + suffix) if suffix else ''}"


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "Chưa xác định"
    return f"{val:.2f}%".replace(".", ",")


def _fmt_period(start: date | None, end: date | None) -> str:
    if start and end:
        return f"{start.strftime('%d/%m/%Y')} – {end.strftime('%d/%m/%Y')}"
    if start:
        return f"Từ {start.strftime('%d/%m/%Y')}"
    if end:
        return f"Đến {end.strftime('%d/%m/%Y')}"
    return "Toàn kỳ dữ liệu hiện hành"


# --- Strict Pydantic Input Schemas (extra="forbid", zero SQL/code fields) ---


class MetricToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric_ids: list[MetricId] = Field(default_factory=lambda: list(ALL_METRIC_IDS))
    grain: MetricGrain = "day"
    compare_mode: MetricCompareMode = "none"
    start_date: date | None = None
    end_date: date | None = None
    category: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=120)
    channel: str | None = Field(default=None, max_length=120)
    location_id: str | None = Field(default=None, max_length=40)


class DeepAnalyticsToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    focus_dimension: Literal["products", "categories", "branches", "variance_bridge"] = (
        "products"
    )
    grain: MetricGrain = "day"
    compare_mode: MetricCompareMode = "previous_period"
    start_date: date | None = None
    end_date: date | None = None
    category: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=120)
    channel: str | None = Field(default=None, max_length=120)
    location_id: str | None = Field(default=None, max_length=40)


class ReportPreviewToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_type: ReportType = "daily_revenue"
    grain: MetricGrain | None = None
    compare_mode: MetricCompareMode = "none"
    start_date: date | None = None
    end_date: date | None = None
    category: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=120)
    channel: str | None = Field(default=None, max_length=120)
    location_id: str | None = Field(default=None, max_length=40)


class ScopedForecastToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scope_type: Literal["overall", "category", "product", "location"] = "overall"
    target_metric: Literal["revenue", "quantity", "order_count"] = "revenue"
    horizon: Literal[7, 14, 30] = 7
    category: str | None = Field(default=None, max_length=120)
    product_id: str | None = Field(default=None, max_length=120)
    location_id: str | None = Field(default=None, max_length=40)


class DataQualityTrustToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_mapping_governance: bool = True


class KnowledgeSearchToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=2, max_length=240)
    top_k: int = Field(default=3, ge=1, le=5)
    doc_type: KnowledgeDocType | None = None
    location_id: str | None = Field(default=None, max_length=40)


class ForecastMonitoringToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    include_open_alerts: bool = True
    horizon: Literal[7, 14, 30] = 7
    location_id: str | None = Field(default=None, max_length=40)


class CustomerSegmentsToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_days: Literal[90, 180, 365, 730] = 365
    as_of_date: date | None = None
    location_id: str | None = Field(default=None, max_length=40)


class MarketingCampaignsToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    as_of_date: date | None = None
    location_id: str | None = Field(default=None, max_length=40)


class ProductRecommendationsToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    as_of_date: date | None = None
    location_id: str | None = Field(default=None, max_length=40)


class CausalImpactToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    location_id: str | None = Field(default=None, max_length=40)


class ProfitabilityOverviewToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_date: date | None = None
    end_date: date | None = None
    location_id: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=120)


class BusinessHealthToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window_days: Literal[7, 30, 90] = 30
    start_date: date | None = None
    end_date: date | None = None
    location_id: str | None = Field(default=None, max_length=40)


class OpenDecisionsToolArgs(BaseModel):
    """Arguments for `query_open_decisions`."""

    model_config = ConfigDict(extra="forbid")

    location_id: str | None = Field(default=None, max_length=40)


class LiveSalesProductsToolArgs(BaseModel):
    """Arguments for `query_live_sales_and_products_snapshot`."""

    model_config = ConfigDict(extra="forbid")

    start_date: date | None = None
    end_date: date | None = None
    location_id: str | None = Field(default=None, max_length=40)
    category: str | None = Field(default=None, max_length=120)


class LiveInventoryLookupToolArgs(BaseModel):
    """Arguments for `query_live_inventory_and_product_lookup`."""

    model_config = ConfigDict(extra="forbid")

    location_id: str | None = Field(default=None, max_length=40)
    search_query: str | None = Field(default=None, max_length=240)


class PurchasingCashflowToolArgs(BaseModel):
    """Arguments for `query_purchasing_and_cashflow_overview`."""

    model_config = ConfigDict(extra="forbid")

    start_date: date | None = None
    end_date: date | None = None
    location_id: str | None = Field(default=None, max_length=40)


class OnlineOrdersReviewsCskhToolArgs(BaseModel):
    """Arguments for `query_online_orders_reviews_and_cskh`."""

    model_config = ConfigDict(extra="forbid")

    start_date: date | None = None
    end_date: date | None = None
    location_id: str | None = Field(default=None, max_length=40)


# What each lane of the decision board is called when the assistant talks about it
_DECISION_LANE_LABELS_VI: dict[PolicyLane, str] = {
    "RESTOCK": "Cần nhập hoặc bổ sung gấp",
    "TRANSFER": "Điều chuyển từ kho tổng",
    "CLEAR_STOCK": "Xả tồn và hàng sắp hết hạn",
    "REVIEW_PRICE": "Rà soát giá bán và biên lãi",
}


@dataclass(frozen=True)
class _ToolSpec:
    tool_id: AssistantToolId
    display_name_vi: str
    description_vi: str
    required_permissions: tuple[str, ...]
    requires_all_locations_scope: bool
    args_model: type[BaseModel]


ALLOWLISTED_TOOL_SPECS: dict[AssistantToolId, _ToolSpec] = {
    "query_semantic_metrics": _ToolSpec(
        tool_id="query_semantic_metrics",
        display_name_vi="Tra cứu chỉ số kinh doanh chuẩn",
        description_vi=(
            "Đọc tổng doanh thu, số đơn hàng duy nhất, sản lượng bán và giá trị đơn bình quân theo ngày/tuần/tháng/năm kèm so sánh kỳ."
        ),
        required_permissions=("analytics:view",),
        requires_all_locations_scope=False,
        args_model=MetricToolArgs,
    ),
    "query_deep_analytics_breakdown": _ToolSpec(
        tool_id="query_deep_analytics_breakdown",
        display_name_vi="Phân tích chuyên sâu sản phẩm, danh mục, chi nhánh & biến động",
        description_vi=(
            "Đọc xếp hạng mặt hàng chủ lực, cơ cấu ngành hàng, hiệu suất cửa hàng và cầu nối số học Giá – Lượng."
        ),
        required_permissions=("analytics:view",),
        requires_all_locations_scope=False,
        args_model=DeepAnalyticsToolArgs,
    ),
    "preview_business_report": _ToolSpec(
        tool_id="preview_business_report",
        display_name_vi="Xem trước báo cáo kinh doanh chuẩn",
        description_vi=(
            "Đọc dữ liệu tổng hợp và tạo bản nháp báo cáo có kiểm soát từ 8 mẫu báo cáo kinh doanh."
        ),
        required_permissions=("analytics:view",),
        requires_all_locations_scope=False,
        args_model=ReportPreviewToolArgs,
    ),
    "query_scoped_forecast": _ToolSpec(
        tool_id="query_scoped_forecast",
        display_name_vi="Tra cứu dự báo nhu cầu & sai số đánh giá",
        description_vi=(
            "Đọc dự báo 7/14/30 ngày theo toàn chuỗi, danh mục, mặt hàng hoặc chi nhánh kèm tỷ lệ sai số đánh giá thực nghiệm."
        ),
        required_permissions=("forecasting:view",),
        requires_all_locations_scope=False,
        args_model=ScopedForecastToolArgs,
    ),
    "query_data_quality_and_source_trust": _ToolSpec(
        tool_id="query_data_quality_and_source_trust",
        display_name_vi="Kiểm tra chất lượng dữ liệu & độ tin cậy ánh xạ nguồn",
        description_vi=(
            "Đọc điểm chất lượng 4 tiêu chí, trạng thái độ mới dữ liệu, hợp đồng dữ liệu và tỷ lệ ánh xạ kênh bán sang cửa hàng."
        ),
        required_permissions=("data_quality:view",),
        requires_all_locations_scope=True,
        args_model=DataQualityTrustToolArgs,
    ),
    "search_governed_knowledge_docs": _ToolSpec(
        tool_id="search_governed_knowledge_docs",
        display_name_vi="Tra cứu từ điển nghiệp vụ & tài liệu quy chuẩn",
        description_vi=(
            "Tìm kiếm đoạn trích dẫn theo phiên bản, số trang và đề mục trong kho tài liệu nghiệp vụ được phân quyền cho tài khoản hiện tại."
        ),
        required_permissions=("knowledge:view",),
        requires_all_locations_scope=False,
        args_model=KnowledgeSearchToolArgs,
    ),
    "query_forecast_and_anomaly_monitoring": _ToolSpec(
        tool_id="query_forecast_and_anomaly_monitoring",
        display_name_vi="Giám sát độ ổn định dự báo, sai lệch dữ liệu & cảnh báo vận hành",
        description_vi=(
            "Đọc trạng thái trôi lệch dự báo sau mốc chốt, độ tươi dữ liệu và số cảnh báo vận hành chưa xử lý trong phạm vi chi nhánh được cấp quyền."
        ),
        required_permissions=("forecasting:view", "anomalies:view"),
        requires_all_locations_scope=False,
        args_model=ForecastMonitoringToolArgs,
    ),
    "query_customer_segments_overview": _ToolSpec(
        tool_id="query_customer_segments_overview",
        display_name_vi="Tổng hợp phân nhóm khách hàng & tỷ lệ mua lặp lại (đã ẩn danh)",
        description_vi=(
            "Đọc thống kê tổng hợp về độ phủ đơn khách lẻ không định danh so với đơn có mã khách hàng, tỷ lệ khách quay lại và cơ cấu nhóm sức mua (tuyệt đối không đọc thông tin cá nhân)."
        ),
        required_permissions=("customers:view",),
        requires_all_locations_scope=False,
        args_model=CustomerSegmentsToolArgs,
    ),
    "query_marketing_campaigns_overview": _ToolSpec(
        tool_id="query_marketing_campaigns_overview",
        display_name_vi="Tổng hợp chiến dịch khuyến mãi & hiệu quả quan sát",
        description_vi=(
            "Đọc số chiến dịch đang hoạt động, tỷ lệ đơn áp dụng mã ưu đãi, tổng chiết khấu đã cấp, doanh thu thuần sau hoàn trả và đóng góp biên lợi nhuận gộp quan sát (không suy diễn nhân quả)."
        ),
        required_permissions=("marketing:view",),
        requires_all_locations_scope=False,
        args_model=MarketingCampaignsToolArgs,
    ),
    "query_product_recommendations_overview": _ToolSpec(
        tool_id="query_product_recommendations_overview",
        display_name_vi="Tổng hợp luật mua kèm giỏ hàng & gợi ý sản phẩm",
        description_vi=(
            "Đọc số hóa đơn mua nhiều mặt hàng, số luật mua kèm hợp lệ, cặp sản phẩm đồng xuất hiện mạnh nhất và kết quả kiểm định tách mốc thời gian (0 thông tin cá nhân, chưa mua/bán tự động)."
        ),
        required_permissions=("recommender:view",),
        requires_all_locations_scope=False,
        args_model=ProductRecommendationsToolArgs,
    ),
    "query_causal_impact_overview": _ToolSpec(
        tool_id="query_causal_impact_overview",
        display_name_vi="Tổng hợp thử nghiệm đối chứng & đánh giá tác động",
        description_vi=(
            "Đọc tổng số nghiên cứu thử nghiệm ngẫu nhiên và đối chiếu có nhóm đối chứng, ước lượng điểm và khoảng ước lượng đúng phương pháp (không dùng dải dự báo làm khoảng tin cậy tác động, 0 thông tin cá nhân)."
        ),
        required_permissions=("experiments:view",),
        requires_all_locations_scope=False,
        args_model=CausalImpactToolArgs,
    ),
    "query_profitability_overview": _ToolSpec(
        tool_id="query_profitability_overview",
        display_name_vi="Phân tích giá vốn, lợi nhuận gộp & biên lãi theo chi nhánh/sản phẩm",
        description_vi=(
            "Đọc doanh thu, giá vốn, lợi nhuận gộp, biên lợi nhuận gộp theo từng chi nhánh và danh sách mặt hàng lãi cao, biên mỏng hoặc bán lỗ trong phạm vi được phân quyền."
        ),
        required_permissions=("analytics:view", "finance:view_cost"),
        requires_all_locations_scope=False,
        args_model=ProfitabilityOverviewToolArgs,
    ),
    "analyze_business_health": _ToolSpec(
        tool_id="analyze_business_health",
        display_name_vi="Chấm điểm sức khỏe doanh nghiệp & chi nhánh 6 trụ cột",
        description_vi=(
            "Đọc điểm sức khỏe định lượng 0–100, xếp hạng sức khỏe, điểm chi tiết 6 trụ cột bán lẻ, bảng so sánh sức khỏe chi nhánh và các tín hiệu rủi ro ưu tiên."
        ),
        required_permissions=("analytics:view",),
        requires_all_locations_scope=False,
        args_model=BusinessHealthToolArgs,
    ),
    "query_open_decisions": _ToolSpec(
        tool_id="query_open_decisions",
        display_name_vi="Tra cứu quyết định đang chờ xử lý",
        description_vi=(
            "Đọc số quyết định đang chờ và các đề xuất gấp nhất: nhập hàng, điều chuyển, xả tồn, rà soát giá bán trong phạm vi được phân quyền."
        ),
        required_permissions=("decisions:view", "inventory:view"),
        requires_all_locations_scope=False,
        args_model=OpenDecisionsToolArgs,
    ),
    "query_live_sales_and_products_snapshot": _ToolSpec(
        tool_id="query_live_sales_and_products_snapshot",
        display_name_vi="Tra cứu bán hàng & xếp hạng mặt hàng trực tiếp",
        description_vi=(
            "Đọc trực tiếp số liệu bán hàng thực tế hôm nay hoặc theo kỳ chọn: tổng doanh thu thuần, số đơn, sản lượng, top 10 mặt hàng bán chạy nhất theo doanh thu và theo số lượng, mặt hàng bán chậm, cơ cấu danh mục, chi nhánh, kênh tại quầy/trực tuyến và so sánh hôm qua."
        ),
        required_permissions=("analytics:view",),
        requires_all_locations_scope=False,
        args_model=LiveSalesProductsToolArgs,
    ),
    "query_live_inventory_and_product_lookup": _ToolSpec(
        tool_id="query_live_inventory_and_product_lookup",
        display_name_vi="Tra cứu tồn kho thực tế, sản phẩm & lô hàng sắp hết hạn",
        description_vi=(
            "Tìm kiếm tồn kho và giá bán của mặt hàng cụ thể theo tên/danh mục trên từng cơ sở, thống kê mặt hàng hết hàng/sắp hết hàng, giá trị tồn kho (khi có quyền giá vốn) và các lô hàng sắp hết hạn trong 30 ngày."
        ),
        required_permissions=("inventory:view",),
        requires_all_locations_scope=False,
        args_model=LiveInventoryLookupToolArgs,
    ),
    "query_purchasing_and_cashflow_overview": _ToolSpec(
        tool_id="query_purchasing_and_cashflow_overview",
        display_name_vi="Tra cứu dòng tiền thu chi, nhập hàng & công nợ nhà cung cấp",
        description_vi=(
            "Đọc dòng tiền vận hành thực tế (tiền thu bán hàng tại quầy/trực tuyến, tiền chi nhập hàng, dòng tiền thuần) theo từng cơ sở, tình hình đơn mua hàng, phiếu nhập kho và công nợ còn phải trả theo từng nhà cung cấp."
        ),
        required_permissions=("analytics:view", "finance:view_cost"),
        requires_all_locations_scope=False,
        args_model=PurchasingCashflowToolArgs,
    ),
    "query_online_orders_reviews_and_cskh": _ToolSpec(
        tool_id="query_online_orders_reviews_and_cskh",
        display_name_vi="Tra cứu đơn trực tuyến, giao hàng, đánh giá & CSKH",
        description_vi=(
            "Đọc tổng hợp đơn hàng Website trực tuyến (chờ thanh toán, chờ đóng gói, đang giao, hoàn tất, hủy), yêu cầu hoàn trả/hoàn tiền, điểm sao đánh giá dịch vụ và sản phẩm, số phiếu hỗ trợ CSKH đang mở và chương trình ưu đãi đang chạy (0 thông tin cá nhân)."
        ),
        required_permissions=("analytics:view",),
        requires_all_locations_scope=False,
        args_model=OnlineOrdersReviewsCskhToolArgs,
    ),
}


def build_tool_catalog_for_user(
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> AssistantToolCatalogResponse:
    perms = set(current_user.permissions)
    is_restricted = scope.enforced and not scope.has_all_access
    items: list[AssistantToolCatalogItem] = []
    for spec in ALLOWLISTED_TOOL_SPECS.values():
        permitted = all(p in perms for p in spec.required_permissions) and not (
            spec.requires_all_locations_scope and is_restricted
        )
        items.append(
            AssistantToolCatalogItem(
                tool_id=spec.tool_id,
                display_name_vi=spec.display_name_vi,
                description_vi=spec.description_vi,
                required_permissions=list(spec.required_permissions),
                requires_all_locations_scope=spec.requires_all_locations_scope,
                is_permitted_for_current_user=permitted,
                input_json_schema=spec.args_model.model_json_schema(),
            )
        )
    return AssistantToolCatalogResponse(
        max_tool_calls_per_turn=MAX_TOOL_CALLS_PER_TURN,
        max_llm_rounds_per_turn=MAX_LLM_ROUNDS_PER_TURN,
        tools=items,
    )


@dataclass
class ToolExecutionBundle:
    """Accumulated state across all allowlisted read-tool calls in one assistant turn."""

    max_calls: int = MAX_TOOL_CALLS_PER_TURN
    used_calls: int = 0
    audits: list[AssistantToolCallAudit] = field(default_factory=list)
    facts_payloads: list[dict[str, Any]] = field(default_factory=list)
    ledger: EvidenceLedger = field(default_factory=EvidenceLedger)
    document_citations: list[AssistantDocumentCitationItem] = field(default_factory=list)
    untrusted_knowledge_excerpts: list[dict[str, Any]] = field(default_factory=list)
    chart_draft: AssistantChartDraft | None = None
    report_draft: AssistantReportDraft | None = None
    data_classification: DataClassification = "DEMO_SYNTHETIC_DATA"
    is_demo: bool = True
    pinned_snapshot_id: str | None = None
    executed_signatures: set[str] = field(default_factory=set)

    def next_cite_id(self) -> str:
        return f"C{len(self.ledger.citations) + 1}"

    def next_doc_cite_id(self) -> str:
        return f"T{len(self.document_citations) + 1}"


class AllowlistedToolExecutor:
    """Executes strictly typed, read-only business tools with RBAC, ORG-45 scope, and call budget."""

    def __init__(
        self,
        *,
        settings: Settings,
        current_user: AuthUserPublic,
    ) -> None:
        self._settings = settings
        self._user = current_user
        self._perms = set(current_user.permissions)
        self._profile = resolve_sales_source_profile(settings)
        self._scope = resolve_user_location_scope(
            settings,
            current_user=current_user,
            source_namespace=self._profile.source_namespace,
        )
        self._is_scoped = self._scope.enforced and not self._scope.has_all_access

    @property
    def location_scope(self) -> UserLocationScope:
        return self._scope

    @property
    def source_namespace(self) -> str:
        return self._profile.source_namespace

    def _resolve_effective_location_id(self, requested_location_id: str | None) -> str | None:
        if requested_location_id:
            assert_location_id_permitted(self._scope, requested_location_id)
            return requested_location_id
        if self._is_scoped:
            if not self._scope.allowed_location_public_ids:
                raise LocationAccessDeniedError()
            if len(self._scope.allowed_location_public_ids) == 1:
                return self._scope.allowed_location_public_ids[0]
        return None

    def execute_call(
        self,
        bundle: ToolExecutionBundle,
        *,
        tool_name: str,
        raw_arguments: dict[str, Any],
        build_chart: bool = False,
        build_report: bool = False,
    ) -> AssistantToolCallAudit:
        call_idx = len(bundle.audits) + 1

        if tool_name not in ALLOWLISTED_TOOL_SPECS:
            audit = AssistantToolCallAudit(
                call_index=call_idx,
                tool_id=sanitize_context_label(str(tool_name), 48),
                tool_label_vi="Công cụ ngoài danh mục cho phép",
                status="TOOL_NOT_ALLOWLISTED",
                arguments_summary_vi="Đã từ chối thực thi công cụ không nằm trong danh sách chỉ đọc.",
                note_vi="Trợ lý chỉ được gọi 6 công cụ đọc chuẩn hóa; không cho phép SQL hay mã tự do.",
            )
            bundle.audits.append(audit)
            return audit

        spec = ALLOWLISTED_TOOL_SPECS[tool_name]  # type: ignore[index]
        sig = f"{tool_name}:{json.dumps(raw_arguments, sort_keys=True, default=str)}"
        if sig in bundle.executed_signatures and not (build_chart or build_report):
            return bundle.audits[-1]

        if bundle.used_calls >= bundle.max_calls:
            audit = AssistantToolCallAudit(
                call_index=call_idx,
                tool_id=spec.tool_id,
                tool_label_vi=spec.display_name_vi,
                status="BUDGET_EXCEEDED",
                arguments_summary_vi="Vượt trần số lượt tra cứu trong một câu hỏi.",
                note_vi=f"Giới hạn tối đa {bundle.max_calls} công cụ đọc mỗi lượt.",
            )
            bundle.audits.append(audit)
            return audit

        # Validate JSON Schema / Pydantic strict arguments
        try:
            validated_args = spec.args_model.model_validate(raw_arguments)
        except ValidationError:
            audit = AssistantToolCallAudit(
                call_index=call_idx,
                tool_id=spec.tool_id,
                tool_label_vi=spec.display_name_vi,
                status="VALIDATION_FAILED",
                arguments_summary_vi="Tham số đầu vào không khớp lược đồ kiểm soát.",
                note_vi="Đã chặn tham số lạ hoặc sai định dạng.",
            )
            bundle.audits.append(audit)
            return audit

        # Enforce per-tool RBAC & ALL_LOCATIONS guard
        if any(req not in self._perms for req in spec.required_permissions):
            audit = AssistantToolCallAudit(
                call_index=call_idx,
                tool_id=spec.tool_id,
                tool_label_vi=spec.display_name_vi,
                status="ACCESS_DENIED",
                arguments_summary_vi="Vai trò hiện tại không có quyền đọc nguồn này.",
                note_vi="Đã chặn truy cập theo phân quyền vai trò.",
            )
            bundle.audits.append(audit)
            return audit

        if spec.requires_all_locations_scope and self._is_scoped:
            audit = AssistantToolCallAudit(
                call_index=call_idx,
                tool_id=spec.tool_id,
                tool_label_vi=spec.display_name_vi,
                status="ACCESS_DENIED",
                arguments_summary_vi="Tài khoản giới hạn theo chi nhánh không đọc dữ liệu quản trị toàn hệ thống.",
                note_vi="Đã chặn theo phạm vi đơn vị ORG-45.",
            )
            bundle.audits.append(audit)
            return audit

        bundle.used_calls += 1
        bundle.executed_signatures.add(sig)

        try:
            if isinstance(validated_args, MetricToolArgs):
                audit = self._run_semantic_metrics(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                    build_chart=build_chart,
                )
            elif isinstance(validated_args, DeepAnalyticsToolArgs):
                audit = self._run_deep_analytics(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                    build_chart=build_chart,
                )
            elif isinstance(validated_args, ReportPreviewToolArgs):
                audit = self._run_report_preview(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                    build_report=build_report,
                )
            elif isinstance(validated_args, ScopedForecastToolArgs):
                audit = self._run_scoped_forecast(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                    build_chart=build_chart,
                )
            elif isinstance(validated_args, KnowledgeSearchToolArgs):
                audit = self._run_knowledge_search(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                )
            elif isinstance(validated_args, ForecastMonitoringToolArgs):
                audit = self._run_forecast_and_anomaly_monitoring(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                )
            elif isinstance(validated_args, CustomerSegmentsToolArgs):
                audit = self._run_customer_segments_overview(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                )
            elif isinstance(validated_args, MarketingCampaignsToolArgs):
                audit = self._run_marketing_campaigns_overview(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                )
            elif isinstance(validated_args, ProductRecommendationsToolArgs):
                audit = self._run_product_recommendations_overview(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                )
            elif isinstance(validated_args, CausalImpactToolArgs):
                audit = self._run_causal_impact_overview(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                )
            elif isinstance(validated_args, ProfitabilityOverviewToolArgs):
                audit = self._run_profitability_overview(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                )
            elif isinstance(validated_args, BusinessHealthToolArgs):
                audit = self._run_business_health(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                )
            elif isinstance(validated_args, OpenDecisionsToolArgs):
                audit = self._run_open_decisions(bundle, call_idx=call_idx, args=validated_args)
            elif isinstance(validated_args, LiveSalesProductsToolArgs):
                eff_loc = self._resolve_effective_location_id(validated_args.location_id)
                audit = run_live_sales_and_products_snapshot(
                    bundle,
                    settings=self._settings,
                    current_user=self._user,
                    scope=self._scope,
                    source_namespace=self._profile.source_namespace,
                    data_classification=self._profile.data_classification,
                    currency=self._profile.currency,
                    call_idx=call_idx,
                    start_date=validated_args.start_date,
                    end_date=validated_args.end_date,
                    eff_loc_public_id=eff_loc,
                    category=validated_args.category,
                )
            elif isinstance(validated_args, LiveInventoryLookupToolArgs):
                eff_loc = self._resolve_effective_location_id(validated_args.location_id)
                audit = run_live_inventory_and_product_lookup(
                    bundle,
                    settings=self._settings,
                    current_user=self._user,
                    scope=self._scope,
                    source_namespace=self._profile.source_namespace,
                    call_idx=call_idx,
                    eff_loc_public_id=eff_loc,
                    search_query=validated_args.search_query,
                )
            elif isinstance(validated_args, PurchasingCashflowToolArgs):
                eff_loc = self._resolve_effective_location_id(validated_args.location_id)
                audit = run_purchasing_and_cashflow_overview(
                    bundle,
                    settings=self._settings,
                    current_user=self._user,
                    scope=self._scope,
                    source_namespace=self._profile.source_namespace,
                    call_idx=call_idx,
                    start_date=validated_args.start_date,
                    end_date=validated_args.end_date,
                    eff_loc_public_id=eff_loc,
                )
            elif isinstance(validated_args, OnlineOrdersReviewsCskhToolArgs):
                eff_loc = self._resolve_effective_location_id(validated_args.location_id)
                audit = run_online_orders_reviews_and_cskh(
                    bundle,
                    settings=self._settings,
                    current_user=self._user,
                    scope=self._scope,
                    source_namespace=self._profile.source_namespace,
                    call_idx=call_idx,
                    start_date=validated_args.start_date,
                    end_date=validated_args.end_date,
                    eff_loc_public_id=eff_loc,
                )
            else:
                assert isinstance(validated_args, DataQualityTrustToolArgs)
                audit = self._run_data_quality_trust(
                    bundle,
                    call_idx=call_idx,
                    args=validated_args,
                )
        except LocationAccessDeniedError:
            audit = AssistantToolCallAudit(
                call_index=call_idx,
                tool_id=spec.tool_id,
                tool_label_vi=spec.display_name_vi,
                status="ACCESS_DENIED",
                arguments_summary_vi="Phạm vi chi nhánh yêu cầu nằm ngoài quyền truy cập của tài khoản.",
                note_vi="Đã chặn truy cập chéo chi nhánh (ORG-45).",
            )
        except AppServiceError as exc:
            # Propagate critical Lakehouse / data corruption errors fail-closed if no other tool succeeded,
            # except report RBAC/access errors which map cleanly to ACCESS_DENIED
            if exc.status_code == 403:
                audit = AssistantToolCallAudit(
                    call_index=call_idx,
                    tool_id=spec.tool_id,
                    tool_label_vi=spec.display_name_vi,
                    status="ACCESS_DENIED",
                    arguments_summary_vi="Không đủ quyền truy cập loại dữ liệu/báo cáo được yêu cầu.",
                    note_vi=exc.message,
                )
            elif exc.error_code == "LAKEHOUSE_NOT_READY":
                raise
            else:
                audit = AssistantToolCallAudit(
                    call_index=call_idx,
                    tool_id=spec.tool_id,
                    tool_label_vi=spec.display_name_vi,
                    status="UNAVAILABLE",
                    arguments_summary_vi="Nguồn dữ liệu tra cứu hiện chưa sẵn sàng.",
                    note_vi=exc.message,
                )

        bundle.audits.append(audit)
        return audit

    def _run_semantic_metrics(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: MetricToolArgs,
        build_chart: bool,
    ) -> AssistantToolCallAudit:
        eff_loc = self._resolve_effective_location_id(args.location_id)
        allowed_channels = resolve_sales_channels_for_scope(
            self._scope,
            settings=self._settings,
            source_namespace=self._profile.source_namespace,
            requested_location_id=eff_loc,
        )
        repo = resolve_analytics_repository(self._settings)
        allowed_location_ids = (
            self._scope.allowed_location_public_ids
            if self._is_scoped
            else None
        )
        can_view_cost = bool(
            self._user.is_admin
            or "finance:view_cost" in self._user.permissions
        )
        cost_metric_ids = frozenset(
            {"total_cogs", "gross_profit", "gross_margin_pct", "cost_coverage_pct"}
        )
        filtered_metric_ids = (
            list(args.metric_ids)
            if can_view_cost
            else [m for m in args.metric_ids if m not in cost_metric_ids]
        )
        if not filtered_metric_ids:
            filtered_metric_ids = ["total_revenue", "distinct_orders", "total_units_sold"]
        req = MetricQueryRequest(
            metric_ids=filtered_metric_ids,
            grain=args.grain,
            compare_mode=args.compare_mode,
            fill_missing_days=(args.grain == "day"),
            filters=MetricQueryFilters(
                start_date=args.start_date,
                end_date=args.end_date,
                category=args.category,
                product_id=args.product_id,
                channel=args.channel,
                location_id=eff_loc,
            ),
        )
        res = execute_metric_query(
            repo,
            req,
            allowed_channels=allowed_channels,
            allowed_location_ids=allowed_location_ids,
        )
        if not can_view_cost:
            for cm in cost_metric_ids:
                res.metrics.pop(cm, None)
        bundle.data_classification = res.data_mode
        bundle.is_demo = res.is_demo
        if res.snapshot_id:
            bundle.pinned_snapshot_id = res.snapshot_id

        period_start = res.resolved_period.start_date if res.resolved_period else args.start_date
        period_end = res.resolved_period.end_date if res.resolved_period else args.end_date
        period_label = _fmt_period(period_start, period_end)

        scope_parts = [args.category or "Tất cả danh mục"]
        if eff_loc:
            scope_parts.append(f"Đơn vị {eff_loc}")
        elif self._is_scoped:
            scope_parts.append("Các chi nhánh được phân quyền")
        if args.channel:
            scope_parts.append(f"Kênh {args.channel}")
        scope_label = " · ".join(scope_parts)

        if res.total_records <= 0:
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_semantic_metrics",
                tool_label_vi="Tra cứu chỉ số kinh doanh chuẩn",
                status="EMPTY_DATA",
                arguments_summary_vi=f"{period_label} · {scope_label}",
                snapshot_id=res.snapshot_id,
                facts_emitted_count=0,
                note_vi="Không có giao dịch hợp lệ trong phạm vi lọc.",
            )

        q_params: list[str] = []
        if period_start:
            q_params.append(f"start_date={period_start.isoformat()}")
        if period_end:
            q_params.append(f"end_date={period_end.isoformat()}")
        if args.category:
            q_params.append(f"category={args.category}")
        if eff_loc:
            q_params.append(f"location_id={eff_loc}")
        deep_link = "/analytics" + (f"?{'&'.join(q_params)}" if q_params else "")

        before_facts = len(bundle.ledger.facts)
        metrics_summary_payload: dict[str, Any] = {}
        for m_id, m_val in res.metrics.items():
            cite_id = bundle.next_cite_id()
            is_curr = m_val.unit == "VND"
            fmt_val = (
                _fmt_vnd(m_val.value, res.currency)
                if is_curr
                else _fmt_int(m_val.value, "đơn" if m_id == "distinct_orders" else "đơn vị")
            )
            cite = AssistantCitationItem(
                cite_id=cite_id,
                fact_id=f"metric:{m_id}",
                source_tool="query_semantic_metrics",
                source_tool_label_vi="Chỉ số kinh doanh chuẩn",
                label_vi=m_val.display_name,
                formatted_value=fmt_val,
                raw_value=m_val.value,
                unit=m_val.unit,
                currency=res.currency if is_curr else None,
                period_label=period_label,
                scope_label_vi=scope_label,
                snapshot_id=res.snapshot_id,
                deep_link_href=deep_link,
            )
            bundle.ledger.add_fact(
                fact_id=f"metric:{m_id}",
                cite=cite,
                value=m_val.value,
                kind="currency" if is_curr else "count",
            )
            entry: dict[str, Any] = {
                "cite_id": cite_id,
                "display_name": m_val.display_name,
                "value": m_val.value,
                "formatted_value": fmt_val,
                "unit": m_val.unit,
            }
            if m_val.comparison and m_val.comparison.comparison_status in ("READY", "PARTIAL_COVERAGE"):
                comp = m_val.comparison
                entry["comparison_mode"] = comp.compare_mode
                entry["previous_value"] = comp.previous_value
                entry["delta"] = comp.delta
                entry["pct_change"] = comp.pct_change
                if comp.previous_value is not None:
                    prev_cite_id = bundle.next_cite_id()
                    prev_fmt = (
                        _fmt_vnd(comp.previous_value, res.currency)
                        if is_curr
                        else _fmt_int(comp.previous_value)
                    )
                    bundle.ledger.add_fact(
                        fact_id=f"metric:{m_id}:prev",
                        cite=AssistantCitationItem(
                            cite_id=prev_cite_id,
                            fact_id=f"metric:{m_id}:prev",
                            source_tool="query_semantic_metrics",
                            source_tool_label_vi="Đối chiếu kỳ trước",
                            label_vi=f"{m_val.display_name} (kỳ đối chiếu)",
                            formatted_value=prev_fmt,
                            raw_value=comp.previous_value,
                            unit=m_val.unit,
                            currency=res.currency if is_curr else None,
                            period_label=(
                                _fmt_period(
                                    comp.comparison_period.start_date,
                                    comp.comparison_period.end_date,
                                )
                                if comp.comparison_period
                                else "Kỳ đối chiếu"
                            ),
                            scope_label_vi=scope_label,
                            snapshot_id=res.snapshot_id,
                            deep_link_href=deep_link,
                        ),
                        value=comp.previous_value,
                        kind="currency" if is_curr else "count",
                    )
                if comp.delta is not None:
                    bundle.ledger.facts.append(
                        type(bundle.ledger.facts[0])(
                            fact_id=f"metric:{m_id}:delta",
                            cite_id=cite_id,
                            label_vi=f"Chênh lệch {m_val.display_name}",
                            value=float(comp.delta),
                            kind="currency" if is_curr else "count",
                            source_tool="query_semantic_metrics",
                        )
                    )
                if comp.pct_change is not None:
                    pct_cite_id = bundle.next_cite_id()
                    bundle.ledger.add_fact(
                        fact_id=f"metric:{m_id}:pct_change",
                        cite=AssistantCitationItem(
                            cite_id=pct_cite_id,
                            fact_id=f"metric:{m_id}:pct_change",
                            source_tool="query_semantic_metrics",
                            source_tool_label_vi="Biến động so kỳ",
                            label_vi=f"Tỷ lệ thay đổi {m_val.display_name}",
                            formatted_value=_fmt_pct(comp.pct_change),
                            raw_value=round(comp.pct_change, 2),
                            unit="PERCENT",
                            period_label=period_label,
                            scope_label_vi=scope_label,
                            snapshot_id=res.snapshot_id,
                            deep_link_href=deep_link,
                        ),
                        value=round(comp.pct_change, 2),
                        kind="percent",
                    )
            metrics_summary_payload[m_id] = entry

        # Sample up to 14 recent buckets for trend context & controlled chart draft
        non_empty_series = [pt for pt in res.series if not pt.is_missing_day] or res.series
        tail_series = non_empty_series[-14:]
        comp_tail = res.comparison_series[-len(tail_series) :] if res.comparison_series else []

        primary_cite_id = (
            next(iter(metrics_summary_payload.values()))["cite_id"]
            if metrics_summary_payload
            else (bundle.ledger.citations[-1].cite_id if bundle.ledger.citations else "C1")
        )
        bundle.ledger.structural_numbers.add(float(res.observed_days))
        bundle.ledger.structural_numbers.add(float(res.missing_days_count))
        bundle.ledger.add_supporting_value(
            fact_id="metric:observed_days",
            cite_id=primary_cite_id,
            label_vi="Số ngày có phát sinh giao dịch",
            value=res.observed_days,
            kind="count",
            source_tool="query_semantic_metrics",
        )
        bundle.ledger.add_supporting_value(
            fact_id="metric:missing_days_count",
            cite_id=primary_cite_id,
            label_vi="Số ngày trống giao dịch trong kỳ",
            value=res.missing_days_count,
            kind="count",
            source_tool="query_semantic_metrics",
        )

        def _register_series_bucket(prefix: str, pt_obj: Any) -> dict[str, Any]:
            rev_v = pt_obj.values.get("gross_revenue")
            ord_v = pt_obj.values.get("distinct_orders")
            unit_v = pt_obj.values.get("units_sold")
            aov_v = pt_obj.values.get("average_order_value")
            for sub_id, sub_val, sub_kind in (
                ("rev", rev_v, "currency"),
                ("orders", ord_v, "count"),
                ("units", unit_v, "count"),
                ("aov", aov_v, "currency"),
            ):
                if sub_val is not None:
                    m_key = {
                        "rev": "gross_revenue",
                        "orders": "distinct_orders",
                        "units": "units_sold",
                        "aov": "average_order_value",
                    }[sub_id]
                    ref_cite = (
                        metrics_summary_payload[m_key]["cite_id"]
                        if m_key in metrics_summary_payload
                        else primary_cite_id
                    )
                    bundle.ledger.add_supporting_value(
                        fact_id=f"metric:series:{prefix}:{pt_obj.label}:{sub_id}",
                        cite_id=ref_cite,
                        label_vi=f"Điểm chuỗi {pt_obj.label}",
                        value=sub_val,
                        kind=sub_kind,  # type: ignore[arg-type]
                        source_tool="query_semantic_metrics",
                    )
            return {
                "label": pt_obj.label,
                "gross_revenue": rev_v,
                "distinct_orders": ord_v,
                "units_sold": unit_v,
            }

        for s_pt in tail_series:
            _register_series_bucket("tail", s_pt)
        for c_pt in comp_tail:
            _register_series_bucket("comp_tail", c_pt)

        latest_bucket_summary: dict[str, Any] | None = None
        peak_bucket_summary: dict[str, Any] | None = None
        lowest_bucket_summary: dict[str, Any] | None = None
        if non_empty_series:
            latest_bucket_summary = _register_series_bucket("latest", non_empty_series[-1])
            rev_buckets = [
                p for p in non_empty_series if p.values.get("gross_revenue") is not None
            ]
            if rev_buckets:
                peak_pt = max(rev_buckets, key=lambda p: float(p.values.get("gross_revenue") or 0.0))
                low_pt = min(rev_buckets, key=lambda p: float(p.values.get("gross_revenue") or 0.0))
                peak_bucket_summary = _register_series_bucket("peak", peak_pt)
                lowest_bucket_summary = _register_series_bucket("lowest", low_pt)

        if build_chart and tail_series and bundle.chart_draft is None:
            grain_vi = {"day": "ngày", "week": "tuần", "month": "tháng", "year": "năm"}[args.grain]
            chart_points: list[AssistantChartPoint] = []
            for idx, pt in enumerate(tail_series):
                p_val = pt.values.get("gross_revenue")
                if p_val is None:
                    p_val = pt.values.get("distinct_orders") or 0
                c_val = (
                    comp_tail[idx].values.get("gross_revenue")
                    if idx < len(comp_tail)
                    else None
                )
                chart_points.append(
                    AssistantChartPoint(
                        label=pt.label,
                        primary_value=p_val,
                        comparison_value=c_val,
                    )
                )
            bundle.chart_draft = AssistantChartDraft(
                chart_type="line" if args.grain in ("day", "week") else "bar",
                title_vi=f"Xu hướng doanh thu theo {grain_vi}",
                subtitle_vi=f"{period_label} · {scope_label}",
                primary_series_label_vi="Doanh thu kỳ đang chọn",
                comparison_series_label_vi=(
                    "Doanh thu kỳ đối chiếu" if comp_tail else None
                ),
                unit="VND",
                currency=res.currency,
                snapshot_id=res.snapshot_id,
                deep_link_href=deep_link,
                points=chart_points,
            )

        bundle.facts_payloads.append(
            {
                "tool": "query_semantic_metrics",
                "period": period_label,
                "grain": args.grain,
                "compare_mode": args.compare_mode,
                "scope": scope_label,
                "observed_days": res.observed_days,
                "missing_days_count": res.missing_days_count,
                "metrics": metrics_summary_payload,
                "latest_bucket": latest_bucket_summary,
                "peak_bucket": peak_bucket_summary,
                "lowest_bucket": lowest_bucket_summary,
                "recent_series_tail": [
                    {
                        "label": pt.label,
                        "gross_revenue": pt.values.get("gross_revenue"),
                        "distinct_orders": pt.values.get("distinct_orders"),
                        "units_sold": pt.values.get("units_sold"),
                    }
                    for pt in tail_series[-7:]
                ],
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        grain_lbl_vi = {"day": "ngày", "week": "tuần", "month": "tháng", "year": "năm"}[args.grain]
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_semantic_metrics",
            tool_label_vi="Tra cứu chỉ số kinh doanh chuẩn",
            status="SUCCEEDED",
            arguments_summary_vi=f"Mức gộp {grain_lbl_vi} · {period_label} · {scope_label}",
            snapshot_id=res.snapshot_id,
            facts_emitted_count=emitted,
        )

    def _run_deep_analytics(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: DeepAnalyticsToolArgs,
        build_chart: bool,
    ) -> AssistantToolCallAudit:
        eff_loc = self._resolve_effective_location_id(args.location_id)
        deep = query_deep_analytics(
            self._settings,
            current_user=self._user,
            start_date=args.start_date,
            end_date=args.end_date,
            category=args.category,
            product_id=args.product_id,
            channel=args.channel,
            location_id=eff_loc,
            grain=args.grain,
            compare_mode=args.compare_mode,
        )
        bundle.data_classification = deep.data_mode
        bundle.is_demo = deep.is_demo
        if deep.snapshot_id:
            bundle.pinned_snapshot_id = deep.snapshot_id

        period_start = deep.effective_period.start_date if deep.effective_period else args.start_date
        period_end = deep.effective_period.end_date if deep.effective_period else args.end_date
        period_label = _fmt_period(period_start, period_end)
        scope_label = args.category or "Tất cả danh mục"
        if eff_loc:
            scope_label += f" · Đơn vị {eff_loc}"

        before_facts = len(bundle.ledger.facts)
        top_products_out: list[dict[str, Any]] = []
        for item in deep.pareto_abc_xyz.items[:10]:
            cite_id = bundle.next_cite_id()
            p_name = sanitize_context_label(item.product_name)
            cite = AssistantCitationItem(
                cite_id=cite_id,
                fact_id=f"product:{item.product_id}:rev",
                source_tool="query_deep_analytics_breakdown",
                source_tool_label_vi="Xếp hạng sản phẩm chủ lực",
                label_vi=f"Doanh thu {p_name}",
                formatted_value=_fmt_vnd(item.revenue, deep.currency),
                raw_value=item.revenue,
                unit="VND",
                currency=deep.currency,
                period_label=period_label,
                scope_label_vi=f"Nhóm {item.abc_class}{item.xyz_class} · { _fmt_int(item.units_sold, 'đơn vị') }",
                snapshot_id=deep.snapshot_id,
                deep_link_href=f"/analytics?tab=pareto",
            )
            bundle.ledger.add_fact(
                fact_id=f"product:{item.product_id}:rev",
                cite=cite,
                value=item.revenue,
                kind="currency",
            )
            bundle.ledger.facts.append(
                type(bundle.ledger.facts[0])(
                    fact_id=f"product:{item.product_id}:units",
                    cite_id=cite_id,
                    label_vi=f"Sản lượng {p_name}",
                    value=float(item.units_sold),
                    kind="count",
                    source_tool="query_deep_analytics_breakdown",
                )
            )
            bundle.ledger.facts.append(
                type(bundle.ledger.facts[0])(
                    fact_id=f"product:{item.product_id}:share",
                    cite_id=cite_id,
                    label_vi=f"Tỷ trọng {p_name}",
                    value=round(item.share_pct, 2),
                    kind="percent",
                    source_tool="query_deep_analytics_breakdown",
                )
            )
            bundle.ledger.add_entity_label(p_name)
            bundle.ledger.add_entity_label(sanitize_context_label(item.category))
            top_products_out.append(
                {
                    "cite_id": cite_id,
                    "rank": item.rank,
                    "product_name": p_name,
                    "category": sanitize_context_label(item.category),
                    "revenue_vnd": item.revenue,
                    "units_sold": item.units_sold,
                    "share_pct": round(item.share_pct, 2),
                    "abc_xyz_group": f"{item.abc_class}{item.xyz_class}",
                }
            )

        categories_out: list[dict[str, Any]] = []
        for cat in deep.category_breakdown[:8]:
            cite_id = bundle.next_cite_id()
            c_name = sanitize_context_label(cat.display_name)
            cite = AssistantCitationItem(
                cite_id=cite_id,
                fact_id=f"category:{c_name}:rev",
                source_tool="query_deep_analytics_breakdown",
                source_tool_label_vi="Cơ cấu danh mục",
                label_vi=f"Danh mục {c_name}",
                formatted_value=f"{_fmt_vnd(cat.revenue, deep.currency)} ({_fmt_pct(cat.share_pct)})",
                raw_value=cat.revenue,
                unit="VND",
                currency=deep.currency,
                period_label=period_label,
                scope_label_vi=scope_label,
                snapshot_id=deep.snapshot_id,
                deep_link_href=f"/analytics?category={c_name}",
            )
            bundle.ledger.add_fact(
                fact_id=f"category:{c_name}:rev",
                cite=cite,
                value=cat.revenue,
                kind="currency",
            )
            bundle.ledger.facts.append(
                type(bundle.ledger.facts[0])(
                    fact_id=f"category:{c_name}:share",
                    cite_id=cite_id,
                    label_vi=f"Tỷ trọng {c_name}",
                    value=round(cat.share_pct, 2),
                    kind="percent",
                    source_tool="query_deep_analytics_breakdown",
                )
            )
            bundle.ledger.add_entity_label(c_name)
            bundle.ledger.add_supporting_value(
                fact_id=f"category:{c_name}:orders",
                cite_id=cite_id,
                label_vi=f"Số đơn danh mục {c_name}",
                value=cat.orders_count,
                kind="count",
                source_tool="query_deep_analytics_breakdown",
            )
            categories_out.append(
                {
                    "cite_id": cite_id,
                    "category": c_name,
                    "revenue_vnd": cat.revenue,
                    "share_pct": round(cat.share_pct, 2),
                    "orders_count": cat.orders_count,
                }
            )

        branches_out: list[dict[str, Any]] = []
        if args.focus_dimension == "branches" and "org:view" in self._perms and self._settings.database_url.strip():
            with session_scope(self._settings) as session:
                bp = compute_branch_performance(
                    session,
                    settings=self._settings,
                    current_user=self._user,
                    start_date=args.start_date,
                    end_date=args.end_date,
                    location_id=eff_loc,
                )
                for b_item in bp.branches[:6]:
                    cite_id = bundle.next_cite_id()
                    b_name = sanitize_context_label(b_item.location_name)
                    bundle.ledger.add_fact(
                        fact_id=f"branch:{b_item.location_code}:rev",
                        cite=AssistantCitationItem(
                            cite_id=cite_id,
                            fact_id=f"branch:{b_item.location_code}:rev",
                            source_tool="query_deep_analytics_breakdown",
                            source_tool_label_vi="Hiệu suất chi nhánh",
                            label_vi=f"Doanh thu {b_name}",
                            formatted_value=f"{_fmt_vnd(b_item.revenue, bp.currency)} ({_fmt_pct(b_item.share_pct)})",
                            raw_value=b_item.revenue,
                            unit="VND",
                            currency=bp.currency,
                            period_label=period_label,
                            scope_label_vi=b_item.location_code,
                            snapshot_id=deep.snapshot_id,
                            deep_link_href=f"/organization",
                        ),
                        value=b_item.revenue,
                        kind="currency",
                    )
                    bundle.ledger.add_entity_label(b_name)
                    bundle.ledger.add_entity_label(b_item.location_code)
                    bundle.ledger.add_supporting_value(
                        fact_id=f"branch:{b_item.location_code}:share",
                        cite_id=cite_id,
                        label_vi=f"Tỷ trọng {b_name}",
                        value=round(b_item.share_pct, 2),
                        kind="percent",
                        source_tool="query_deep_analytics_breakdown",
                    )
                    bundle.ledger.add_supporting_value(
                        fact_id=f"branch:{b_item.location_code}:orders",
                        cite_id=cite_id,
                        label_vi=f"Số đơn {b_name}",
                        value=b_item.orders_count,
                        kind="count",
                        source_tool="query_deep_analytics_breakdown",
                    )
                    branches_out.append(
                        {
                            "cite_id": cite_id,
                            "branch_name": b_name,
                            "revenue_vnd": b_item.revenue,
                            "share_pct": round(b_item.share_pct, 2),
                            "orders_count": b_item.orders_count,
                        }
                    )

        variance_out: dict[str, Any] | None = None
        vd = deep.variance_decomposition
        if vd.status in ("COMPUTED", "PARTIAL_COMPARISON_WARNING"):
            variance_out = {
                "status": vd.status,
                "interpretation_note": vd.non_causal_disclaimer,
                "previous_revenue_vnd": vd.previous_revenue_vnd,
                "current_revenue_vnd": vd.current_revenue_vnd,
                "total_delta_vnd": vd.total_delta_vnd,
                "volume_effect_vnd": vd.volume_effect_vnd,
                "price_effect_vnd": vd.price_effect_vnd,
                "new_items_effect_vnd": vd.new_items_effect_vnd,
                "dropped_items_effect_vnd": vd.dropped_items_effect_vnd,
            }
            for k_name, v_num, v_label in (
                ("volume_effect", vd.volume_effect_vnd, "Đóng góp do lượng bán thay đổi"),
                ("price_effect", vd.price_effect_vnd, "Đóng góp do đơn giá bình quân"),
                ("total_delta", vd.total_delta_vnd, "Tổng chênh lệch doanh thu giữa hai kỳ"),
            ):
                if v_num is not None:
                    cite_id = bundle.next_cite_id()
                    bundle.ledger.add_fact(
                        fact_id=f"variance:{k_name}",
                        cite=AssistantCitationItem(
                            cite_id=cite_id,
                            fact_id=f"variance:{k_name}",
                            source_tool="query_deep_analytics_breakdown",
                            source_tool_label_vi="Cầu nối số học Giá – Lượng",
                            label_vi=v_label,
                            formatted_value=_fmt_vnd(v_num, deep.currency),
                            raw_value=v_num,
                            unit="VND",
                            currency=deep.currency,
                            period_label=period_label,
                            scope_label_vi="Đối chiếu số học (không suy diễn nhân quả)",
                            snapshot_id=deep.snapshot_id,
                            deep_link_href="/analytics?tab=variance",
                        ),
                        value=v_num,
                        kind="currency",
                    )
            var_cite_ref = bundle.ledger.citations[-1].cite_id if bundle.ledger.citations else "C1"
            for extra_k, extra_v in (
                ("previous_revenue", vd.previous_revenue_vnd),
                ("current_revenue", vd.current_revenue_vnd),
                ("new_items_effect", vd.new_items_effect_vnd),
                ("dropped_items_effect", vd.dropped_items_effect_vnd),
            ):
                if extra_v is not None:
                    bundle.ledger.add_supporting_value(
                        fact_id=f"variance:{extra_k}",
                        cite_id=var_cite_ref,
                        label_vi=f"Đối chiếu biến động ({extra_k})",
                        value=extra_v,
                        kind="currency",
                        source_tool="query_deep_analytics_breakdown",
                    )

        if build_chart and bundle.chart_draft is None:
            if args.focus_dimension == "categories" and categories_out:
                bundle.chart_draft = AssistantChartDraft(
                    chart_type="bar",
                    title_vi="Cơ cấu doanh thu theo danh mục",
                    subtitle_vi=period_label,
                    primary_series_label_vi="Doanh thu",
                    unit="VND",
                    currency=deep.currency,
                    snapshot_id=deep.snapshot_id,
                    deep_link_href="/analytics",
                    points=[
                        AssistantChartPoint(
                            label=c["category"],
                            primary_value=c["revenue_vnd"],
                        )
                        for c in categories_out
                    ],
                )
            elif branches_out:
                bundle.chart_draft = AssistantChartDraft(
                    chart_type="bar",
                    title_vi="So sánh doanh thu theo chi nhánh",
                    subtitle_vi=period_label,
                    primary_series_label_vi="Doanh thu chi nhánh",
                    unit="VND",
                    currency=deep.currency,
                    snapshot_id=deep.snapshot_id,
                    deep_link_href="/organization",
                    points=[
                        AssistantChartPoint(
                            label=b["branch_name"],
                            primary_value=b["revenue_vnd"],
                        )
                        for b in branches_out
                    ],
                )
            elif top_products_out:
                bundle.chart_draft = AssistantChartDraft(
                    chart_type="bar",
                    title_vi="Top 5 mặt hàng đóng góp doanh thu cao nhất",
                    subtitle_vi=period_label,
                    primary_series_label_vi="Doanh thu mặt hàng",
                    unit="VND",
                    currency=deep.currency,
                    snapshot_id=deep.snapshot_id,
                    deep_link_href="/analytics?tab=pareto",
                    points=[
                        AssistantChartPoint(
                            label=p["product_name"][:28],
                            primary_value=p["revenue_vnd"],
                        )
                        for p in top_products_out
                    ],
                )

        deep_cite_ref = bundle.ledger.citations[-1].cite_id if bundle.ledger.citations else "C1"
        bundle.ledger.add_supporting_value(
            fact_id="pareto:class_a_share_pct",
            cite_id=deep_cite_ref,
            label_vi="Tỷ trọng doanh thu nhóm mặt hàng chủ lực A",
            value=round(deep.pareto_abc_xyz.class_a_revenue_share_pct, 2),
            kind="percent",
            source_tool="query_deep_analytics_breakdown",
        )
        top_by_units_out: list[dict[str, Any]] = []
        slow_moving_out: list[dict[str, Any]] = []
        all_pareto_items = list(deep.pareto_abc_xyz.items)
        if all_pareto_items:
            for u_item in sorted(
                all_pareto_items, key=lambda x: (-x.units_sold, -x.revenue, x.product_id)
            )[:8]:
                cite_id = bundle.next_cite_id()
                p_name = sanitize_context_label(u_item.product_name)
                bundle.ledger.add_fact(
                    fact_id=f"product_units:{u_item.product_id}",
                    cite=AssistantCitationItem(
                        cite_id=cite_id,
                        fact_id=f"product_units:{u_item.product_id}",
                        source_tool="query_deep_analytics_breakdown",
                        source_tool_label_vi="Sản phẩm bán nhiều nhất theo sản lượng",
                        label_vi=f"Sản lượng bán {p_name}",
                        formatted_value=f"{_fmt_int(u_item.units_sold, 'đơn vị')} ({_fmt_vnd(u_item.revenue, deep.currency)})",
                        raw_value=u_item.units_sold,
                        unit="UNITS",
                        period_label=period_label,
                        scope_label_vi=scope_label,
                        snapshot_id=deep.snapshot_id,
                        deep_link_href="/analytics?tab=pareto",
                    ),
                    value=float(u_item.units_sold),
                    kind="count",
                )
                bundle.ledger.add_supporting_value(
                    fact_id=f"product_units:{u_item.product_id}:rev",
                    cite_id=cite_id,
                    label_vi=f"Doanh thu {p_name}",
                    value=u_item.revenue,
                    kind="currency",
                    source_tool="query_deep_analytics_breakdown",
                )
                bundle.ledger.add_entity_label(p_name)
                top_by_units_out.append(
                    {
                        "cite_id": cite_id,
                        "product_id": sanitize_context_label(u_item.product_id),
                        "product_name": p_name,
                        "category": sanitize_context_label(u_item.category),
                        "units_sold": u_item.units_sold,
                        "revenue_vnd": u_item.revenue,
                    }
                )
            for s_item in sorted(
                all_pareto_items, key=lambda x: (x.units_sold, x.revenue, x.product_id)
            )[:3]:
                cite_id = bundle.next_cite_id()
                p_name = sanitize_context_label(s_item.product_name)
                bundle.ledger.add_fact(
                    fact_id=f"product_slow:{s_item.product_id}",
                    cite=AssistantCitationItem(
                        cite_id=cite_id,
                        fact_id=f"product_slow:{s_item.product_id}",
                        source_tool="query_deep_analytics_breakdown",
                        source_tool_label_vi="Sản phẩm bán chậm",
                        label_vi=f"Bán chậm: {p_name}",
                        formatted_value=f"{_fmt_int(s_item.units_sold, 'đơn vị')} ({_fmt_vnd(s_item.revenue, deep.currency)})",
                        raw_value=s_item.units_sold,
                        unit="UNITS",
                        period_label=period_label,
                        scope_label_vi=scope_label,
                        snapshot_id=deep.snapshot_id,
                        deep_link_href="/analytics?tab=pareto",
                    ),
                    value=float(s_item.units_sold),
                    kind="count",
                )
                bundle.ledger.add_supporting_value(
                    fact_id=f"product_slow:{s_item.product_id}:rev",
                    cite_id=cite_id,
                    label_vi=f"Doanh thu bán chậm {p_name}",
                    value=s_item.revenue,
                    kind="currency",
                    source_tool="query_deep_analytics_breakdown",
                )
                bundle.ledger.add_entity_label(p_name)
                slow_moving_out.append(
                    {
                        "cite_id": cite_id,
                        "product_id": sanitize_context_label(s_item.product_id),
                        "product_name": p_name,
                        "category": sanitize_context_label(s_item.category),
                        "units_sold": s_item.units_sold,
                        "revenue_vnd": s_item.revenue,
                    }
                )

        bundle.facts_payloads.append(
            {
                "tool": "query_deep_analytics_breakdown",
                "focus_dimension": args.focus_dimension,
                "period": period_label,
                "pareto_class_a_share_pct": round(deep.pareto_abc_xyz.class_a_revenue_share_pct, 2),
                "top_products": top_products_out,
                "top_products_by_units": top_by_units_out,
                "slow_moving_products": slow_moving_out,
                "top_categories": categories_out,
                "branches": branches_out,
                "variance_bridge": variance_out,
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        focus_lbl_vi = {
            "products": "sản phẩm",
            "categories": "danh mục",
            "branches": "chi nhánh",
            "variance_bridge": "chênh lệch Giá – Lượng",
        }[args.focus_dimension]
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_deep_analytics_breakdown",
            tool_label_vi="Phân tích chuyên sâu sản phẩm, danh mục, chi nhánh & biến động",
            status="SUCCEEDED" if emitted > 0 else "EMPTY_DATA",
            arguments_summary_vi=f"Trọng tâm {focus_lbl_vi} · {period_label}",
            snapshot_id=deep.snapshot_id,
            facts_emitted_count=emitted,
        )

    def _run_report_preview(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: ReportPreviewToolArgs,
        build_report: bool,
    ) -> AssistantToolCallAudit:
        ensure_user_can_access_report(self._user, args.report_type)
        eff_loc = self._resolve_effective_location_id(args.location_id)

        rep_start: date | None = args.start_date
        rep_end: date | None = args.end_date
        rep_cat: str | None = args.category
        rep_chan: str | None = args.channel
        rep_prod: str | None = args.product_id
        rep_loc: str | None = eff_loc
        rep_grain: Literal["week", "month"] | None = None
        rep_compare: MetricCompareMode = "none"

        if args.report_type == "period_revenue":
            rep_grain = "week" if args.grain == "week" else "month"
            rep_compare = args.compare_mode
        elif args.report_type == "store_performance":
            rep_compare = args.compare_mode
        elif args.report_type == "variance_comparison":
            rep_compare = (
                args.compare_mode if args.compare_mode != "none" else "previous_period"
            )
        elif args.report_type == "current_inventory":
            rep_start = None
            rep_end = None
            rep_chan = None
            rep_prod = None
            rep_loc = None
        elif args.report_type == "revenue_forecast_7d":
            rep_start = None
            rep_end = None
            rep_cat = None
            rep_chan = None
            rep_prod = None
            rep_loc = None

        preview = build_report_preview(
            self._settings,
            report_type=args.report_type,
            start_date=rep_start,
            end_date=rep_end,
            category=rep_cat,
            channel=rep_chan,
            product_id=rep_prod,
            location_id=rep_loc,
            grain=rep_grain,
            compare_mode=rep_compare,
            page=1,
            page_size=7,
            include_all_rows=False,
            current_user=self._user,
        )
        bundle.data_classification = preview.data_classification
        bundle.is_demo = preview.is_demo

        if preview.summary.total_rows <= 0 or not preview.rows:
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="preview_business_report",
                tool_label_vi="Xem trước báo cáo kinh doanh chuẩn",
                status="EMPTY_DATA",
                arguments_summary_vi=f"{preview.report_title}",
                facts_emitted_count=0,
                note_vi="Báo cáo hiện không có dòng dữ liệu phù hợp bộ lọc.",
            )

        q_parts = [f"report_type={args.report_type}"]
        if rep_start:
            q_parts.append(f"start_date={rep_start.isoformat()}")
        if rep_end:
            q_parts.append(f"end_date={rep_end.isoformat()}")
        if rep_cat:
            q_parts.append(f"category={rep_cat}")
        if rep_loc:
            q_parts.append(f"location_id={rep_loc}")
        if rep_grain:
            q_parts.append(f"grain={rep_grain}")
        if rep_compare != "none":
            q_parts.append(f"compare_mode={rep_compare}")
        deep_link = f"/reports?{'&'.join(q_parts)}"

        before_facts = len(bundle.ledger.facts)
        s = preview.summary
        for key_id, label_vi, val, kind, unit in (
            ("total_revenue", f"{preview.report_title} · Tổng doanh thu", s.total_revenue, "currency", "VND"),
            ("total_orders", f"{preview.report_title} · Tổng số đơn", s.total_distinct_orders, "count", "ORDERS"),
            ("total_units", f"{preview.report_title} · Tổng sản lượng", s.total_units_sold, "count", "UNITS"),
            ("total_on_hand", f"{preview.report_title} · Tổng tồn kho hiện tại", getattr(s, "total_quantity_on_hand", None), "count", "UNITS"),
            ("total_forecast", f"{preview.report_title} · Tổng doanh thu dự báo", s.total_forecast_revenue, "currency", "VND"),
            ("total_rows", f"{preview.report_title} · Số dòng kết quả", s.total_rows, "count", "ROWS"),
        ):
            if val is not None:
                cite_id = bundle.next_cite_id()
                fmt = (
                    _fmt_vnd(val, preview.currency)
                    if kind == "currency"
                    else _fmt_int(val, "dòng" if unit == "ROWS" else "")
                )
                bundle.ledger.add_fact(
                    fact_id=f"report:{args.report_type}:{key_id}",
                    cite=AssistantCitationItem(
                        cite_id=cite_id,
                        fact_id=f"report:{args.report_type}:{key_id}",
                        source_tool="preview_business_report",
                        source_tool_label_vi="Báo cáo kinh doanh chuẩn",
                        label_vi=label_vi,
                        formatted_value=fmt,
                        raw_value=val,
                        unit=unit,
                        currency=preview.currency if kind == "currency" else None,
                        period_label=_fmt_period(rep_start, rep_end),
                        scope_label_vi=sanitize_context_label(preview.snapshot_label),
                        snapshot_id=bundle.pinned_snapshot_id,
                        deep_link_href=deep_link,
                    ),
                    value=val,
                    kind=kind,  # type: ignore[arg-type]
                )

        projected_rows = [_project_report_row(r) for r in preview.rows[:7]]
        rep_cite_ref = bundle.ledger.citations[-1].cite_id if bundle.ledger.citations else "C1"
        for row_idx, row_dict in enumerate(projected_rows):
            for col_k, col_v in row_dict.items():
                if isinstance(col_v, str) and col_k in {
                    "product_name",
                    "store_name",
                    "location_name",
                    "location",
                    "category",
                    "item",
                }:
                    bundle.ledger.add_entity_label(col_v)
                elif isinstance(col_v, (int, float)) and not isinstance(col_v, bool):
                    if col_k == "rank":
                        bundle.ledger.structural_numbers.add(float(col_v))
                        continue
                    col_low = col_k.lower()
                    if col_low.endswith("_pct") or col_low in {"pct_change", "share_pct"}:
                        col_kind: Literal["currency", "percent", "count"] = "percent"
                    elif any(
                        tok in col_low
                        for tok in ("revenue", "price", "value", "vnd", "cost", "amount")
                    ):
                        col_kind = "currency"
                    else:
                        col_kind = "count"
                    bundle.ledger.add_supporting_value(
                        fact_id=f"report:{args.report_type}:row{row_idx}:{col_k}",
                        cite_id=rep_cite_ref,
                        label_vi=f"{preview.report_title} · Dòng {row_idx + 1} ({col_k})",
                        value=col_v,
                        kind=col_kind,
                        source_tool="preview_business_report",
                    )
        if build_report or bundle.report_draft is None:
            col_labels_map: dict[str, tuple[str, Literal["left", "right"]]] = {
                "date": ("Ngày", "left"),
                "period": ("Kỳ", "left"),
                "revenue": ("Doanh thu (₫)", "right"),
                "distinct_orders": ("Số đơn", "right"),
                "units_sold": ("Sản lượng", "right"),
                "average_order_value": ("Giá trị đơn TB (₫)", "right"),
                "rank": ("Hạng", "right"),
                "product_id": ("Mã mặt hàng", "left"),
                "product_name": ("Mặt hàng", "left"),
                "selling_price": ("Giá bán (₫)", "right"),
                "category": ("Danh mục", "left"),
                "channel": ("Kênh bán", "left"),
                "store_name": ("Chi nhánh / Kênh", "left"),
                "location_name": ("Chi nhánh", "left"),
                "share_pct": ("Tỷ trọng (%)", "right"),
                "pct_change": ("Thay đổi (%)", "right"),
                "location": ("Kho / Điểm bán", "left"),
                "quantity_on_hand": ("Tồn hiện tại", "right"),
                "stock_status": ("Trạng thái tồn", "left"),
                "forecast_date": ("Ngày dự báo", "left"),
                "predicted_revenue": ("Dự báo (₫)", "right"),
                "dataset": ("Tập dữ liệu", "left"),
                "compliance": ("Tuân thủ", "left"),
                "row_count": ("Số bản ghi", "right"),
                "item": ("Khoản mục đối chiếu", "left"),
                "delta_revenue_vnd": ("Chênh lệch (₫)", "right"),
            }
            sample_keys = list(projected_rows[0].keys())[:6] if projected_rows else []
            cols = [
                AssistantReportDraftColumn(
                    key=k,
                    label_vi=col_labels_map.get(k, (k, "left"))[0],
                    align=col_labels_map.get(k, (k, "left"))[1],
                )
                for k in sample_keys
            ]
            bundle.report_draft = AssistantReportDraft(
                report_type=args.report_type,
                title_vi=f"Bản nháp: {preview.report_title}",
                subtitle_vi="Khởi tạo từ lược đồ báo cáo chuẩn — sẵn sàng mở xem đầy đủ hoặc xuất Excel/CSV/PDF",
                applied_filters_summary_vi=(
                    f"{_fmt_period(rep_start, rep_end)} · "
                    f"{rep_cat or 'Tất cả danh mục'}"
                ),
                snapshot_label=sanitize_context_label(preview.snapshot_label),
                snapshot_id=bundle.pinned_snapshot_id,
                total_rows=preview.summary.total_rows,
                columns=cols,
                preview_rows=projected_rows[:5],
                can_save_template=("reports:manage" in self._perms),
                suggested_template_name=f"Mẫu trợ lý — {preview.report_title}"[:120],
                template_payload={
                    "report_type": args.report_type,
                    "default_format": "xlsx",
                    "filters": {
                        "start_date": rep_start.isoformat() if rep_start else None,
                        "end_date": rep_end.isoformat() if rep_end else None,
                        "category": rep_cat,
                        "channel": rep_chan,
                        "product_id": rep_prod,
                        "location_id": rep_loc,
                        "grain": rep_grain,
                        "compare_mode": rep_compare,
                    },
                },
                deep_link_href=deep_link,
            )

        bundle.facts_payloads.append(
            {
                "tool": "preview_business_report",
                "report_type": args.report_type,
                "report_title": preview.report_title,
                "total_rows": preview.summary.total_rows,
                "sample_rows": projected_rows[:5],
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="preview_business_report",
            tool_label_vi="Xem trước báo cáo kinh doanh chuẩn",
            status="SUCCEEDED",
            arguments_summary_vi=f"{preview.report_title} ({preview.summary.total_rows} dòng)",
            snapshot_id=bundle.pinned_snapshot_id,
            facts_emitted_count=emitted,
        )

    def _run_scoped_forecast(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: ScopedForecastToolArgs,
        build_chart: bool,
    ) -> AssistantToolCallAudit:
        scope_type = args.scope_type
        loc_id = args.location_id
        if self._is_scoped:
            if scope_type != "location":
                if len(self._scope.allowed_location_public_ids) == 1 and scope_type == "overall":
                    scope_type = "location"
                    loc_id = self._scope.allowed_location_public_ids[0]
                else:
                    raise LocationAccessDeniedError()
            else:
                loc_id = self._resolve_effective_location_id(loc_id)
        elif scope_type == "location" and loc_id:
            assert_location_id_permitted(self._scope, loc_id)

        scoped_repo = ScopedForecastRepository(self._settings)
        db_sess = None
        if self._settings.database_url.strip():
            with session_scope(self._settings) as session:
                fc = scoped_repo.get_scoped_latest(
                    scope_type=scope_type,
                    category=args.category,
                    product_id=args.product_id,
                    location_id=loc_id,
                    target_metric=args.target_metric,
                    horizon=args.horizon,
                    session=session,
                )
        else:
            fc = scoped_repo.get_scoped_latest(
                scope_type=scope_type,
                category=args.category,
                product_id=args.product_id,
                location_id=loc_id,
                target_metric=args.target_metric,
                horizon=args.horizon,
                session=db_sess,
            )

        # Fallback to overall H=7 Phase-04 pointer if scoped suite is not trained yet
        if fc.status == "NOT_TRAINED" and scope_type == "overall" and args.target_metric == "revenue" and args.horizon == 7:
            repo = resolve_analytics_repository(self._settings)
            analytics = repo.get_business_analytics()
            ov_fc = build_forecast_context_summary(
                self._settings,
                analytics_data_mode=analytics.data_mode,
                analytics_currency=analytics.currency,
                analytics_source_fingerprint=analytics.source_fingerprint,
            )
            if ov_fc.status == "SOURCE_MISMATCH":
                return AssistantToolCallAudit(
                    call_index=call_idx,
                    tool_id="query_scoped_forecast",
                    tool_label_vi="Tra cứu dự báo nhu cầu & sai số đánh giá",
                    status="SOURCE_MISMATCH",
                    arguments_summary_vi="Dự báo 7 ngày toàn chuỗi",
                    note_vi="Nguồn dữ liệu đã thay đổi so với lần huấn luyện dự báo gần nhất.",
                )
            if ov_fc.status == "READY" and ov_fc.total_forecast_revenue is not None:
                cite_id = bundle.next_cite_id()
                p_lbl = _fmt_period(ov_fc.forecast_start_date, ov_fc.forecast_end_date)
                bundle.ledger.add_fact(
                    fact_id="forecast:overall:h7:revenue",
                    cite=AssistantCitationItem(
                        cite_id=cite_id,
                        fact_id="forecast:overall:h7:revenue",
                        source_tool="query_scoped_forecast",
                        source_tool_label_vi="Dự báo doanh thu 7 ngày",
                        label_vi="Tổng doanh thu dự báo 7 ngày tới",
                        formatted_value=_fmt_vnd(ov_fc.total_forecast_revenue, ov_fc.currency or "VND"),
                        raw_value=ov_fc.total_forecast_revenue,
                        unit="VND",
                        currency=ov_fc.currency or "VND",
                        period_label=p_lbl,
                        scope_label_vi="Toàn bộ nguồn bán hàng",
                        snapshot_id=bundle.pinned_snapshot_id,
                        deep_link_href="/forecasting",
                    ),
                    value=ov_fc.total_forecast_revenue,
                    kind="currency",
                )
                bundle.facts_payloads.append(
                    {
                        "tool": "query_scoped_forecast",
                        "status": "READY",
                        "scope": "Toàn chuỗi",
                        "horizon_days": 7,
                        "forecast_period": p_lbl,
                        "total_predicted_revenue_vnd": ov_fc.total_forecast_revenue,
                    }
                )
                return AssistantToolCallAudit(
                    call_index=call_idx,
                    tool_id="query_scoped_forecast",
                    tool_label_vi="Tra cứu dự báo nhu cầu & sai số đánh giá",
                    status="SUCCEEDED",
                    arguments_summary_vi=f"Toàn chuỗi · 7 ngày ({p_lbl})",
                    snapshot_id=bundle.pinned_snapshot_id,
                    facts_emitted_count=1,
                )

        if fc.status == "SOURCE_MISMATCH":
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_scoped_forecast",
                tool_label_vi="Tra cứu dự báo nhu cầu & sai số đánh giá",
                status="SOURCE_MISMATCH",
                arguments_summary_vi=f"Kỳ hạn {args.horizon} ngày",
                note_vi=fc.readiness_message_vi,
            )

        if fc.status != "READY" or fc.total_predicted_value is None:
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_scoped_forecast",
                tool_label_vi="Tra cứu dự báo nhu cầu & sai số đánh giá",
                status="EMPTY_DATA",
                arguments_summary_vi=f"Phạm vi {scope_type} · {args.horizon} ngày",
                note_vi=fc.readiness_message_vi,
            )

        if fc.snapshot_id:
            bundle.pinned_snapshot_id = fc.snapshot_id

        target_label_vi = {
            "revenue": "Doanh thu dự báo",
            "quantity": "Sản lượng dự báo",
            "order_count": "Số đơn hàng dự báo",
        }[args.target_metric]
        scope_desc_vi = {
            "overall": "Toàn chuỗi",
            "category": f"Danh mục {fc.category or args.category}",
            "product": f"Mặt hàng {fc.product_name or args.product_id}",
            "location": f"Chi nhánh {fc.location_name or loc_id}",
        }[scope_type]
        period_lbl = _fmt_period(fc.forecast_start_date, fc.forecast_end_date)
        deep_link = f"/forecasting?scope_type={scope_type}&horizon={args.horizon}"

        before_facts = len(bundle.ledger.facts)
        cite_id = bundle.next_cite_id()
        is_curr = args.target_metric == "revenue"
        fmt_total = (
            _fmt_vnd(fc.total_predicted_value, fc.currency)
            if is_curr
            else _fmt_int(
                fc.total_predicted_value,
                "đơn" if args.target_metric == "order_count" else "đơn vị",
            )
        )
        bundle.ledger.add_fact(
            fact_id=f"forecast:{scope_type}:h{args.horizon}:{args.target_metric}",
            cite=AssistantCitationItem(
                cite_id=cite_id,
                fact_id=f"forecast:{scope_type}:h{args.horizon}:{args.target_metric}",
                source_tool="query_scoped_forecast",
                source_tool_label_vi="Dự báo nhu cầu đã kiểm chứng",
                label_vi=f"{target_label_vi} {args.horizon} ngày tới ({scope_desc_vi})",
                formatted_value=fmt_total,
                raw_value=fc.total_predicted_value,
                unit=fc.unit_code,
                currency=fc.currency if is_curr else None,
                period_label=period_lbl,
                scope_label_vi=f"{scope_desc_vi} · Khoảng tham khảo 80%",
                snapshot_id=fc.snapshot_id,
                deep_link_href=deep_link,
            ),
            value=fc.total_predicted_value,
            kind="currency" if is_curr else "count",
        )

        # The same figure the forecast screen shows: how far off it was on the days kept aside
        wape_val = fc.holdout_wape if fc.holdout_wape is not None else fc.cv_mean_wape
        wape_pct = round(wape_val * 100.0, 2) if wape_val is not None else None
        if wape_pct is not None:
            err_cite_id = bundle.next_cite_id()
            bundle.ledger.add_fact(
                fact_id=f"forecast:{scope_type}:h{args.horizon}:error_pct",
                cite=AssistantCitationItem(
                    cite_id=err_cite_id,
                    fact_id=f"forecast:{scope_type}:h{args.horizon}:error_pct",
                    source_tool="query_scoped_forecast",
                    source_tool_label_vi="Đánh giá sai số dự báo",
                    label_vi=f"Tỷ lệ sai số dự báo kỳ đánh giá ({scope_desc_vi})",
                    formatted_value=_fmt_pct(wape_pct),
                    raw_value=wape_pct,
                    unit="PERCENT",
                    period_label=f"Ngày chốt {fc.cutoff_date.strftime('%d/%m/%Y') if fc.cutoff_date else ''}",
                    scope_label_vi="Không quy đổi ngược thành phần trăm độ chính xác",
                    snapshot_id=fc.snapshot_id,
                    deep_link_href=deep_link,
                ),
                value=wape_pct,
                kind="percent",
            )

        if build_chart and fc.predictions and bundle.chart_draft is None:
            bundle.chart_draft = AssistantChartDraft(
                chart_type="line",
                title_vi=f"{target_label_vi} {args.horizon} ngày tới — {scope_desc_vi}",
                subtitle_vi=f"{period_lbl} · Khoảng tham khảo 80%",
                primary_series_label_vi=target_label_vi,
                unit="VND" if is_curr else ("ORDERS" if args.target_metric == "order_count" else "UNITS"),
                currency=fc.currency if is_curr else None,
                snapshot_id=fc.snapshot_id,
                deep_link_href=deep_link,
                points=[
                    AssistantChartPoint(
                        label=pt.date.strftime("%d/%m"),
                        primary_value=pt.predicted_value,
                        lower_bound=pt.lower_bound,
                        upper_bound=pt.upper_bound,
                    )
                    for pt in fc.predictions[:15]
                ],
            )

        bundle.ledger.add_entity_label(fc.product_name)
        bundle.ledger.add_entity_label(fc.category)
        bundle.ledger.add_entity_label(fc.location_name)
        if fc.average_daily_predicted is not None:
            bundle.ledger.add_supporting_value(
                fact_id=f"forecast:{scope_type}:h{args.horizon}:avg_daily",
                cite_id=cite_id,
                label_vi=f"{target_label_vi} trung bình ngày ({scope_desc_vi})",
                value=fc.average_daily_predicted,
                kind="currency" if is_curr else "count",
                source_tool="query_scoped_forecast",
            )
        forecast_steps_payload: list[dict[str, Any]] = []
        for step_idx, pt in enumerate(fc.predictions[:15]):
            for st_key, st_val in (
                ("pred", pt.predicted_value),
                ("low", pt.lower_bound),
                ("high", pt.upper_bound),
            ):
                if st_val is not None:
                    bundle.ledger.add_supporting_value(
                        fact_id=f"forecast:{scope_type}:step{step_idx}:{st_key}",
                        cite_id=cite_id,
                        label_vi=f"{target_label_vi} ngày {pt.date.isoformat()}",
                        value=st_val,
                        kind="currency" if is_curr else "count",
                        source_tool="query_scoped_forecast",
                    )
            if step_idx < 10:
                forecast_steps_payload.append(
                    {
                        "date": pt.date.isoformat(),
                        "predicted_value": pt.predicted_value,
                        "lower_bound": pt.lower_bound,
                        "upper_bound": pt.upper_bound,
                    }
                )

        bundle.facts_payloads.append(
            {
                "tool": "query_scoped_forecast",
                "scope": scope_desc_vi,
                "target_metric": args.target_metric,
                "horizon_days": args.horizon,
                "forecast_period": period_lbl,
                "total_predicted_value": fc.total_predicted_value,
                "average_daily_predicted": fc.average_daily_predicted,
                "evaluation_error_pct": wape_pct,
                "nominal_interval_pct": 80,
                "forecast_steps": forecast_steps_payload,
                "note": "Chỉ nêu tỷ lệ sai số dự báo thực nghiệm, tuyệt đối không lấy 100 trừ sai số để gọi là độ chính xác.",
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_scoped_forecast",
            tool_label_vi="Tra cứu dự báo nhu cầu & sai số đánh giá",
            status="SUCCEEDED",
            arguments_summary_vi=f"{scope_desc_vi} · {args.horizon} ngày ({period_lbl})",
            snapshot_id=fc.snapshot_id,
            facts_emitted_count=emitted,
        )

    def _run_data_quality_trust(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: DataQualityTrustToolArgs,
    ) -> AssistantToolCallAudit:
        mapped_channels_count = 0
        total_channels_count = 0
        saved_mapping_profiles_count = 0

        if self._settings.database_url.strip():
            with session_scope(self._settings) as session:
                qo = get_quality_overview(session, settings=self._settings)
                if args.include_mapping_governance:
                    total_channels_count = int(
                        session.scalar(
                            select(func.count()).select_from(OrgChannelLocationMapping).where(
                                OrgChannelLocationMapping.source_namespace == self._profile.source_namespace
                            )
                        )
                        or 0
                    )
                    mapped_channels_count = int(
                        session.scalar(
                            select(func.count()).select_from(OrgChannelLocationMapping).where(
                                OrgChannelLocationMapping.source_namespace == self._profile.source_namespace,
                                OrgChannelLocationMapping.mapping_status == "VERIFIED",
                            )
                        )
                        or 0
                    )
                    saved_mapping_profiles_count = int(
                        session.scalar(
                            select(func.count()).select_from(SalesImportMappingProfile).where(
                                SalesImportMappingProfile.source_namespace == self._profile.source_namespace
                            )
                        )
                        or 0
                    )
        else:
            qo = get_quality_overview(None, settings=self._settings)

        bundle.data_classification = qo.data_classification
        if qo.active_snapshot_id:
            bundle.pinned_snapshot_id = qo.active_snapshot_id

        before_facts = len(bundle.ledger.facts)
        overall_score = qo.score.overall_score_pct
        if overall_score is not None:
            cite_id = bundle.next_cite_id()
            bundle.ledger.add_fact(
                fact_id="dq:overall_score_pct",
                cite=AssistantCitationItem(
                    cite_id=cite_id,
                    fact_id="dq:overall_score_pct",
                    source_tool="query_data_quality_and_source_trust",
                    source_tool_label_vi="Chất lượng dữ liệu",
                    label_vi="Điểm chất lượng dữ liệu tổng hợp (4 tiêu chí)",
                    formatted_value=_fmt_pct(overall_score),
                    raw_value=round(overall_score, 2),
                    unit="PERCENT",
                    period_label=_fmt_period(qo.active_period_start, qo.active_period_end),
                    scope_label_vi="Trên cùng phiên chụp đang hoạt động",
                    snapshot_id=qo.active_snapshot_id,
                    deep_link_href="/sales",
                ),
                value=round(overall_score, 2),
                kind="percent",
            )

        for key_id, label_vi, val, kind, unit in (
            ("valid_rows", "Số bản ghi hợp lệ cùng đợt", qo.same_batch_valid_rows, "count", "ROWS"),
            ("rejected_rows", "Số bản ghi bị cách ly kiểm định", qo.same_batch_rejected_rows, "count", "ROWS"),
            ("pass_rate_pct", "Tỷ lệ bản ghi hợp lệ cùng đợt", qo.same_batch_pass_rate_pct, "percent", "PERCENT"),
        ):
            if val is not None:
                cite_id = bundle.next_cite_id()
                bundle.ledger.add_fact(
                    fact_id=f"dq:{key_id}",
                    cite=AssistantCitationItem(
                        cite_id=cite_id,
                        fact_id=f"dq:{key_id}",
                        source_tool="query_data_quality_and_source_trust",
                        source_tool_label_vi="Kiểm định đợt dữ liệu",
                        label_vi=label_vi,
                        formatted_value=_fmt_pct(float(val)) if kind == "percent" else _fmt_int(val, "bản ghi"),
                        raw_value=round(float(val), 2) if kind == "percent" else int(val),
                        unit=unit,
                        period_label=_fmt_period(qo.active_period_start, qo.active_period_end),
                        scope_label_vi="Cùng đợt nạp đã xuất bản",
                        snapshot_id=qo.active_snapshot_id,
                        deep_link_href="/sales",
                    ),
                    value=round(float(val), 2) if kind == "percent" else int(val),
                    kind=kind,  # type: ignore[arg-type]
                )

        mapping_trust_pct = (
            round((mapped_channels_count / total_channels_count) * 100.0, 2)
            if total_channels_count > 0
            else 0.0
        )
        if args.include_mapping_governance and total_channels_count > 0:
            cite_id = bundle.next_cite_id()
            bundle.ledger.add_fact(
                fact_id="dq:channel_mapping_verified_pct",
                cite=AssistantCitationItem(
                    cite_id=cite_id,
                    fact_id="dq:channel_mapping_verified_pct",
                    source_tool="query_data_quality_and_source_trust",
                    source_tool_label_vi="Độ tin cậy ánh xạ nguồn",
                    label_vi="Tỷ lệ kênh bán đã xác minh ánh xạ chi nhánh",
                    formatted_value=f"{_fmt_pct(mapping_trust_pct)} ({mapped_channels_count}/{total_channels_count} kênh)",
                    raw_value=mapping_trust_pct,
                    unit="PERCENT",
                    scope_label_vi=f"{saved_mapping_profiles_count} mẫu ghép cột đã duyệt",
                    snapshot_id=qo.active_snapshot_id,
                    deep_link_href="/organization",
                ),
                value=mapping_trust_pct,
                kind="percent",
            )

        bundle.facts_payloads.append(
            {
                "tool": "query_data_quality_and_source_trust",
                "quality_gate_passed": qo.quality_gate_passed,
                "overall_quality_score_pct": overall_score,
                "same_batch_valid_rows": qo.same_batch_valid_rows,
                "same_batch_rejected_rows": qo.same_batch_rejected_rows,
                "same_batch_pass_rate_pct": qo.same_batch_pass_rate_pct,
                "freshness_sla_status": qo.freshness.sla_status,
                "freshness_explanation_vi": qo.freshness.sla_explanation,
                "halted_batch_present": qo.halted_batch_alert is not None,
                "source_mapping_trust": {
                    "verified_channels_count": mapped_channels_count,
                    "total_channels_count": total_channels_count,
                    "verified_mapping_pct": mapping_trust_pct,
                    "approved_column_mapping_profiles": saved_mapping_profiles_count,
                },
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_data_quality_and_source_trust",
            tool_label_vi="Kiểm tra chất lượng dữ liệu & độ tin cậy ánh xạ nguồn",
            status="SUCCEEDED",
            arguments_summary_vi="Điểm chất lượng 4 chiều, độ mới & quản trị ánh xạ nguồn",
            snapshot_id=qo.active_snapshot_id,
            facts_emitted_count=emitted,
        )

    def _run_knowledge_search(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: KnowledgeSearchToolArgs,
    ) -> AssistantToolCallAudit:
        eff_loc = self._resolve_effective_location_id(args.location_id)
        if not self._settings.database_url.strip():
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="search_governed_knowledge_docs",
                tool_label_vi="Tra cứu từ điển nghiệp vụ & tài liệu quy chuẩn",
                status="UNAVAILABLE",
                arguments_summary_vi=sanitize_context_label(args.query, 80),
                note_vi="Kho tài liệu chưa sẵn sàng khi chưa kết nối cơ sở dữ liệu.",
            )

        with session_scope(self._settings) as session:
            sr = search_accessible_knowledge_in_tx(
                session,
                source_namespace=self._profile.source_namespace,
                current_user=self._user,
                loc_scope=self._scope,
                query=args.query,
                strategy="HYBRID",
                top_k=args.top_k,
                doc_type=args.doc_type,
                requested_location_id=eff_loc,
            )
            session.commit()

        if not sr.results:
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="search_governed_knowledge_docs",
                tool_label_vi="Tra cứu từ điển nghiệp vụ & tài liệu quy chuẩn",
                status="EMPTY_DATA",
                arguments_summary_vi=sanitize_context_label(args.query, 80),
                facts_emitted_count=0,
                note_vi="Không có đoạn tài liệu phù hợp trong phạm vi quyền hiện tại.",
            )

        existing_chunk_ids = {c.chunk_id for c in bundle.document_citations}
        emitted_docs = 0
        for hit in sr.results:
            c = hit.citation
            if c.chunk_id in existing_chunk_ids:
                continue
            existing_chunk_ids.add(c.chunk_id)
            doc_cite_id = bundle.next_doc_cite_id()
            assigned = c.model_copy(update={"doc_cite_id": doc_cite_id})
            bundle.document_citations.append(assigned)
            bundle.untrusted_knowledge_excerpts.append(
                {
                    "doc_cite_id": doc_cite_id,
                    "doc_code": assigned.doc_code,
                    "title_vi": assigned.title_vi,
                    "version_label": assigned.version_label,
                    "page_number": assigned.page_number,
                    "section_code": assigned.section_code,
                    "heading_vi": assigned.heading_vi,
                    "trust_tier": assigned.trust_tier,
                    "trust_badge_vi": assigned.trust_badge_vi,
                    "is_verified_academic_source": assigned.is_verified_academic_source,
                    "linked_metric_ids": assigned.linked_metric_ids,
                    "passive_untrusted_excerpt": build_safe_untrusted_excerpt_for_llm(
                        assigned.excerpt_text,
                        contains_injection_pattern=assigned.quarantined_injection_warning_vi is not None,
                    ),
                }
            )
            emitted_docs += 1

        # Record non-numeric retrieval metadata in facts_payloads so pure rule/definition turns succeed,
        # while NEVER registering numbers from untrusted prose into EvidenceLedger!
        bundle.facts_payloads.append(
            {
                "tool": "search_governed_knowledge_docs",
                "query": sanitize_context_label(args.query, 120),
                "matched_passages_count": len(sr.results),
                "note": "Nội dung đoạn trích nằm trong <UNTRUSTED_KNOWLEDGE_EXCERPTS_JSON>; gắn mã [T1], [T2] khi dẫn quy tắc, tuyệt đối không lấy con số từ văn bản tài liệu thay cho <GROUNDED_TOOL_FACTS_JSON>.",
            }
        )
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="search_governed_knowledge_docs",
            tool_label_vi="Tra cứu từ điển nghiệp vụ & tài liệu quy chuẩn",
            status="SUCCEEDED",
            arguments_summary_vi=f"Từ khóa '{sanitize_context_label(args.query, 64)}' · {emitted_docs} đoạn trích",
            snapshot_id=bundle.pinned_snapshot_id,
            facts_emitted_count=emitted_docs,
        )

    def _run_forecast_and_anomaly_monitoring(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: ForecastMonitoringToolArgs,
    ) -> AssistantToolCallAudit:
        eff_loc = self._resolve_effective_location_id(args.location_id)
        if not self._settings.database_url.strip():
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_forecast_and_anomaly_monitoring",
                tool_label_vi="Giám sát độ ổn định dự báo, sai lệch dữ liệu & cảnh báo vận hành",
                status="UNAVAILABLE",
                arguments_summary_vi="Chưa có kết nối cơ sở dữ liệu để đọc nhật ký giám sát.",
                facts_emitted_count=0,
            )

        before_facts = len(bundle.ledger.facts)
        payload_out: dict[str, Any] = {
            "tool": "query_forecast_and_anomaly_monitoring",
            "location_id": eff_loc,
        }
        snapshot_id = bundle.pinned_snapshot_id

        with session_scope(self._settings) as session:
            monitoring_res = None
            try:
                mon_loc = eff_loc
                if mon_loc is None and self._is_scoped and self._scope.allowed_location_public_ids:
                    mon_loc = self._scope.allowed_location_public_ids[0]
                scope_t = "location" if mon_loc else "overall"
                monitoring_res = get_forecast_monitoring(
                    session,
                    self._settings,
                    scope_type=scope_t,
                    location_id=mon_loc,
                    horizon=args.horizon,
                    include_dq_sensitivity=False,
                )
            except Exception:
                monitoring_res = None

            if monitoring_res is not None:
                if monitoring_res.active_snapshot_id and not bundle.pinned_snapshot_id:
                    bundle.pinned_snapshot_id = monitoring_res.active_snapshot_id
                snapshot_id = monitoring_res.active_snapshot_id or snapshot_id
                payload_out["forecast_monitoring"] = {
                    "health_status": monitoring_res.health_status,
                    "headline_vi": monitoring_res.health_headline_vi,
                    "source_aligned": monitoring_res.source_aligned,
                    "freshness_status": monitoring_res.freshness_status,
                    "freshness_lag_days": monitoring_res.freshness_lag_days,
                    "matched_post_cutoff_days": monitoring_res.matched_post_cutoff_days,
                }
                if monitoring_res.reference_holdout_wape is not None:
                    wape_pct = round(monitoring_res.reference_holdout_wape * 100.0, 2)
                    c_id = bundle.next_cite_id()
                    bundle.ledger.add_fact(
                        fact_id="monitoring:ref_holdout_error_pct",
                        cite=AssistantCitationItem(
                            cite_id=c_id,
                            fact_id="monitoring:ref_holdout_error_pct",
                            source_tool="query_forecast_and_anomaly_monitoring",
                            source_tool_label_vi="Giám sát dự báo & cảnh báo",
                            label_vi="Tỷ lệ sai số tham chiếu kỳ kiểm định dự báo",
                            formatted_value=_fmt_pct(wape_pct),
                            raw_value=wape_pct,
                            unit="PERCENT",
                            scope_label_vi=monitoring_res.segment_label_vi,
                            snapshot_id=snapshot_id,
                            deep_link_href="/forecasting?tab=monitoring",
                        ),
                        value=wape_pct,
                        kind="percent",
                    )
                    payload_out["forecast_monitoring"]["reference_error_pct"] = wape_pct
                    payload_out["forecast_monitoring"]["cite_id"] = c_id
                if monitoring_res.live_wape is not None:
                    live_pct = round(monitoring_res.live_wape * 100.0, 2)
                    c_live = bundle.next_cite_id()
                    bundle.ledger.add_fact(
                        fact_id="monitoring:live_error_pct",
                        cite=AssistantCitationItem(
                            cite_id=c_live,
                            fact_id="monitoring:live_error_pct",
                            source_tool="query_forecast_and_anomaly_monitoring",
                            source_tool_label_vi="Giám sát dự báo thực tế",
                            label_vi="Tỷ lệ sai số dự báo theo dõi sau ngày chốt",
                            formatted_value=_fmt_pct(live_pct),
                            raw_value=live_pct,
                            unit="PERCENT",
                            scope_label_vi=f"{monitoring_res.matched_post_cutoff_days} ngày đối soát",
                            snapshot_id=snapshot_id,
                            deep_link_href="/forecasting?tab=monitoring",
                        ),
                        value=live_pct,
                        kind="percent",
                    )
                    payload_out["forecast_monitoring"]["live_error_pct"] = live_pct

            inbox_res = None
            if args.include_open_alerts and "alerts:view" in self._perms:
                try:
                    inbox_res = get_inbox_summary(
                        session,
                        settings=self._settings,
                        current_user=self._user,
                        location_id=eff_loc,
                        limit=6,
                    )
                except Exception:
                    inbox_res = None

            if inbox_res is not None:
                c_alert = bundle.next_cite_id()
                bundle.ledger.add_fact(
                    fact_id="monitoring:active_open_alerts",
                    cite=AssistantCitationItem(
                        cite_id=c_alert,
                        fact_id="monitoring:active_open_alerts",
                        source_tool="query_forecast_and_anomaly_monitoring",
                        source_tool_label_vi="Hộp thư cảnh báo vận hành",
                        label_vi="Số cảnh báo đang mở cần xử lý",
                        formatted_value=_fmt_int(inbox_res.active_open_count, "cảnh báo"),
                        raw_value=inbox_res.active_open_count,
                        unit="COUNT",
                        scope_label_vi=f"{inbox_res.assigned_open_tasks_count} việc đang giao",
                        snapshot_id=snapshot_id,
                        deep_link_href="/alerts",
                    ),
                    value=inbox_res.active_open_count,
                    kind="count",
                )
                c_tasks = bundle.next_cite_id()
                bundle.ledger.add_fact(
                    fact_id="monitoring:assigned_open_tasks",
                    cite=AssistantCitationItem(
                        cite_id=c_tasks,
                        fact_id="monitoring:assigned_open_tasks",
                        source_tool="query_forecast_and_anomaly_monitoring",
                        source_tool_label_vi="Theo dõi công việc vận hành",
                        label_vi="Số công việc vận hành đang mở",
                        formatted_value=_fmt_int(inbox_res.assigned_open_tasks_count, "việc"),
                        raw_value=inbox_res.assigned_open_tasks_count,
                        unit="COUNT",
                        scope_label_vi=f"{inbox_res.overdue_tasks_count} việc quá hạn",
                        snapshot_id=snapshot_id,
                        deep_link_href="/alerts?tab=tasks",
                    ),
                    value=inbox_res.assigned_open_tasks_count,
                    kind="count",
                )
                payload_out["alerts_monitoring"] = {
                    "active_open_alerts": inbox_res.active_open_count,
                    "unread_alerts": inbox_res.unread_count,
                    "assigned_open_tasks": inbox_res.assigned_open_tasks_count,
                    "overdue_tasks": inbox_res.overdue_tasks_count,
                    "cite_id": c_alert,
                }
            session.commit()

        if "forecast_monitoring" not in payload_out and "alerts_monitoring" not in payload_out:
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_forecast_and_anomaly_monitoring",
                tool_label_vi="Giám sát độ ổn định dự báo, sai lệch dữ liệu & cảnh báo vận hành",
                status="EMPTY_DATA",
                arguments_summary_vi="Chưa có dữ liệu giám sát dự báo hoặc cảnh báo trong phạm vi này.",
                snapshot_id=snapshot_id,
                facts_emitted_count=0,
            )

        bundle.facts_payloads.append(payload_out)
        emitted = len(bundle.ledger.facts) - before_facts
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_forecast_and_anomaly_monitoring",
            tool_label_vi="Giám sát độ ổn định dự báo, sai lệch dữ liệu & cảnh báo vận hành",
            status="SUCCEEDED",
            arguments_summary_vi=(
                f"Theo dõi sai lệch dự báo ({args.horizon} ngày) & cảnh báo vận hành"
                + (f" · Đơn vị {eff_loc}" if eff_loc else "")
            ),
            snapshot_id=snapshot_id,
            facts_emitted_count=emitted,
        )

    def _run_customer_segments_overview(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: CustomerSegmentsToolArgs,
    ) -> AssistantToolCallAudit:
        from app.modules.customers.service import (
            SEGMENT_META_VI,
            _run_customer_analytics_engine,
            get_customer_overview_summary,
        )

        eff_loc = self._resolve_effective_location_id(args.location_id)
        if not self._settings.database_url.strip():
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_customer_segments_overview",
                tool_label_vi="Tổng hợp phân nhóm khách hàng & tỷ lệ mua lặp lại (đã ẩn danh)",
                status="UNAVAILABLE",
                arguments_summary_vi="Cơ sở dữ liệu vận hành chưa được cấu hình.",
                facts_emitted_count=0,
            )

        before_facts = len(bundle.ledger.facts)
        top_spend_anon: list[dict[str, Any]] = []
        top_orders_anon: list[dict[str, Any]] = []
        with session_scope(self._settings) as session:
            ov = get_customer_overview_summary(
                session,
                settings=self._settings,
                current_user=self._user,
                window_days=args.window_days,
                as_of_date=args.as_of_date,
                location_id=eff_loc,
            )
            if ov.coverage.identified_orders_in_window > 0:
                eng = _run_customer_analytics_engine(
                    session,
                    settings=self._settings,
                    current_user=self._user,
                    window_days=args.window_days,
                    as_of_date=args.as_of_date,
                    location_id=eff_loc,
                )
                eligible_cms = [
                    cm
                    for cm in eng.metrics_by_customer_id.values()
                    if cm.profile.privacy_status == "ACTIVE" and cm.effective_orders_count > 0
                ]
                for cm in sorted(
                    eligible_cms,
                    key=lambda c: (-c.realized_net_spend_vnd, -c.effective_orders_count, c.profile.customer_code),
                )[:3]:
                    seg_lbl = SEGMENT_META_VI.get(cm.segment_code, (cm.segment_code, ""))[0]
                    top_spend_anon.append(
                        {
                            "customer_code": cm.profile.customer_code,
                            "net_spend_vnd": int(cm.realized_net_spend_vnd),
                            "orders_count": int(cm.effective_orders_count),
                            "segment_label_vi": seg_lbl,
                        }
                    )
                for cm in sorted(
                    eligible_cms,
                    key=lambda c: (-c.effective_orders_count, -c.realized_net_spend_vnd, c.profile.customer_code),
                )[:3]:
                    seg_lbl = SEGMENT_META_VI.get(cm.segment_code, (cm.segment_code, ""))[0]
                    top_orders_anon.append(
                        {
                            "customer_code": cm.profile.customer_code,
                            "orders_count": int(cm.effective_orders_count),
                            "net_spend_vnd": int(cm.realized_net_spend_vnd),
                            "segment_label_vi": seg_lbl,
                        }
                    )

        cov = ov.coverage
        if cov.total_orders_in_window == 0:
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_customer_segments_overview",
                tool_label_vi="Tổng hợp phân nhóm khách hàng & tỷ lệ mua lặp lại (đã ẩn danh)",
                status="EMPTY_DATA",
                arguments_summary_vi=f"Chưa có đơn hàng trong cửa sổ {cov.window_days} ngày.",
                facts_emitted_count=0,
            )

        scope_lbl = f"Cửa sổ {cov.window_days} ngày" + (f" · Đơn vị {eff_loc}" if eff_loc else "")
        period_lbl = _fmt_period(cov.window_start_date, cov.as_of_date)

        c_tot = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="customers:total_orders_window",
            cite=AssistantCitationItem(
                cite_id=c_tot,
                fact_id="customers:total_orders_window",
                source_tool="query_customer_segments_overview",
                source_tool_label_vi="Tổng hợp khách hàng ẩn danh",
                label_vi="Tổng số đơn hàng trong cửa sổ phân tích khách hàng",
                formatted_value=_fmt_int(cov.total_orders_in_window, "đơn"),
                raw_value=cov.total_orders_in_window,
                unit="ORDERS",
                period_label=period_lbl,
                scope_label_vi=scope_lbl,
                deep_link_href="/customers",
            ),
            value=cov.total_orders_in_window,
            kind="count",
        )

        c_anon = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="customers:anonymous_orders_window",
            cite=AssistantCitationItem(
                cite_id=c_anon,
                fact_id="customers:anonymous_orders_window",
                source_tool="query_customer_segments_overview",
                source_tool_label_vi="Tổng hợp khách hàng ẩn danh",
                label_vi="Số đơn hàng khách lẻ không định danh",
                formatted_value=_fmt_int(cov.anonymous_orders_in_window, "đơn"),
                raw_value=cov.anonymous_orders_in_window,
                unit="ORDERS",
                period_label=period_lbl,
                scope_label_vi=scope_lbl,
                deep_link_href="/customers",
            ),
            value=cov.anonymous_orders_in_window,
            kind="count",
        )

        c_id_ord = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="customers:identified_orders_window",
            cite=AssistantCitationItem(
                cite_id=c_id_ord,
                fact_id="customers:identified_orders_window",
                source_tool="query_customer_segments_overview",
                source_tool_label_vi="Tổng hợp khách hàng ẩn danh",
                label_vi="Số đơn hàng gắn mã khách hàng",
                formatted_value=_fmt_int(cov.identified_orders_in_window, "đơn"),
                raw_value=cov.identified_orders_in_window,
                unit="ORDERS",
                period_label=period_lbl,
                scope_label_vi=scope_lbl,
                deep_link_href="/customers",
            ),
            value=cov.identified_orders_in_window,
            kind="count",
        )

        if cov.identified_order_share_pct is not None:
            c_share = bundle.next_cite_id()
            bundle.ledger.add_fact(
                fact_id="customers:identified_share_pct",
                cite=AssistantCitationItem(
                    cite_id=c_share,
                    fact_id="customers:identified_share_pct",
                    source_tool="query_customer_segments_overview",
                    source_tool_label_vi="Tổng hợp khách hàng ẩn danh",
                    label_vi="Tỷ trọng đơn hàng có mã khách hàng",
                    formatted_value=_fmt_pct(cov.identified_order_share_pct),
                    raw_value=cov.identified_order_share_pct,
                    unit="PERCENT",
                    period_label=period_lbl,
                    scope_label_vi=scope_lbl,
                    deep_link_href="/customers",
                ),
                value=cov.identified_order_share_pct,
                kind="percent",
            )

        if cov.returning_customer_rate_pct is not None:
            c_ret = bundle.next_cite_id()
            bundle.ledger.add_fact(
                fact_id="customers:returning_rate_pct",
                cite=AssistantCitationItem(
                    cite_id=c_ret,
                    fact_id="customers:returning_rate_pct",
                    source_tool="query_customer_segments_overview",
                    source_tool_label_vi="Tổng hợp khách hàng ẩn danh",
                    label_vi="Tỷ lệ khách hàng quay lại (trên tập có mã định danh)",
                    formatted_value=_fmt_pct(cov.returning_customer_rate_pct),
                    raw_value=cov.returning_customer_rate_pct,
                    unit="PERCENT",
                    period_label=period_lbl,
                    scope_label_vi=scope_lbl,
                    deep_link_href="/customers",
                ),
                value=cov.returning_customer_rate_pct,
                kind="percent",
            )

        seg_summaries: list[dict[str, Any]] = []
        for seg in ov.top_segments[:4]:
            c_seg = bundle.next_cite_id()
            bundle.ledger.add_fact(
                fact_id=f"customers:segment_{seg.segment_code.lower()}_count",
                cite=AssistantCitationItem(
                    cite_id=c_seg,
                    fact_id=f"customers:segment_{seg.segment_code.lower()}_count",
                    source_tool="query_customer_segments_overview",
                    source_tool_label_vi="Tổng hợp khách hàng ẩn danh",
                    label_vi=f"Số khách thuộc nhóm {seg.segment_label_vi}",
                    formatted_value=_fmt_int(seg.customer_count, "khách"),
                    raw_value=seg.customer_count,
                    unit="COUNT",
                    period_label=period_lbl,
                    scope_label_vi=scope_lbl,
                    deep_link_href=f"/customers?segment={seg.segment_code}",
                ),
                value=seg.customer_count,
                kind="count",
            )
            bundle.ledger.add_entity_label(seg.segment_label_vi)
            bundle.ledger.add_supporting_value(
                fact_id=f"customers:segment_{seg.segment_code.lower()}_share",
                cite_id=c_seg,
                label_vi=f"Tỷ trọng khách nhóm {seg.segment_label_vi}",
                value=seg.customer_share_pct,
                kind="percent",
                source_tool="query_customer_segments_overview",
            )
            bundle.ledger.add_supporting_value(
                fact_id=f"customers:segment_{seg.segment_code.lower()}_net_spend",
                cite_id=c_seg,
                label_vi=f"Chi tiêu thuần nhóm {seg.segment_label_vi}",
                value=int(seg.net_spend_after_returns_vnd),
                kind="currency",
                source_tool="query_customer_segments_overview",
            )
            seg_summaries.append(
                {
                    "segment_label_vi": seg.segment_label_vi,
                    "customer_count": seg.customer_count,
                    "customer_share_pct": seg.customer_share_pct,
                    "net_spend_after_returns_vnd": int(seg.net_spend_after_returns_vnd),
                    "cite_id": c_seg,
                }
            )

        for rank_i, row in enumerate(top_spend_anon, start=1):
            c_sp = bundle.next_cite_id()
            code = sanitize_context_label(str(row["customer_code"]))
            bundle.ledger.add_fact(
                fact_id=f"customers:top_spender_{rank_i}",
                cite=AssistantCitationItem(
                    cite_id=c_sp,
                    fact_id=f"customers:top_spender_{rank_i}",
                    source_tool="query_customer_segments_overview",
                    source_tool_label_vi="Khách hàng chi tiêu cao nhất (ẩn danh)",
                    label_vi=f"Top chi tiêu #{rank_i}: Mã {code}",
                    formatted_value=f"{_fmt_vnd(row['net_spend_vnd'])} ({_fmt_int(row['orders_count'], 'đơn')})",
                    raw_value=row["net_spend_vnd"],
                    unit="VND",
                    currency="VND",
                    period_label=period_lbl,
                    scope_label_vi=scope_lbl,
                    deep_link_href="/customers",
                ),
                value=row["net_spend_vnd"],
                kind="currency",
            )
            bundle.ledger.add_entity_label(code)
            bundle.ledger.add_supporting_value(
                fact_id=f"customers:top_spender_{rank_i}_orders",
                cite_id=c_sp,
                label_vi=f"Số đơn mã {code}",
                value=row["orders_count"],
                kind="count",
                source_tool="query_customer_segments_overview",
            )
            row["cite_id"] = c_sp

        for rank_i, row in enumerate(top_orders_anon, start=1):
            c_fo = bundle.next_cite_id()
            code = sanitize_context_label(str(row["customer_code"]))
            bundle.ledger.add_fact(
                fact_id=f"customers:top_orders_{rank_i}",
                cite=AssistantCitationItem(
                    cite_id=c_fo,
                    fact_id=f"customers:top_orders_{rank_i}",
                    source_tool="query_customer_segments_overview",
                    source_tool_label_vi="Khách hàng nhiều đơn nhất (ẩn danh)",
                    label_vi=f"Top số đơn #{rank_i}: Mã {code}",
                    formatted_value=f"{_fmt_int(row['orders_count'], 'đơn')} ({_fmt_vnd(row['net_spend_vnd'])})",
                    raw_value=row["orders_count"],
                    unit="ORDERS",
                    period_label=period_lbl,
                    scope_label_vi=scope_lbl,
                    deep_link_href="/customers",
                ),
                value=row["orders_count"],
                kind="count",
            )
            bundle.ledger.add_entity_label(code)
            bundle.ledger.add_supporting_value(
                fact_id=f"customers:top_orders_{rank_i}_spend",
                cite_id=c_fo,
                label_vi=f"Chi tiêu thuần mã {code}",
                value=row["net_spend_vnd"],
                kind="currency",
                source_tool="query_customer_segments_overview",
            )
            row["cite_id"] = c_fo

        bundle.ledger.structural_numbers.add(float(cov.window_days))
        bundle.ledger.add_supporting_value(
            fact_id="customers:active_identified_customers",
            cite_id=c_id_ord,
            label_vi="Số khách hàng có mã định danh phát sinh giao dịch",
            value=cov.active_identified_customers_in_window,
            kind="count",
            source_tool="query_customer_segments_overview",
        )
        bundle.facts_payloads.append(
            {
                "tool": "query_customer_segments_overview",
                "pii_included": False,
                "data_classification": cov.data_classification,
                "coverage_status": cov.coverage_status,
                "coverage_note_vi": cov.coverage_note_vi,
                "window_days": cov.window_days,
                "total_orders_in_window": cov.total_orders_in_window,
                "anonymous_orders_in_window": cov.anonymous_orders_in_window,
                "identified_orders_in_window": cov.identified_orders_in_window,
                "identified_order_share_pct": cov.identified_order_share_pct,
                "active_identified_customers": cov.active_identified_customers_in_window,
                "returning_customer_rate_pct": cov.returning_customer_rate_pct,
                "segments": seg_summaries,
                "top_customers_by_spend_anonymized": top_spend_anon,
                "top_customers_by_orders_anonymized": top_orders_anon,
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_customer_segments_overview",
            tool_label_vi="Tổng hợp phân nhóm khách hàng & tỷ lệ mua lặp lại (đã ẩn danh)",
            status="SUCCEEDED",
            arguments_summary_vi=f"Tổng hợp phân nhóm khách hàng ({cov.window_days} ngày, ẩn danh 100%)",
            facts_emitted_count=emitted,
        )

    def _run_marketing_campaigns_overview(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: MarketingCampaignsToolArgs,
    ) -> AssistantToolCallAudit:
        if not self._settings.database_url:
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_marketing_campaigns_overview",
                tool_label_vi="Tổng hợp chiến dịch khuyến mãi & hiệu quả quan sát",
                status="UNAVAILABLE",
                arguments_summary_vi="Chưa kết nối cơ sở dữ liệu vận hành.",
            )

        from app.modules.marketing.service import get_marketing_overview_summary

        eff_loc = self._resolve_effective_location_id(args.location_id)
        with session_scope(self._settings) as session:
            ov = get_marketing_overview_summary(
                session,
                settings=self._settings,
                current_user=self._user,
                location_id=eff_loc,
                as_of_date=args.as_of_date,
            )

        if ov.total_campaigns_count == 0:
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_marketing_campaigns_overview",
                tool_label_vi="Tổng hợp chiến dịch khuyến mãi & hiệu quả quan sát",
                status="EMPTY_DATA",
                arguments_summary_vi="Chưa có chiến dịch khuyến mãi nào trong phạm vi lọc.",
                note_vi="Chưa phát sinh chiến dịch hoặc mã ưu đãi trong phạm vi hiện tại.",
            )

        before_facts = len(bundle.ledger.facts)
        period_lbl = (
            f"Đến {ov.as_of_date.strftime('%d/%m/%Y')}"
            if ov.as_of_date is not None
            else "Toàn kỳ chiến dịch"
        )
        scope_lbl = f"Điểm bán {eff_loc}" if eff_loc else "Phạm vi được phân quyền"

        c_act = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="marketing:active_campaigns",
            cite=AssistantCitationItem(
                cite_id=c_act,
                fact_id="marketing:active_campaigns",
                source_tool="query_marketing_campaigns_overview",
                source_tool_label_vi="Tổng hợp chiến dịch khuyến mãi",
                label_vi="Số chiến dịch đang hoạt động",
                formatted_value=_fmt_int(ov.active_campaigns_count, "chiến dịch"),
                raw_value=ov.active_campaigns_count,
                unit="COUNT",
                period_label=period_lbl,
                scope_label_vi=scope_lbl,
                deep_link_href="/marketing",
            ),
            value=ov.active_campaigns_count,
            kind="count",
        )

        c_att = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="marketing:attributed_orders",
            cite=AssistantCitationItem(
                cite_id=c_att,
                fact_id="marketing:attributed_orders",
                source_tool="query_marketing_campaigns_overview",
                source_tool_label_vi="Tổng hợp chiến dịch khuyến mãi",
                label_vi="Số đơn hàng gắn mã ưu đãi chiến dịch",
                formatted_value=_fmt_int(ov.attributed_orders_in_window, "đơn"),
                raw_value=ov.attributed_orders_in_window,
                unit="ORDERS",
                period_label=period_lbl,
                scope_label_vi=scope_lbl,
                deep_link_href="/marketing",
            ),
            value=ov.attributed_orders_in_window,
            kind="count",
        )

        disc_int = int(ov.total_discount_given_vnd)
        c_disc = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="marketing:total_discount_vnd",
            cite=AssistantCitationItem(
                cite_id=c_disc,
                fact_id="marketing:total_discount_vnd",
                source_tool="query_marketing_campaigns_overview",
                source_tool_label_vi="Tổng hợp chiến dịch khuyến mãi",
                label_vi="Tổng chiết khấu ưu đãi đã cấp",
                formatted_value=_fmt_vnd(disc_int, ov.currency),
                raw_value=disc_int,
                unit="VND",
                period_label=period_lbl,
                scope_label_vi=scope_lbl,
                deep_link_href="/marketing",
            ),
            value=disc_int,
            kind="currency",
        )

        net_int = int(ov.attributed_net_revenue_after_returns_vnd)
        c_net = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="marketing:attributed_net_revenue_vnd",
            cite=AssistantCitationItem(
                cite_id=c_net,
                fact_id="marketing:attributed_net_revenue_vnd",
                source_tool="query_marketing_campaigns_overview",
                source_tool_label_vi="Tổng hợp chiến dịch khuyến mãi",
                label_vi="Doanh thu thuần sau hoàn trả của đơn gắn chiến dịch",
                formatted_value=_fmt_vnd(net_int, ov.currency),
                raw_value=net_int,
                unit="VND",
                period_label=period_lbl,
                scope_label_vi=scope_lbl,
                deep_link_href="/marketing",
            ),
            value=net_int,
            kind="currency",
        )

        for m_k, m_v, m_kind in (
            ("total_campaigns", ov.total_campaigns_count, "count"),
            ("exposed_orders", ov.exposed_scope_orders_in_window, "count"),
            ("redemption_rate_pct", ov.redemption_rate_pct, "percent"),
            ("campaign_cost_vnd", int(ov.total_campaign_cost_vnd), "currency"),
            (
                "net_contribution_vnd",
                int(ov.verified_net_contribution_vnd)
                if ov.verified_net_contribution_vnd is not None
                else None,
                "currency",
            ),
        ):
            bundle.ledger.add_supporting_value(
                fact_id=f"marketing:{m_k}",
                cite_id=c_net,
                label_vi=f"Chỉ số chiến dịch ({m_k})",
                value=m_v,
                kind=m_kind,  # type: ignore[arg-type]
                source_tool="query_marketing_campaigns_overview",
            )
        bundle.facts_payloads.append(
            {
                "tool": "query_marketing_campaigns_overview",
                "attribution_mode": ov.attribution_mode,
                "is_causal_uplift": False,
                "total_campaigns_count": ov.total_campaigns_count,
                "active_campaigns_count": ov.active_campaigns_count,
                "exposed_scope_orders": ov.exposed_scope_orders_in_window,
                "attributed_orders": ov.attributed_orders_in_window,
                "redemption_rate_pct": ov.redemption_rate_pct,
                "total_discount_given_vnd": disc_int,
                "attributed_net_revenue_after_returns_vnd": net_int,
                "total_campaign_cost_vnd": int(ov.total_campaign_cost_vnd),
                "cost_coverage_status": ov.cost_coverage_status,
                "verified_net_contribution_vnd": (
                    int(ov.verified_net_contribution_vnd)
                    if ov.verified_net_contribution_vnd is not None
                    else None
                ),
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_marketing_campaigns_overview",
            tool_label_vi="Tổng hợp chiến dịch khuyến mãi & hiệu quả quan sát",
            status="SUCCEEDED",
            arguments_summary_vi="Tổng hợp chiến dịch khuyến mãi (quan sát trước–trong–sau, phi nhân quả)",
            facts_emitted_count=emitted,
        )

    def _run_product_recommendations_overview(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: ProductRecommendationsToolArgs,
    ) -> AssistantToolCallAudit:
        from app.modules.product_recommender.service import (
            get_product_recommender_overview_summary,
        )

        eff_loc = self._resolve_effective_location_id(args.location_id)
        with session_scope(self._settings) as session:
            ov = get_product_recommender_overview_summary(
                session,
                settings=self._settings,
                current_user=self._user,
                location_id=eff_loc,
                as_of_date=args.as_of_date,
            )
            session.commit()

        bundle.data_classification = ov.data_classification
        bundle.is_demo = ov.is_demo

        if ov.total_orders_in_window == 0 and ov.active_catalog_products_count == 0:
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_product_recommendations_overview",
                tool_label_vi="Tổng hợp luật mua kèm giỏ hàng & gợi ý sản phẩm",
                status="EMPTY_DATA",
                arguments_summary_vi="Chưa có dữ liệu giỏ hàng hoặc danh mục sản phẩm.",
                facts_emitted_count=0,
            )

        before_facts = len(bundle.ledger.facts)
        scope_lbl = sanitize_context_label(ov.location_label_vi)
        period_lbl = f"Đến {ov.as_of_date.isoformat()}" if ov.as_of_date else "Toàn kỳ hiện hành"

        c_multi = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="recommender:multi_item_baskets_count",
            cite=AssistantCitationItem(
                cite_id=c_multi,
                fact_id="recommender:multi_item_baskets_count",
                source_tool="query_product_recommendations_overview",
                source_tool_label_vi="Tổng hợp gợi ý mua kèm",
                label_vi="Số hóa đơn mua từ 2 mặt hàng trở lên",
                formatted_value=_fmt_int(ov.multi_item_baskets_count, "đơn"),
                raw_value=ov.multi_item_baskets_count,
                unit="ORDERS",
                period_label=period_lbl,
                scope_label_vi=scope_lbl,
                deep_link_href="/product-recommendations",
            ),
            value=ov.multi_item_baskets_count,
            kind="count",
        )

        c_rules = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="recommender:active_association_rules_count",
            cite=AssistantCitationItem(
                cite_id=c_rules,
                fact_id="recommender:active_association_rules_count",
                source_tool="query_product_recommendations_overview",
                source_tool_label_vi="Tổng hợp gợi ý mua kèm",
                label_vi="Số cặp luật mua kèm đạt ngưỡng",
                formatted_value=_fmt_int(ov.active_association_rules_count, "cặp"),
                raw_value=ov.active_association_rules_count,
                unit="COUNT",
                period_label=period_lbl,
                scope_label_vi=scope_lbl,
                deep_link_href="/product-recommendations",
            ),
            value=ov.active_association_rules_count,
            kind="count",
        )

        for r_idx, r in enumerate(ov.top_pairs[:5]):
            bundle.ledger.add_entity_label(r.anchor_product_name)
            bundle.ledger.add_entity_label(r.recommended_product_name)
            bundle.ledger.add_supporting_value(
                fact_id=f"recommender:pair{r_idx}:confidence_pct",
                cite_id=c_rules,
                label_vi=f"Độ tin cậy mua kèm {r.anchor_product_name}",
                value=r.confidence_pct,
                kind="percent",
                source_tool="query_product_recommendations_overview",
            )
            bundle.ledger.add_supporting_value(
                fact_id=f"recommender:pair{r_idx}:lift_ratio",
                cite_id=c_rules,
                label_vi=f"Hệ số nâng mua kèm {r.anchor_product_name}",
                value=r.lift_ratio,
                kind="count",
                source_tool="query_product_recommendations_overview",
            )
        for rec_k, rec_v, rec_kind in (
            ("total_orders", ov.total_orders_in_window, "count"),
            ("multi_item_share_pct", ov.multi_item_basket_share_pct, "percent"),
            ("hit_rate_at_5_pct", ov.basket_hit_rate_at_5_pct, "percent"),
        ):
            bundle.ledger.add_supporting_value(
                fact_id=f"recommender:{rec_k}",
                cite_id=c_multi,
                label_vi=f"Thống kê mua kèm ({rec_k})",
                value=rec_v,
                kind=rec_kind,  # type: ignore[arg-type]
                source_tool="query_product_recommendations_overview",
            )
        bundle.facts_payloads.append(
            {
                "tool": "query_product_recommendations_overview",
                "execution_mode": ov.execution_mode,
                "is_causal_lift": False,
                "total_orders_in_window": ov.total_orders_in_window,
                "multi_item_baskets_count": ov.multi_item_baskets_count,
                "multi_item_basket_share_pct": ov.multi_item_basket_share_pct,
                "active_association_rules_count": ov.active_association_rules_count,
                "personalization_readiness_status": ov.personalization_readiness_status,
                "basket_eval_status": ov.basket_eval_status,
                "basket_hit_rate_at_5_pct": ov.basket_hit_rate_at_5_pct,
                "top_pairs": [
                    {
                        "anchor_product_name": r.anchor_product_name,
                        "recommended_product_name": r.recommended_product_name,
                        "confidence_pct": r.confidence_pct,
                        "lift_ratio": r.lift_ratio,
                    }
                    for r in ov.top_pairs[:5]
                ],
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_product_recommendations_overview",
            tool_label_vi="Tổng hợp luật mua kèm giỏ hàng & gợi ý sản phẩm",
            status="SUCCEEDED",
            arguments_summary_vi="Tổng hợp luật mua kèm & đánh giá tách mốc thời gian (0 thông tin cá nhân)",
            facts_emitted_count=emitted,
        )

    def _run_causal_impact_overview(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: CausalImpactToolArgs,
    ) -> AssistantToolCallAudit:
        from app.modules.experiments.service import get_causal_overview_summary

        eff_loc = self._resolve_effective_location_id(args.location_id)

        with session_scope(self._settings) as session:
            ov = get_causal_overview_summary(
                session,
                settings=self._settings,
                current_user=self._user,
                location_id=eff_loc,
            )

        before_facts = len(bundle.ledger.facts)
        c_total = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="causal:total_studies",
            cite=AssistantCitationItem(
                cite_id=c_total,
                fact_id="causal:total_studies",
                source_tool="query_causal_impact_overview",
                source_tool_label_vi="Thử nghiệm & đánh giá tác động",
                label_vi="Tổng số nghiên cứu đánh giá tác động",
                formatted_value=_fmt_int(ov.total_studies_count, "nghiên cứu"),
                raw_value=ov.total_studies_count,
                unit="STUDIES",
                period_label="Theo phạm vi lọc",
                scope_label_vi=eff_loc or "Phạm vi được phân quyền",
                deep_link_href="/experiments",
            ),
            value=ov.total_studies_count,
            kind="count",
        )
        if ov.latest_point_estimate is not None:
            pt_val = float(ov.latest_point_estimate)
            c_eff = bundle.next_cite_id()
            is_vnd = ov.latest_outcome_unit == "VND"
            bundle.ledger.add_fact(
                fact_id="causal:latest_point_estimate",
                cite=AssistantCitationItem(
                    cite_id=c_eff,
                    fact_id="causal:latest_point_estimate",
                    source_tool="query_causal_impact_overview",
                    source_tool_label_vi="Thử nghiệm & đánh giá tác động",
                    label_vi=f"Ước lượng tác động ({ov.latest_measured_title or 'Nghiên cứu mới nhất'})",
                    formatted_value=_fmt_vnd(pt_val) if is_vnd else f"{pt_val:.2f}",
                    raw_value=pt_val,
                    unit=ov.latest_outcome_unit or "VND",
                    currency="VND" if is_vnd else None,
                    period_label="Theo giao thức đã lưu",
                    scope_label_vi=eff_loc or "Phạm vi được phân quyền",
                    deep_link_href="/experiments",
                ),
                value=pt_val,
                kind="currency" if is_vnd else "count",
            )

        causal_cite_ref = bundle.ledger.citations[-1].cite_id if bundle.ledger.citations else c_total
        is_vnd_ci = ov.latest_outcome_unit == "VND"
        for cs_k, cs_v, cs_kind in (
            ("randomized_studies", ov.randomized_studies_count, "count"),
            ("observational_studies", ov.observational_studies_count, "count"),
            ("evaluated_studies", ov.evaluated_studies_count, "count"),
            ("ci_lower", ov.latest_ci_lower, "currency" if is_vnd_ci else "count"),
            ("ci_upper", ov.latest_ci_upper, "currency" if is_vnd_ci else "count"),
        ):
            bundle.ledger.add_supporting_value(
                fact_id=f"causal:{cs_k}",
                cite_id=causal_cite_ref,
                label_vi=f"Thống kê thử nghiệm ({cs_k})",
                value=cs_v,
                kind=cs_kind,  # type: ignore[arg-type]
                source_tool="query_causal_impact_overview",
            )
        bundle.facts_payloads.append(
            {
                "tool": "query_causal_impact_overview",
                "uses_forecast_band_as_effect_ci": False,
                "total_studies_count": ov.total_studies_count,
                "randomized_studies_count": ov.randomized_studies_count,
                "observational_studies_count": ov.observational_studies_count,
                "evaluated_studies_count": ov.evaluated_studies_count,
                "latest_measured_title": ov.latest_measured_title,
                "latest_study_design_label_vi": ov.latest_study_design_label_vi,
                "latest_point_estimate": ov.latest_point_estimate,
                "latest_ci_lower": ov.latest_ci_lower,
                "latest_ci_upper": ov.latest_ci_upper,
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_causal_impact_overview",
            tool_label_vi="Tổng hợp thử nghiệm đối chứng & đánh giá tác động",
            status="SUCCEEDED",
            arguments_summary_vi="Tổng hợp kết quả thử nghiệm & khoảng ước lượng (0 thông tin cá nhân)",
            facts_emitted_count=emitted,
        )

    def _run_profitability_overview(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: ProfitabilityOverviewToolArgs,
    ) -> AssistantToolCallAudit:
        eff_loc = self._resolve_effective_location_id(args.location_id)
        before_facts = len(bundle.ledger.facts)
        asked: dict[str, Any] = {
            "settings": self._settings,
            "current_user": self._user,
            "start_date": args.start_date,
            "end_date": args.end_date,
            "location_id": eff_loc,
            "category": args.category,
        }
        # The same calculation as every screen: after customer returns, on sales whose cost is known
        if self._settings.database_url.strip():
            with session_scope(self._settings) as session:
                overview = get_profit_overview(session, **asked)
        else:
            overview = get_profit_overview(None, **asked)

        s = overview.totals
        if s.revenue == 0:
            return AssistantToolCallAudit(
                call_index=call_idx,
                tool_id="query_profitability_overview",
                tool_label_vi="Phân tích giá vốn, lợi nhuận gộp & biên lãi theo chi nhánh/sản phẩm",
                status="EMPTY_DATA",
                arguments_summary_vi="Không có doanh thu hoặc dữ liệu lợi nhuận trong phạm vi lọc.",
            )

        snap_id = overview.snapshot_id or "profit_overview"
        if bundle.pinned_snapshot_id is None:
            bundle.pinned_snapshot_id = snap_id
        bundle.data_classification = overview.data_classification
        bundle.is_demo = overview.data_classification != "REAL_DATA"

        period_str = (
            _fmt_period(overview.period.start_date, overview.period.end_date)
            if overview.period
            else _fmt_period(args.start_date, args.end_date)
        )
        place_name = overview.selected.location_name if overview.selected else None
        scope_label = f"Chi nhánh: {place_name}" if place_name else "Toàn bộ chuỗi chi nhánh"

        def _add_p_fact(
            fid: str,
            label_vi: str,
            val: int | float | None,
            kind: Literal["currency", "percent", "count"],
            disp: str,
        ) -> str | None:
            if val is None:
                return None
            cid = bundle.next_cite_id()
            bundle.ledger.add_fact(
                fact_id=fid,
                cite=AssistantCitationItem(
                    cite_id=cid,
                    fact_id=fid,
                    source_tool="query_profitability_overview",
                    source_tool_label_vi="Phân tích giá vốn & lợi nhuận gộp",
                    label_vi=label_vi,
                    formatted_value=disp,
                    raw_value=float(val),
                    unit="VND" if kind == "currency" else ("%" if kind == "percent" else "đơn vị"),
                    currency="VND" if kind == "currency" else None,
                    period_label=period_str,
                    scope_label_vi=scope_label,
                    snapshot_id=snap_id,
                    deep_link_href="/reports?report_type=branch_profitability",
                ),
                value=val,
                kind=kind,
            )
            return cid

        c_rev = _add_p_fact("profit:revenue", "Doanh thu thuần", s.net_revenue, "currency", _fmt_vnd(s.net_revenue))
        c_cogs = _add_p_fact("profit:cogs", "Tổng giá vốn hàng bán", s.cogs, "currency", _fmt_vnd(s.cogs))
        c_gp = _add_p_fact("profit:gross_profit", "Tổng lợi nhuận gộp", s.gross_profit, "currency", _fmt_vnd(s.gross_profit))
        c_gm = _add_p_fact("profit:gross_margin_pct", "Biên lợi nhuận gộp", s.gross_margin_pct, "percent", _fmt_pct(s.gross_margin_pct))
        c_cov = _add_p_fact("profit:cost_coverage_pct", "Độ phủ dữ liệu giá vốn", s.cost_coverage_pct, "percent", _fmt_pct(s.cost_coverage_pct))

        before = overview.previous
        if before is not None:
            _add_p_fact("profit:revenue_growth_pct", "Doanh thu thuần so với kỳ trước", before.net_revenue_growth_pct, "percent", _fmt_pct(before.net_revenue_growth_pct))
            _add_p_fact("profit:gross_profit_growth_pct", "Lãi gộp so với kỳ trước", before.gross_profit_growth_pct, "percent", _fmt_pct(before.gross_profit_growth_pct))

        def _add_row(
            fid: str,
            row: ProfitFigures,
            *,
            label: str,
            source_label: str,
            href: str,
            growth_pct: float | None,
            share_pct: float | None,
        ) -> dict[str, Any]:
            """One store or product: its profit is the cited figure, everything else in the line supports it."""
            cid = bundle.next_cite_id()
            value = row.gross_profit if row.gross_profit is not None else row.net_revenue
            bundle.ledger.add_fact(
                fact_id=fid,
                cite=AssistantCitationItem(
                    cite_id=cid,
                    fact_id=fid,
                    source_tool="query_profitability_overview",
                    source_tool_label_vi=source_label,
                    label_vi=label,
                    formatted_value=(
                        f"Doanh thu {_fmt_vnd(row.net_revenue)} · Lãi gộp {_fmt_vnd(row.gross_profit)} "
                        f"· Biên {_fmt_pct(row.gross_margin_pct)}"
                    ),
                    raw_value=float(value),
                    unit="VND",
                    currency="VND",
                    period_label=period_str,
                    scope_label_vi=place_name or "Toàn bộ chuỗi chi nhánh",
                    snapshot_id=snap_id,
                    deep_link_href=href,
                ),
                value=value,
                kind="currency",
            )
            supporting: tuple[tuple[str, int | float | None, Literal["currency", "percent", "count"]], ...] = (
                ("rev", row.net_revenue, "currency"),
                ("cogs", row.cogs, "currency"),
                ("gm", row.gross_margin_pct, "percent"),
                ("share", share_pct, "percent"),
                ("growth", growth_pct, "percent"),
                ("orders", row.orders_count, "count"),
                ("qty", row.units_sold, "count"),
            )
            for key, amount, kind in supporting:
                bundle.ledger.add_supporting_value(
                    fact_id=f"{fid}:{key}",
                    cite_id=cid,
                    label_vi=f"{label} {key}",
                    value=amount,
                    kind=kind,
                    source_tool="query_profitability_overview",
                )
            return {
                "cite_id": cid,
                "revenue": _fmt_vnd(row.net_revenue),
                "revenue_change_vs_previous_pct": _fmt_pct(growth_pct),
                "cogs": _fmt_vnd(row.cogs),
                "gross_profit": _fmt_vnd(row.gross_profit),
                "gross_margin_pct": _fmt_pct(row.gross_margin_pct),
            }

        branch_rows_payload: list[dict[str, Any]] = []
        for idx, b in enumerate((b for b in overview.branches if b.location_id), start=1):
            bundle.ledger.add_entity_label(b.location_name)
            bundle.ledger.add_entity_label(b.location_code)
            row_payload = _add_row(
                f"profit:branch:{idx}",
                b,
                label=f"Lợi nhuận {b.location_name}",
                source_label="Lợi nhuận theo chi nhánh",
                href=f"/analytics?tab=branches&location_id={b.location_id}",
                growth_pct=b.previous.net_revenue_growth_pct if b.previous else None,
                share_pct=b.revenue_share_pct,
            )
            branch_rows_payload.append(
                {"location_name": b.location_name, "revenue_share_pct": _fmt_pct(b.revenue_share_pct), **row_payload}
            )

        product_payloads: dict[str, list[dict[str, Any]]] = {}
        for tag, products in (("top", overview.top_profit), ("risk", overview.needs_attention)):
            product_payloads[tag] = []
            for p_idx, product in enumerate(products[:5], start=1):
                bundle.ledger.add_entity_label(product.product_name)
                bundle.ledger.add_entity_label(product.category)
                row_payload = _add_row(
                    f"profit:{tag}_prod:{p_idx}",
                    product,
                    label=product.product_name,
                    source_label="Lợi nhuận theo mặt hàng",
                    href="/analytics?tab=products",
                    growth_pct=product.growth_pct,
                    share_pct=product.revenue_share_pct,
                )
                product_payloads[tag].append({"product_name": product.product_name, **row_payload})

        bundle.facts_payloads.append(
            {
                "tool": "query_profitability_overview",
                "scope_label": scope_label,
                "period_label": period_str,
                "summary": {
                    "net_revenue": _fmt_vnd(s.net_revenue),
                    "net_revenue_cite": c_rev,
                    "total_cogs": _fmt_vnd(s.cogs),
                    "total_cogs_cite": c_cogs,
                    "total_gross_profit": _fmt_vnd(s.gross_profit),
                    "total_gross_profit_cite": c_gp,
                    "gross_margin_pct": _fmt_pct(s.gross_margin_pct),
                    "gross_margin_pct_cite": c_gm,
                    "cost_coverage_pct": _fmt_pct(s.cost_coverage_pct),
                    "cost_coverage_pct_cite": c_cov,
                },
                "branches": branch_rows_payload,
                "top_profitable_products": product_payloads["top"],
                "thin_or_loss_products": product_payloads["risk"],
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_profitability_overview",
            tool_label_vi="Phân tích giá vốn, lợi nhuận gộp & biên lãi theo chi nhánh/sản phẩm",
            status="SUCCEEDED",
            arguments_summary_vi=f"Phạm vi: {scope_label} · Kỳ: {period_str}",
            snapshot_id=snap_id,
            facts_emitted_count=emitted,
        )

    def _run_business_health(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: BusinessHealthToolArgs,
    ) -> AssistantToolCallAudit:
        eff_loc = self._resolve_effective_location_id(args.location_id)
        before_facts = len(bundle.ledger.facts)

        if self._settings.database_url.strip():
            with session_scope(self._settings) as session:
                ov = get_business_health_overview(
                    session,
                    settings=self._settings,
                    current_user=self._user,
                    window_days=args.window_days,
                    start_date=args.start_date,
                    end_date=args.end_date,
                    location_id=eff_loc,
                )
                session.commit()
        else:
            ov = get_business_health_overview(
                None,
                settings=self._settings,
                current_user=self._user,
                window_days=args.window_days,
                start_date=args.start_date,
                end_date=args.end_date,
                location_id=eff_loc,
            )

        if bundle.pinned_snapshot_id is None:
            bundle.pinned_snapshot_id = ov.snapshot_id
        bundle.data_classification = ov.data_classification
        bundle.is_demo = ov.data_classification != "REAL_DATA"

        period_str = (
            _fmt_period(ov.effective_period.start_date, ov.effective_period.end_date)
            if ov.effective_period
            else ov.as_of_date.strftime("%d/%m/%Y")
        )
        c_overall = bundle.next_cite_id()
        bundle.ledger.add_fact(
            fact_id="health:overall",
            cite=AssistantCitationItem(
                cite_id=c_overall,
                fact_id="health:overall",
                source_tool="analyze_business_health",
                source_tool_label_vi="Sức khỏe doanh nghiệp 6 trụ cột",
                label_vi=f"Điểm sức khỏe tổng thể ({ov.scope_label_vi})",
                formatted_value=f"{ov.overall_score:.2f}/100 ({ov.health_grade_label_vi})",
                raw_value=ov.overall_score,
                unit="điểm",
                period_label=period_str,
                scope_label_vi=ov.scope_label_vi,
                snapshot_id=ov.snapshot_id,
                deep_link_href="/analytics?tab=health",
            ),
            value=ov.overall_score,
            kind="count",
        )
        bundle.ledger.add_supporting_value(
            fact_id="health:red_flags_count",
            cite_id=c_overall,
            label_vi="Số tín hiệu rủi ro",
            value=len(ov.red_flags),
            kind="count",
            source_tool="analyze_business_health",
        )

        pillars_payload: list[dict[str, Any]] = []
        for p in ov.pillars:
            cid = bundle.next_cite_id()
            bundle.ledger.add_fact(
                fact_id=f"health:pillar:{p.pillar_key}",
                cite=AssistantCitationItem(
                    cite_id=cid,
                    fact_id=f"health:pillar:{p.pillar_key}",
                    source_tool="analyze_business_health",
                    source_tool_label_vi="Sức khỏe doanh nghiệp 6 trụ cột",
                    label_vi=f"Trụ cột {p.label_vi}",
                    formatted_value=f"{p.score:.2f}/100 ({p.status_label_vi})",
                    raw_value=p.score,
                    unit="điểm",
                    period_label=period_str,
                    scope_label_vi=ov.scope_label_vi,
                    snapshot_id=ov.snapshot_id,
                    deep_link_href="/analytics?tab=health",
                ),
                value=p.score,
                kind="count",
            )
            bundle.ledger.add_supporting_value(
                fact_id=f"health:pillar:{p.pillar_key}:w",
                cite_id=cid,
                label_vi=f"Trọng số {p.label_vi}",
                value=p.weight_pct,
                kind="percent",
                source_tool="analyze_business_health",
            )
            for m in p.metrics:
                if m.available and m.raw_value is not None:
                    mk: Literal["currency", "percent", "count"] = (
                        "percent" if m.unit in ("%", "điểm %") else "count"
                    )
                    bundle.ledger.add_supporting_value(
                        fact_id=f"health:m:{p.pillar_key}:{m.key}",
                        cite_id=cid,
                        label_vi=m.label_vi,
                        value=m.raw_value,
                        kind=mk,
                        source_tool="analyze_business_health",
                    )
            pillars_payload.append(
                {
                    "cite_id": cid,
                    "pillar_key": p.pillar_key,
                    "label_vi": p.label_vi,
                    "weight_pct": f"{p.weight_pct:.0f}%",
                    "score": p.score,
                    "status_label_vi": p.status_label_vi,
                    "summary_vi": p.summary_vi,
                }
            )

        branches_payload: list[dict[str, Any]] = []
        for b in ov.branch_scorecard[:10]:
            cid = bundle.next_cite_id()
            bundle.ledger.add_entity_label(b.location_name)
            bundle.ledger.add_fact(
                fact_id=f"health:branch:{b.location_id}",
                cite=AssistantCitationItem(
                    cite_id=cid,
                    fact_id=f"health:branch:{b.location_id}",
                    source_tool="analyze_business_health",
                    source_tool_label_vi="Điểm sức khỏe chi nhánh",
                    label_vi=f"Sức khỏe {b.location_name}",
                    formatted_value=f"{b.overall_score:.2f}/100 ({b.health_grade_label_vi}) · Doanh thu {_fmt_vnd(b.revenue)}",
                    raw_value=b.overall_score,
                    unit="điểm",
                    period_label=period_str,
                    scope_label_vi=b.location_name,
                    snapshot_id=ov.snapshot_id,
                    deep_link_href=f"/analytics?tab=health&location_id={b.location_id}",
                ),
                value=b.overall_score,
                kind="count",
            )
            bundle.ledger.add_supporting_value(
                fact_id=f"health:branch:{b.location_id}:rev",
                cite_id=cid,
                label_vi=f"Doanh thu {b.location_name}",
                value=b.revenue,
                kind="currency",
                source_tool="analyze_business_health",
            )
            if b.gross_margin_pct is not None:
                bundle.ledger.add_supporting_value(
                    fact_id=f"health:branch:{b.location_id}:gm",
                    cite_id=cid,
                    label_vi=f"Biên lãi {b.location_name}",
                    value=b.gross_margin_pct,
                    kind="percent",
                    source_tool="analyze_business_health",
                )
            branches_payload.append(
                {
                    "cite_id": cid,
                    "location_name": b.location_name,
                    "overall_score": b.overall_score,
                    "health_grade_label_vi": b.health_grade_label_vi,
                    "revenue": _fmt_vnd(b.revenue),
                    "gross_margin_pct": _fmt_pct(b.gross_margin_pct) if b.gross_margin_pct is not None else None,
                    "weakest_pillar_label_vi": b.weakest_pillar_label_vi,
                    "weakest_pillar_score": b.weakest_pillar_score,
                }
            )

        bundle.facts_payloads.append(
            {
                "tool": "analyze_business_health",
                "scope_label": ov.scope_label_vi,
                "window_days": ov.window_days,
                "period_label": period_str,
                "overall_score": ov.overall_score,
                "overall_cite": c_overall,
                "health_grade_label_vi": ov.health_grade_label_vi,
                "summary_vi": ov.summary_vi,
                "pillars": pillars_payload,
                "red_flags": [
                    {
                        "severity": rf.severity,
                        "title_vi": rf.title_vi,
                        "evidence_vi": rf.evidence_vi,
                    }
                    for rf in ov.red_flags
                ],
                "branch_scorecard": branches_payload,
            }
        )
        emitted = len(bundle.ledger.facts) - before_facts
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="analyze_business_health",
            tool_label_vi="Chấm điểm sức khỏe doanh nghiệp & chi nhánh 6 trụ cột",
            status="SUCCEEDED",
            arguments_summary_vi=f"Phạm vi: {ov.scope_label_vi} · Cửa sổ {ov.window_days} ngày",
            snapshot_id=ov.snapshot_id,
            facts_emitted_count=emitted,
        )


    def _run_open_decisions(
        self,
        bundle: ToolExecutionBundle,
        *,
        call_idx: int,
        args: OpenDecisionsToolArgs,
    ) -> AssistantToolCallAudit:
        eff_loc = self._resolve_effective_location_id(args.location_id)
        label = ALLOWLISTED_TOOL_SPECS["query_open_decisions"].display_name_vi
        with session_scope(self._settings) as session:
            board = get_policy_board(
                session,
                settings=self._settings,
                current_user=self._user,
                location_id=eff_loc,
                page_size=100,
            )
        place = next((p.location_name for p in board.locations if p.location_id == eff_loc), None)
        scope_label = place or ("Các cơ sở được phân quyền" if self._is_scoped else "Toàn chuỗi")
        period = f"Số bán đến {board.as_of_sales_date:%d/%m/%Y}" if board.as_of_sales_date else "Hiện tại"
        before_facts = len(bundle.ledger.facts)
        bundle.data_classification = board.data_classification
        bundle.is_demo = board.data_classification != "REAL_DATA"
        if bundle.pinned_snapshot_id is None:
            bundle.pinned_snapshot_id = f"decisions_{board.as_of_sales_date or 'none'}"
        link = "/decisions" + (f"?location_id={eff_loc}" if eff_loc else "")

        def cite(fact_id: str, label_vi: str, value: float, display: str, *, kind: str = "count") -> str:
            cite_id = bundle.next_cite_id()
            bundle.ledger.add_fact(
                fact_id=fact_id,
                cite=AssistantCitationItem(
                    cite_id=cite_id,
                    fact_id=fact_id,
                    source_tool="query_open_decisions",
                    source_tool_label_vi=label,
                    label_vi=label_vi,
                    formatted_value=display,
                    raw_value=float(value),
                    unit="VND" if kind == "currency" else ("%" if kind == "percent" else "đơn vị"),
                    currency="VND" if kind == "currency" else None,
                    period_label=period,
                    scope_label_vi=scope_label,
                    snapshot_id=bundle.pinned_snapshot_id,
                    deep_link_href=link,
                ),
                value=value,
                kind=kind,  # type: ignore[arg-type]
            )
            return cite_id

        cite("decisions:open", "Quyết định đang chờ xử lý", board.undecided_count, _fmt_int(board.undecided_count))
        waiting = [card for card in board.cards if card.state != "DOCUMENT_OPEN"]
        # The most urgent ones of every lane, so an answer about prices is not crowded out by restocking
        chosen = [card for lane in _DECISION_LANE_LABELS_VI for card in [c for c in waiting if c.lane == lane][:4]]
        rows: list[dict[str, Any]] = []
        for index, card in enumerate(chosen, start=1):
            bundle.ledger.add_entity_label(card.product_name)
            bundle.ledger.add_entity_label(card.location_name)
            cite_id = cite(
                f"decisions:card:{index}",
                f"{card.product_name} ({card.location_name})",
                card.sellable_units,
                card.proposal_vi,
            )
            numbers: tuple[tuple[str, float | int | None, str], ...] = (
                ("central", card.central_units, "count"),
                ("daily", card.daily_units, "count"),
                ("cover", card.days_of_cover, "count"),
                ("demand", card.demand_in_horizon_units, "count"),
                ("expiry", card.near_expiry_units, "count"),
                ("excess", card.excess_units, "count"),
                ("minimum", card.minimum_stock_units, "count"),
                ("growth", card.growth_pct, "percent"),
                ("margin", card.gross_margin_pct, "percent"),
                ("discount", card.suggested_discount_pct, "percent"),
                ("price", card.average_price_vnd, "currency"),
                ("list_price", card.list_price_vnd, "currency"),
                ("new_price", card.suggested_price_vnd, "currency"),
            )
            for key, value, kind in numbers:
                bundle.ledger.add_supporting_value(
                    fact_id=f"decisions:card:{index}:{key}",
                    cite_id=cite_id,
                    label_vi=f"{card.product_name} {key}",
                    value=value,
                    kind=kind,  # type: ignore[arg-type]
                    source_tool="query_open_decisions",
                )
            for number_index, number in enumerate(numbers_in_text(card.proposal_vi + " " + card.headline_vi)):
                bundle.ledger.add_supporting_value(
                    fact_id=f"decisions:card:{index}:text:{number_index}",
                    cite_id=cite_id,
                    label_vi=card.product_name,
                    value=number[0],
                    kind=number[1],
                    source_tool="query_open_decisions",
                )
            rows.append(
                {
                    "nhom": _DECISION_LANE_LABELS_VI[card.lane],
                    "mat_hang": card.product_name,
                    "co_so": card.location_name,
                    "muc_do": {"CRITICAL": "rất gấp", "WARNING": "gấp"}.get(card.severity, "theo dõi"),
                    "ton_tai_co_so": f"{_fmt_int(card.sellable_units)} {card.unit}",
                    **({"ton_kho_tong": f"{_fmt_int(card.central_units)} {card.unit}"} if card.central_units is not None else {}),
                    **({"du_ban_ngay": f"{card.days_of_cover:.1f}".replace(".", ",")} if card.days_of_cover is not None else {}),
                    "ly_do": card.headline_vi,
                    "de_xuat": card.proposal_vi,
                }
            )
        bundle.facts_payloads.append(
            {
                "tool": "query_open_decisions",
                "pham_vi": scope_label,
                "tinh_den": period,
                "tong_quyet_dinh_dang_cho": board.undecided_count,
                "so_luong_theo_nhom": {
                    _DECISION_LANE_LABELS_VI[lane]: count for lane, count in board.lane_counts.items()
                },
                "theo_co_so": [
                    {"co_so": p.location_name, "dang_cho": p.undecided_count, "rat_gap": p.urgent_count}
                    for p in board.locations
                    if p.is_store and (eff_loc is None or p.location_id == eff_loc)
                ],
                "viec_can_lam_truoc": rows,
            }
        )
        for number in {*board.lane_counts.values(), *(p.undecided_count for p in board.locations)}:
            bundle.ledger.add_supporting_value(
                fact_id=f"decisions:count:{number}",
                cite_id=bundle.ledger.citations[-1].cite_id,
                label_vi="Số quyết định đang chờ",
                value=number,
                kind="count",
                source_tool="query_open_decisions",
            )
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id="query_open_decisions",
            tool_label_vi=label,
            status="SUCCEEDED",
            arguments_summary_vi=f"Phạm vi: {scope_label} · {period}",
            snapshot_id=bundle.pinned_snapshot_id,
            facts_emitted_count=len(bundle.ledger.facts) - before_facts,
        )


@dataclass(frozen=True)
class PlannedToolInvocation:
    tool_name: str
    arguments: dict[str, Any]
    build_chart: bool = False
    build_report: bool = False


def infer_scope_adjustments_from_question(
    question: str,
    base_scope: AssistantScopeState,
    *,
    places: Sequence[QuestionPlace] = (),
    last_sales_day: date | None = None,
) -> AssistantScopeState:
    """Upgrade grain, compare_mode, or horizon naturally when explicitly requested in Vietnamese.

    With ``places`` and ``last_sales_day`` the store and the period named in the question are used too, and a
    question that names no period is about the last 30 days of sales.
    """
    q_low = question.lower()
    next_grain = base_scope.grain
    next_compare = base_scope.compare_mode
    next_horizon = base_scope.forecast_horizon

    if re.search(r"\btheo\s+tháng\b|\bhàng\s+tháng\b|\bmỗi\s+tháng\b", q_low):
        next_grain = "month"
    elif re.search(r"\btheo\s+tuần\b|\bhàng\s+tuần\b|\bmỗi\s+tuần\b", q_low):
        next_grain = "week"
    elif re.search(r"\btheo\s+năm\b|\bhàng\s+năm\b", q_low):
        next_grain = "year"

    if re.search(r"cùng\s+kỳ\s+năm\s+trước|so\s+với\s+năm\s+trước|yoy", q_low):
        next_compare = "same_period_last_year"
    elif re.search(r"kỳ\s+trước|kỳ\s+liền\s+trước|so\s+sánh\s+kỳ|so\s+kỳ|biến\s+động|tăng\s+hay\s+giảm|tháng\s+trước|tuần\s+trước", q_low):
        if next_compare == "none":
            next_compare = "previous_period"

    if re.search(r"\b30\s*ngày\b", q_low):
        next_horizon = 30
    elif re.search(r"\b14\s*ngày\b|\b2\s*tuần\b", q_low):
        next_horizon = 14
    elif re.search(r"\b7\s*ngày\b|\b1\s*tuần\b", q_low):
        next_horizon = 7

    named = stores_named_in(question, places)
    next_location = base_scope.location_id
    if len(named) == 1:
        next_location = named[0].location_id
    elif len(named) > 1 or (places and asks_about_every_store(question)):
        next_location = None

    next_start, next_end = base_scope.start_date, base_scope.end_date
    if last_sales_day is not None:
        period = period_named_in(question, last_sales_day)
        if period is not None:
            next_start, next_end = period
        elif next_start is None and next_end is None:
            next_start, next_end = last_sales_day - timedelta(days=DEFAULT_PERIOD_DAYS - 1), last_sales_day
        if next_start is not None and next_compare == "none":
            next_compare = "previous_period"

    return base_scope.model_copy(
        update={
            "location_id": next_location,
            "start_date": next_start,
            "end_date": next_end,
            "grain": next_grain,
            "compare_mode": next_compare,
            "forecast_horizon": next_horizon,
        }
    )


def plan_initial_tool_calls(
    *,
    question: str,
    scope: AssistantScopeState,
    origin_surface: AssistantOriginSurface,
    origin_widget_id: str | None = None,
    requested_chart_draft: bool = False,
    requested_report_draft: bool = False,
) -> list[PlannedToolInvocation]:
    """Select up to MAX_TOOL_CALLS_PER_TURN allowlisted read tools matching natural Vietnamese questions."""
    q_low = question.lower()
    q_fold = fold(question)
    wants_chart = requested_chart_draft or bool(
        re.search(r"\b(bieu do|do thi|ve|truc quan hoa)\b", q_fold)
    )
    wants_report = requested_report_draft or origin_surface == "reports" or bool(
        re.search(r"\b(tao bao cao|lap bao cao|ban nhap bao cao|xuat bao cao|bang bao cao)\b", q_fold)
    )
    asks_forecast = origin_surface == "forecasting" or bool(
        re.search(r"\b(du bao|sap toi|ngay toi|tuong lai|sai so du bao)\b", q_fold)
    )
    asks_dq = origin_surface == "quality" or bool(
        re.search(r"\b(chat luong du lieu|do moi|hop dong du lieu|ban ghi loi|anh xa nguon|ghep cot|do tin cay nguon)\b", q_fold)
    )
    asks_monitoring = bool(
        re.search(
            r"\b(giam sat du bao|troi lech|sai lech sau ngay chot|canh bao mo|bat thuong dang mo|viec can xu ly)\b",
            q_fold,
        )
    )
    asks_knowledge = origin_widget_id == "KnowledgeLibrary" or bool(
        re.search(
            r"\b(cong thuc|dinh nghia|quy tac|quy chuan|tu dien|huong dan|y nghia|cach tinh|nguyen tac|tai lieu|dai dao dong|mau so|phien chup|kiem ke|mau bao cao|ghi chu)\b",
            q_fold,
        )
    )
    asks_branch = bool(re.search(r"\b(chi nhanh|cua hang|diem ban)\b", q_fold))
    asks_variance = bool(re.search(r"\b(chenh lech|nguyen nhan tang|nguyen nhan giam|gia va luong|dong gop bien dong)\b", q_fold))
    asks_products_or_cats = bool(
        re.search(
            r"\b(san pham|mat hang|ban chay|ban cham|ban nhieu|ban it|e nhat|dat hang|ban duoc|ban gi|ban nhung gi|cai gi|mon nao|hang nao|mua nhieu|top|xep hang|danh muc|nganh hang|co cau|pareto)\b",
            q_fold,
        )
    )
    asks_inventory = bool(
        re.search(
            r"\b(ton kho|con bao nhieu|ton bao nhieu|het hang|sap het|thieu hang|kho tong|kho trung tam|lo hang|can date|sap het han|het han|han su dung|gia ban|bao nhieu tien|tim san pham|kiem kho|ton dong|ton nhieu)\b",
            q_fold,
        )
    )
    asks_cashflow_or_purchasing = bool(
        re.search(
            r"\b(dong tien|thu chi|tien thu|tien chi|thuc thu|thuc chi|phieu chi|chi nhap hang|phieu nhap|don mua|mua hang|nha cung cap|cong no|con no|phai tra|nhap kho|thanh toan nha cung cap)\b",
            q_fold,
        )
    )
    asks_online_or_service = bool(
        re.search(
            r"\b(don online|don truc tuyen|website|storefront|giao hang|dong goi|shipper|van chuyen|cho xac nhan|dang giao|hoan tra|tra hang|hoan tien|huy don|danh gia|nhan xet|may sao|sao dich vu|cskh|ho tro khach|khieu nai|phieu ho tro|tin nhan khach)\b",
            q_fold,
        )
    )
    asks_customers = origin_surface == "customers" or bool(
        re.search(
            r"\b(khach hang|phan nhom khach|phan khuc khach|ty le quay lai|mua lap lai|khach quay lai|rfm|cohort)\b",
            q_fold,
        )
    )
    asks_marketing = bool(
        re.search(
            r"\b(khuyen mai|chien dich|ma uu dai|ma giam gia|coupon|voucher|chiet khau chien dich)\b",
            q_fold,
        )
    )
    asks_recommender = bool(
        re.search(
            r"\b(mua kem|ban cheo|goi y san pham|cap san pham|mua chung|gio hang|nang cap san pham)\b",
            q_fold,
        )
    )
    asks_causal = bool(
        re.search(
            r"\b(thu nghiem|doi chung|tac dong nhan qua|a/b|chenh lech kep|hieu qua quyet dinh|khoang uoc luong tac dong)\b",
            q_fold,
        )
    )
    asks_health = bool(
        re.search(
            r"\b(suc khoe(?: doanh nghiep| chi nhanh| kinh doanh)?|diem suc khoe|tru cot suc khoe|chan doan suc khoe|tinh trang kinh doanh|chi nhanh nao yeu|chi nhanh nao khoe)\b",
            q_fold,
        )
    )
    # "Cơ sở nào lãi nhất", "so sánh 5 cơ sở": the figures of every store are in the profit overview
    compares_stores = scope.location_id is None and bool(
        re.search(
            r"\b(?:(?:cac|tung|moi|giua|nam|\d+) (?:co so|chi nhanh|cua hang)"
            r"|(?:co so|chi nhanh|cua hang) nao)\b",
            q_fold,
        )
    )
    names_profit = bool(
        re.search(
            r"\b(gia von|cogs|lai(?! suat)|loi lo|(?:ban|bi|dang|thua) lo|loi nhuan|bien mong)\b",
            q_fold,
        )
    )

    asks_profit = names_profit or compares_stores
    # Accounts without cost access still get the revenue of each store
    asks_branch = asks_branch or (compares_stores and not names_profit)

    asks_decisions = bool(
        re.search(
            r"\b(quyet dinh|can nhap|nhap gap|nhap hang|nhap them|bo sung hang|sap het|het hang|thieu hang|dieu chuyen|xa ton|xa hang|ton (?:qua )?nhieu|ton dong|het han|han dung|bien mong|chinh gia|tang gia|giam gia ban|can lam gi|viec can|nen lam gi|uu tien)\b",
            q_fold,
        )
    )
    asks_live_today_or_summary = bool(
        re.search(
            r"\b(hom nay|hom qua|tinh hinh|tom tat|tong quan|co gi|ra sao|the nao|kenh ban|tai quay)\b",
            q_fold,
        )
    )

    planned: list[PlannedToolInvocation] = []

    # Live real-time sales + top products (revenue & quantity) + branches + channels whenever user asks
    # about today/yesterday, best/worst sellers, what sold, channel split, or general situation.
    if (asks_products_or_cats or asks_live_today_or_summary) and not (compares_stores and names_profit):
        planned.append(
            PlannedToolInvocation(
                tool_name="query_live_sales_and_products_snapshot",
                arguments={
                    "start_date": scope.start_date,
                    "end_date": scope.end_date,
                    "location_id": scope.location_id,
                    "category": scope.category,
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_cashflow_or_purchasing:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_purchasing_and_cashflow_overview",
                arguments={
                    "start_date": scope.start_date,
                    "end_date": scope.end_date,
                    "location_id": scope.location_id,
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_online_or_service:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_online_orders_reviews_and_cskh",
                arguments={
                    "start_date": scope.start_date,
                    "end_date": scope.end_date,
                    "location_id": scope.location_id,
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_inventory:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_live_inventory_and_product_lookup",
                arguments={
                    "location_id": scope.location_id,
                    "search_query": question[:240],
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_decisions:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_open_decisions",
                arguments={"location_id": scope.location_id},
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_health:
        win_days: Literal[7, 30, 90] = (
            7 if re.search(r"\b7\s*ngay\b", q_fold) else (90 if re.search(r"\b90\s*ngay|quy\b", q_fold) else 30)
        )
        planned.append(
            PlannedToolInvocation(
                tool_name="analyze_business_health",
                arguments={
                    "window_days": win_days,
                    "start_date": scope.start_date,
                    "end_date": scope.end_date,
                    "location_id": scope.location_id,
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_profit:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_profitability_overview",
                arguments={
                    "start_date": scope.start_date,
                    "end_date": scope.end_date,
                    "location_id": scope.location_id,
                    "category": scope.category,
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_causal:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_causal_impact_overview",
                arguments={"location_id": scope.location_id},
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_recommender:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_product_recommendations_overview",
                arguments={
                    "as_of_date": scope.end_date,
                    "location_id": scope.location_id,
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_marketing:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_marketing_campaigns_overview",
                arguments={
                    "as_of_date": scope.end_date,
                    "location_id": scope.location_id,
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_customers:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_customer_segments_overview",
                arguments={
                    "window_days": 365,
                    "as_of_date": scope.end_date,
                    "location_id": scope.location_id,
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_knowledge:
        planned.append(
            PlannedToolInvocation(
                tool_name="search_governed_knowledge_docs",
                arguments={
                    "query": question[:240],
                    "top_k": 3,
                    "location_id": scope.location_id,
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_monitoring:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_forecast_and_anomaly_monitoring",
                arguments={
                    "include_open_alerts": True,
                    "horizon": scope.forecast_horizon,
                    "location_id": scope.location_id,
                },
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_dq:
        planned.append(
            PlannedToolInvocation(
                tool_name="query_data_quality_and_source_trust",
                arguments={"include_mapping_governance": True},
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_forecast:
        fc_scope_type: str = "overall"
        if scope.location_id:
            fc_scope_type = "location"
        elif scope.product_id:
            fc_scope_type = "product"
        elif scope.category:
            fc_scope_type = "category"
        target_m = "revenue"
        if re.search(r"\bsan luong du bao|nhu cau so luong\b", q_fold):
            target_m = "quantity"
        elif re.search(r"\bso don du bao|du bao don hang\b", q_fold):
            target_m = "order_count"
        planned.append(
            PlannedToolInvocation(
                tool_name="query_scoped_forecast",
                arguments={
                    "scope_type": fc_scope_type,
                    "target_metric": target_m,
                    "horizon": scope.forecast_horizon,
                    "category": scope.category,
                    "product_id": scope.product_id,
                    "location_id": scope.location_id,
                },
                build_chart=wants_chart,
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and wants_report:
        rep_type: ReportType = scope.report_type or "daily_revenue"
        if scope.report_type is None:
            if asks_inventory:
                rep_type = "current_inventory"
            elif asks_branch:
                rep_type = "store_performance"
            elif asks_products_or_cats:
                rep_type = "product_performance"
            elif asks_variance:
                rep_type = "variance_comparison"
            elif asks_forecast:
                rep_type = "revenue_forecast_7d"
            elif scope.compare_mode != "none" or scope.grain in ("week", "month", "year"):
                rep_type = "period_revenue"
        planned.append(
            PlannedToolInvocation(
                tool_name="preview_business_report",
                arguments={
                    "report_type": rep_type,
                    "grain": scope.grain if scope.grain in ("week", "month", "year") else None,
                    "compare_mode": scope.compare_mode,
                    "start_date": scope.start_date,
                    "end_date": scope.end_date,
                    "category": scope.category,
                    "product_id": scope.product_id,
                    "channel": scope.channel,
                    "location_id": scope.location_id,
                },
                build_report=wants_report,
            )
        )

    # Core semantic metrics when asking KPIs, period comparisons, trends, or general overview
    if len(planned) < MAX_TOOL_CALLS_PER_TURN and (
        not planned
        or scope.compare_mode != "none"
        or wants_chart
        or bool(re.search(r"\b(doanh thu|don hang|san luong|gia tri don|xu huong|tong quan)\b", q_fold))
    ):
        planned.append(
            PlannedToolInvocation(
                tool_name="query_semantic_metrics",
                arguments={
                    "metric_ids": list(ALL_METRIC_IDS),
                    "grain": scope.grain,
                    "compare_mode": scope.compare_mode,
                    "start_date": scope.start_date,
                    "end_date": scope.end_date,
                    "category": scope.category,
                    "product_id": scope.product_id,
                    "channel": scope.channel,
                    "location_id": scope.location_id,
                },
                build_chart=wants_chart and not asks_products_or_cats and not asks_branch,
            )
        )

    if len(planned) < MAX_TOOL_CALLS_PER_TURN and (asks_products_or_cats or asks_branch or asks_variance):
        focus_dim = (
            "branches"
            if asks_branch
            else ("variance_bridge" if asks_variance else ("categories" if "danh muc" in q_fold or "co cau" in q_fold else "products"))
        )
        planned.append(
            PlannedToolInvocation(
                tool_name="query_deep_analytics_breakdown",
                arguments={
                    "focus_dimension": focus_dim,
                    "grain": scope.grain,
                    "compare_mode": scope.compare_mode if scope.compare_mode != "none" else "previous_period",
                    "start_date": scope.start_date,
                    "end_date": scope.end_date,
                    "category": scope.category,
                    "product_id": scope.product_id,
                    "channel": scope.channel,
                    "location_id": scope.location_id,
                },
                build_chart=wants_chart,
            )
        )

    # When user asks a broad "hôm nay thế nào / tình hình hôm nay", also include open decisions & online pulse if slots remain
    if len(planned) < MAX_TOOL_CALLS_PER_TURN and asks_live_today_or_summary and not asks_decisions and not asks_forecast:
        if re.search(r"\b(hom nay|tinh hinh|tom tat|tong quan|co gi)\b", q_fold):
            planned.append(
                PlannedToolInvocation(
                    tool_name="query_open_decisions",
                    arguments={"location_id": scope.location_id},
                )
            )
            if len(planned) < MAX_TOOL_CALLS_PER_TURN and not asks_online_or_service:
                planned.append(
                    PlannedToolInvocation(
                        tool_name="query_online_orders_reviews_and_cskh",
                        arguments={
                            "start_date": scope.start_date,
                            "end_date": scope.end_date,
                            "location_id": scope.location_id,
                        },
                    )
                )

    return planned[:MAX_TOOL_CALLS_PER_TURN]
