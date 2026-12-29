"""Deterministic inventory-aware decision support engine grounded in Sales, Inventory, and verified Forecast."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP

from fastapi.exceptions import RequestValidationError

from app.core.config import DEFAULT_DATA_PATH, Settings
from app.core.errors import DataSourceUnavailableError, DecisionContextInvalidError, GoldDatasetNotReadyError
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.ml.repository import ForecastRepository
from app.modules.analytics.repository import AnalyticsDataRepository
from app.modules.analytics.schemas import (
    BusinessAnalyticsResponse,
    CategoryBreakdownItem,
    TopProductItem,
)
from app.modules.recommendations.repository import (
    InventoryDecisionContext,
    InventoryProductRecord,
)
from app.modules.recommendations.schemas import (
    AlertFilter,
    AppliedProductAlertFilter,
    AppliedRecommendationsFilter,
    ConcentrationEvidence,
    DecisionDailyTrendPoint,
    DecisionExpiryContext,
    DecisionProfitabilityContext,
    DecisionWorkSummary,
    ForecastContextSummary,
    InventorySummary,
    LinkedDecisionProposalBrief,
    OverviewStatus,
    PeriodSummary,
    ProductAlertSeverity,
    ProductAlertType,
    ProductBranchStockItem,
    ProductDecisionAlertItem,
    RecommendationsOverviewResponse,
    RecommendedActionType,
    RevenueDeclineEvidence,
    RuleEvaluationItem,
    WindowDays,
)

RULE_SET_VERSION = "ds-06-v1"
INVENTORY_RULE_SET_VERSION = "decisions-18-v2"

REVENUE_DECLINE_THRESHOLD_PCT = Decimal("-10")
PRODUCT_CONCENTRATION_THRESHOLD_PCT = Decimal("40")
CATEGORY_CONCENTRATION_THRESHOLD_PCT = Decimal("60")
SUGGESTED_ORDER_MISSING_NOTE = "Chưa đủ thông tin để đề xuất"

DECISION_DISCLAIMER = (
    "Các cảnh báo và chỉ số trên được tổng hợp từ quy tắc thống kê tham khảo dựa trên dữ liệu bán hàng "
    "và tồn kho hiện có. Đây không phải quyết định tự động hay cam kết doanh thu; hệ thống chưa có dữ liệu "
    "tồn kho an toàn và thời gian giao hàng của nhà cung cấp nên không tự sinh số lượng đặt hàng và luôn "
    "cần người quản lý xem xét trực tiếp."
)

R1_LIMITATIONS = [
    "Quy tắc so sánh biến động doanh thu giữa hai kỳ liên tiếp, chưa phản ánh nguyên nhân mùa vụ hay khuyến mãi.",
    "Nếu thiếu ngày có giao dịch trong kỳ, hệ thống không tự điền 0 và giữ trạng thái chưa đủ dữ liệu đối chiếu.",
]

R2_LIMITATIONS = [
    "Tỷ trọng doanh thu cao chưa phản ánh biên lợi nhuận thực tế hoặc chi phí vận hành của sản phẩm.",
    "Cần đối chiếu cùng bảng cảnh báo tồn kho từng mặt hàng bên dưới trước khi quyết định nhập thêm.",
]

R3_LIMITATIONS = [
    "Quy tắc phản ánh mức độ tập trung doanh thu theo danh mục, không tự động đề xuất cắt giảm hay mở rộng danh mục.",
    "Chưa tính đến mục tiêu cơ cấu hàng hóa hoặc hợp đồng trưng bày của cửa hàng.",
]

_SEVERITY_SORT_ORDER: dict[ProductAlertSeverity, int] = {
    "CRITICAL": 0,
    "WARNING": 1,
    "INSUFFICIENT_DATA": 2,
    "INFO": 3,
}


def _format_money(amount: int, currency: str) -> str:
    return f"{amount:,}".replace(",", ".") + f" {currency}"


def _round_percent(value: Decimal) -> float:
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _round_decimal_2(numerator: int, denominator: int) -> float:
    if denominator <= 0:
        return 0.0
    value = Decimal(numerator) / Decimal(denominator)
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def normalize_category_filter(category: str | None) -> str | None:
    """Trim category query filter and enforce max length."""
    if category is None:
        return None
    normalized = category.strip()
    if not normalized:
        return None
    if len(normalized) > 120:
        raise RequestValidationError(
            [
                {
                    "loc": ("query", "category"),
                    "msg": "Tên danh mục không được vượt quá 120 ký tự.",
                    "type": "value_error",
                }
            ]
        )
    return normalized


def normalize_search_query(q: str | None) -> str | None:
    """Trim product search query and enforce max length."""
    if q is None:
        return None
    normalized = " ".join(q.strip().split())
    if not normalized:
        return None
    if len(normalized) > 120:
        raise RequestValidationError(
            [
                {
                    "loc": ("query", "q"),
                    "msg": "Từ khóa tìm kiếm không được vượt quá 120 ký tự.",
                    "type": "value_error",
                }
            ]
        )
    return normalized


def ensure_valid_window_bounds(as_of_date: date, window_days: WindowDays) -> None:
    """Prevent date underflow when building contiguous current and previous windows."""
    required_days_back = (2 * window_days) - 1
    if (as_of_date - date.min).days < required_days_back:
        raise RequestValidationError(
            [
                {
                    "loc": ("query", "as_of_date"),
                    "msg": (
                        f"Ngày mốc {as_of_date.isoformat()} quá nhỏ để tạo hai kỳ "
                        f"{window_days} ngày liên tiếp."
                    ),
                    "type": "value_error",
                }
            ]
        )


def _validate_analytics_consistency(
    analytics: BusinessAnalyticsResponse,
    *,
    expected_start: date | None = None,
    expected_end: date | None = None,
) -> None:
    if not analytics.currency.strip() or not analytics.source_label.strip():
        raise DecisionContextInvalidError()

    if analytics.available_date_range is not None:
        if analytics.available_date_range.start_date > analytics.available_date_range.end_date:
            raise DecisionContextInvalidError()

    if (
        analytics.total_revenue < 0
        or analytics.total_orders < 0
        or analytics.total_units_sold < 0
        or analytics.total_records < 0
        or analytics.average_order_value < 0
    ):
        raise DecisionContextInvalidError()

    trend_dates: set[date] = set()
    trend_revenue_sum = 0
    trend_units_sum = 0
    for point in analytics.daily_trend:
        if point.date in trend_dates:
            raise DecisionContextInvalidError()
        if point.revenue < 0 or point.units_sold < 0 or point.orders_count < 0:
            raise DecisionContextInvalidError()
        if expected_start is not None and point.date < expected_start:
            raise DecisionContextInvalidError()
        if expected_end is not None and point.date > expected_end:
            raise DecisionContextInvalidError()
        trend_dates.add(point.date)
        trend_revenue_sum += point.revenue
        trend_units_sum += point.units_sold

    seen_products: set[str] = set()
    prod_revenue_sum = 0
    prod_units_sum = 0
    for prod in analytics.product_breakdown:
        if (
            not prod.product_id
            or not prod.product_name
            or not prod.category
            or prod.product_id in seen_products
            or prod.revenue < 0
            or prod.units_sold < 0
        ):
            raise DecisionContextInvalidError()
        seen_products.add(prod.product_id)
        prod_revenue_sum += prod.revenue
        prod_units_sum += prod.units_sold

    seen_categories: set[str] = set()
    cat_revenue_sum = 0
    cat_units_sum = 0
    for cat in analytics.category_breakdown:
        if (
            not cat.category
            or cat.category in seen_categories
            or cat.revenue < 0
            or cat.units_sold < 0
            or cat.orders_count < 0
            or cat.product_count < 0
        ):
            raise DecisionContextInvalidError()
        seen_categories.add(cat.category)
        cat_revenue_sum += cat.revenue
        cat_units_sum += cat.units_sold

    if analytics.total_records == 0:
        if (
            analytics.total_revenue != 0
            or analytics.total_orders != 0
            or analytics.total_units_sold != 0
            or analytics.average_order_value != 0
            or analytics.daily_trend
            or analytics.product_breakdown
            or analytics.category_breakdown
        ):
            raise DecisionContextInvalidError()
        return

    if (
        not analytics.daily_trend
        or not analytics.product_breakdown
        or not analytics.category_breakdown
    ):
        raise DecisionContextInvalidError()

    if (
        trend_revenue_sum != analytics.total_revenue
        or trend_units_sum != analytics.total_units_sold
        or prod_revenue_sum != analytics.total_revenue
        or prod_units_sum != analytics.total_units_sold
        or cat_revenue_sum != analytics.total_revenue
        or cat_units_sum != analytics.total_units_sold
    ):
        raise DecisionContextInvalidError()


def _validate_provenance_alignment(*responses: BusinessAnalyticsResponse) -> None:
    if not responses:
        return
    baseline = (
        responses[0].data_mode,
        responses[0].is_demo,
        responses[0].source_label,
        responses[0].source_layer,
        responses[0].currency,
        responses[0].updated_at,
    )
    for item in responses[1:]:
        current = (
            item.data_mode,
            item.is_demo,
            item.source_label,
            item.source_layer,
            item.currency,
            item.updated_at,
        )
        if current != baseline:
            raise DecisionContextInvalidError()


def _to_period_summary(
    analytics: BusinessAnalyticsResponse | None,
    *,
    start_date: date | None,
    end_date: date | None,
    expected_days: WindowDays,
) -> PeriodSummary:
    if analytics is None:
        return PeriodSummary(
            start_date=start_date,
            end_date=end_date,
            expected_days=expected_days,
            observed_days=0,
            total_revenue=0,
            total_orders=0,
            total_units_sold=0,
            total_records=0,
            average_order_value=0,
        )
    return PeriodSummary(
        start_date=start_date,
        end_date=end_date,
        expected_days=expected_days,
        observed_days=len(analytics.daily_trend),
        total_revenue=analytics.total_revenue,
        total_orders=analytics.total_orders,
        total_units_sold=analytics.total_units_sold,
        total_records=analytics.total_records,
        average_order_value=analytics.average_order_value,
    )


def _select_top_product(products: list[TopProductItem]) -> TopProductItem:
    return min(
        products,
        key=lambda item: (-item.revenue, item.product_id, item.product_name, item.category),
    )


def _select_top_category(categories: list[CategoryBreakdownItem]) -> CategoryBreakdownItem:
    return min(categories, key=lambda item: (-item.revenue, item.category))


def _evaluate_r1(
    current_period: PeriodSummary,
    previous_period: PeriodSummary,
    *,
    currency: str,
) -> RuleEvaluationItem:
    title = "Doanh thu kỳ gần nhất giảm từ 10% trở lên"
    base_kwargs = {
        "rule_id": "R1",
        "rule_code": "REVENUE_DECLINE",
        "title": title,
        "metric_name": "revenue_change_percent",
        "threshold_label": "<= -10%",
        "threshold_value": -10.0,
        "limitations": R1_LIMITATIONS,
    }

    if current_period.total_records == 0:
        return RuleEvaluationItem(
            **base_kwargs,
            status="INSUFFICIENT_DATA",
            reason_code="CURRENT_PERIOD_EMPTY",
            severity="INFO",
            observed_value=None,
            summary="Kỳ hiện tại chưa có dữ liệu bán hàng để đối chiếu xu hướng doanh thu.",
            suggested_actions=[],
            evidence=None,
        )

    evidence_base = RevenueDeclineEvidence(
        currency=currency,
        current_revenue=current_period.total_revenue,
        previous_revenue=previous_period.total_revenue,
        absolute_change=current_period.total_revenue - previous_period.total_revenue,
        change_percent=None,
        current_observed_days=current_period.observed_days,
        previous_observed_days=previous_period.observed_days,
        expected_days=current_period.expected_days,
    )

    if current_period.observed_days < current_period.expected_days:
        return RuleEvaluationItem(
            **base_kwargs,
            status="INSUFFICIENT_DATA",
            reason_code="INCOMPLETE_CURRENT_PERIOD",
            severity="INFO",
            observed_value=None,
            summary=(
                f"Kỳ hiện tại mới có {current_period.observed_days}/{current_period.expected_days} "
                "ngày ghi nhận giao dịch nên chưa đủ điều kiện so sánh ngang kỳ."
            ),
            suggested_actions=[],
            evidence=evidence_base,
        )

    if previous_period.total_records == 0:
        return RuleEvaluationItem(
            **base_kwargs,
            status="INSUFFICIENT_DATA",
            reason_code="PREVIOUS_PERIOD_EMPTY",
            severity="INFO",
            observed_value=None,
            summary="Kỳ liền trước không có dữ liệu giao dịch để làm mốc so sánh doanh thu.",
            suggested_actions=[],
            evidence=evidence_base,
        )

    if previous_period.observed_days < previous_period.expected_days:
        return RuleEvaluationItem(
            **base_kwargs,
            status="INSUFFICIENT_DATA",
            reason_code="INCOMPLETE_PREVIOUS_PERIOD",
            severity="INFO",
            observed_value=None,
            summary=(
                f"Kỳ liền trước chỉ có {previous_period.observed_days}/{previous_period.expected_days} "
                "ngày ghi nhận giao dịch nên chưa đủ điều kiện so sánh ngang kỳ."
            ),
            suggested_actions=[],
            evidence=evidence_base,
        )

    if previous_period.total_revenue == 0:
        return RuleEvaluationItem(
            **base_kwargs,
            status="INSUFFICIENT_DATA",
            reason_code="ZERO_PREVIOUS_REVENUE",
            severity="INFO",
            observed_value=None,
            summary="Doanh thu kỳ liền trước bằng 0 nên không thể tính tỷ lệ biến động phần trăm.",
            suggested_actions=[],
            evidence=evidence_base,
        )

    change_ratio = (
        Decimal(current_period.total_revenue - previous_period.total_revenue)
        * Decimal(100)
        / Decimal(previous_period.total_revenue)
    )
    triggered = change_ratio <= REVENUE_DECLINE_THRESHOLD_PCT
    rounded_pct = _round_percent(change_ratio)
    evidence = RevenueDeclineEvidence(
        currency=currency,
        current_revenue=current_period.total_revenue,
        previous_revenue=previous_period.total_revenue,
        absolute_change=current_period.total_revenue - previous_period.total_revenue,
        change_percent=rounded_pct,
        current_observed_days=current_period.observed_days,
        previous_observed_days=previous_period.observed_days,
        expected_days=current_period.expected_days,
    )

    if triggered:
        return RuleEvaluationItem(
            **base_kwargs,
            status="TRIGGERED",
            reason_code=None,
            severity="WARNING",
            observed_value=rounded_pct,
            summary=(
                f"Doanh thu {current_period.expected_days} ngày hiện tại đạt "
                f"{_format_money(current_period.total_revenue, currency)}, giảm {abs(rounded_pct):.2f}% "
                f"so với {_format_money(previous_period.total_revenue, currency)} ở kỳ liền trước "
                "(vượt ngưỡng cảnh báo <= -10%)."
            ),
            suggested_actions=[
                "Rà soát biến động doanh thu từng ngày và từng danh mục trong kỳ hiện tại để khoanh vùng điểm sụt giảm.",
                "Đối chiếu tình trạng hết hàng hoặc tồn kho thấp ở các mặt hàng chủ lực bên dưới.",
            ],
            evidence=evidence,
        )

    sign = "+" if rounded_pct > 0 else ""
    return RuleEvaluationItem(
        **base_kwargs,
        status="NOT_TRIGGERED",
        reason_code=None,
        severity="INFO",
        observed_value=rounded_pct,
        summary=(
            f"Doanh thu {current_period.expected_days} ngày hiện tại đạt "
            f"{_format_money(current_period.total_revenue, currency)} ({sign}{rounded_pct:.2f}% "
            f"so với {_format_money(previous_period.total_revenue, currency)} ở kỳ liền trước), "
            "chưa chạm ngưỡng suy giảm <= -10%."
        ),
        suggested_actions=[],
        evidence=evidence,
    )


def _evaluate_r2(
    current_period: PeriodSummary,
    products: list[TopProductItem],
    *,
    currency: str,
) -> RuleEvaluationItem:
    title = "Tỷ trọng doanh thu tập trung cao ở một sản phẩm"
    base_kwargs = {
        "rule_id": "R2",
        "rule_code": "PRODUCT_REVENUE_CONCENTRATION",
        "title": title,
        "metric_name": "top_product_revenue_share_percent",
        "threshold_label": ">= 40%",
        "threshold_value": 40.0,
        "limitations": R2_LIMITATIONS,
    }

    if current_period.total_records == 0:
        return RuleEvaluationItem(
            **base_kwargs,
            status="INSUFFICIENT_DATA",
            reason_code="CURRENT_PERIOD_EMPTY",
            severity="INFO",
            observed_value=None,
            summary="Kỳ hiện tại chưa có giao dịch để đánh giá mức độ tập trung doanh thu theo sản phẩm.",
            suggested_actions=[],
            evidence=None,
        )

    if current_period.total_revenue == 0 or not products:
        return RuleEvaluationItem(
            **base_kwargs,
            status="INSUFFICIENT_DATA",
            reason_code="ZERO_CURRENT_REVENUE",
            severity="INFO",
            observed_value=None,
            summary="Doanh thu kỳ hiện tại bằng 0 nên chưa thể tính tỷ trọng đóng góp theo sản phẩm.",
            suggested_actions=[],
            evidence=None,
        )

    top_product = _select_top_product(products)
    share_ratio = (
        Decimal(top_product.revenue) * Decimal(100) / Decimal(current_period.total_revenue)
    )
    triggered = share_ratio >= PRODUCT_CONCENTRATION_THRESHOLD_PCT
    rounded_share = _round_percent(share_ratio)
    evidence = ConcentrationEvidence(
        evidence_type="PRODUCT_CONCENTRATION",
        currency=currency,
        entity_id=top_product.product_id,
        entity_name=top_product.product_name,
        category=top_product.category,
        entity_revenue=top_product.revenue,
        total_revenue=current_period.total_revenue,
        share_percent=rounded_share,
        entity_units_sold=top_product.units_sold,
        observed_days=current_period.observed_days,
        expected_days=current_period.expected_days,
    )

    if triggered:
        return RuleEvaluationItem(
            **base_kwargs,
            status="TRIGGERED",
            reason_code=None,
            severity="WARNING",
            observed_value=rounded_share,
            summary=(
                f"Sản phẩm \"{top_product.product_name}\" ({top_product.product_id}) chiếm "
                f"{rounded_share:.2f}% doanh thu kỳ hiện tại "
                f"({_format_money(top_product.revenue, currency)} / "
                f"{_format_money(current_period.total_revenue, currency)}), đạt ngưỡng tập trung >= 40%."
            ),
            suggested_actions=[
                "Kiểm tra tồn kho thực tế và nhịp bán theo ngày của sản phẩm dẫn đầu để chủ động tránh hụt hàng.",
                "Theo dõi thêm các sản phẩm cùng danh mục nhằm phân bổ rủi ro phụ thuộc vào một mặt hàng đơn lẻ.",
            ],
            evidence=evidence,
        )

    return RuleEvaluationItem(
        **base_kwargs,
        status="NOT_TRIGGERED",
        reason_code=None,
        severity="INFO",
        observed_value=rounded_share,
        summary=(
            f"Sản phẩm dẫn đầu \"{top_product.product_name}\" chiếm {rounded_share:.2f}% doanh thu "
            f"kỳ hiện tại ({_format_money(top_product.revenue, currency)} / "
            f"{_format_money(current_period.total_revenue, currency)}), thấp hơn ngưỡng >= 40%."
        ),
        suggested_actions=[],
        evidence=evidence,
    )


def _evaluate_r3(
    current_period: PeriodSummary,
    categories: list[CategoryBreakdownItem],
    *,
    currency: str,
    active_category: str | None,
) -> RuleEvaluationItem:
    title = "Tỷ trọng doanh thu tập trung cao ở một danh mục"
    base_kwargs = {
        "rule_id": "R3",
        "rule_code": "CATEGORY_REVENUE_CONCENTRATION",
        "title": title,
        "metric_name": "top_category_revenue_share_percent",
        "threshold_label": ">= 60%",
        "threshold_value": 60.0,
        "limitations": R3_LIMITATIONS,
    }

    if current_period.total_records == 0:
        return RuleEvaluationItem(
            **base_kwargs,
            status="INSUFFICIENT_DATA",
            reason_code="CURRENT_PERIOD_EMPTY",
            severity="INFO",
            observed_value=None,
            summary="Kỳ hiện tại chưa có giao dịch để đánh giá mức độ tập trung doanh thu theo danh mục.",
            suggested_actions=[],
            evidence=None,
        )

    if active_category is not None:
        return RuleEvaluationItem(
            **base_kwargs,
            status="NOT_APPLICABLE",
            reason_code="CATEGORY_FILTER_ACTIVE",
            severity="INFO",
            observed_value=None,
            summary=(
                f"Quy tắc tập trung danh mục không áp dụng khi đang lọc riêng theo danh mục "
                f"\"{active_category}\"."
            ),
            suggested_actions=[],
            evidence=None,
        )

    if current_period.total_revenue == 0 or not categories:
        return RuleEvaluationItem(
            **base_kwargs,
            status="INSUFFICIENT_DATA",
            reason_code="ZERO_CURRENT_REVENUE",
            severity="INFO",
            observed_value=None,
            summary="Doanh thu kỳ hiện tại bằng 0 nên chưa thể tính tỷ trọng đóng góp theo danh mục.",
            suggested_actions=[],
            evidence=None,
        )

    top_category = _select_top_category(categories)
    share_ratio = (
        Decimal(top_category.revenue) * Decimal(100) / Decimal(current_period.total_revenue)
    )
    triggered = share_ratio >= CATEGORY_CONCENTRATION_THRESHOLD_PCT
    rounded_share = _round_percent(share_ratio)
    evidence = ConcentrationEvidence(
        evidence_type="CATEGORY_CONCENTRATION",
        currency=currency,
        entity_id=None,
        entity_name=top_category.category,
        category=top_category.category,
        entity_revenue=top_category.revenue,
        total_revenue=current_period.total_revenue,
        share_percent=rounded_share,
        entity_units_sold=top_category.units_sold,
        observed_days=current_period.observed_days,
        expected_days=current_period.expected_days,
    )

    if triggered:
        return RuleEvaluationItem(
            **base_kwargs,
            status="TRIGGERED",
            reason_code=None,
            severity="WARNING",
            observed_value=rounded_share,
            summary=(
                f"Danh mục \"{top_category.category}\" chiếm {rounded_share:.2f}% doanh thu kỳ hiện tại "
                f"({_format_money(top_category.revenue, currency)} / "
                f"{_format_money(current_period.total_revenue, currency)}), đạt ngưỡng tập trung >= 60%."
            ),
            suggested_actions=[
                "Đối chiếu số lượng đơn và sản phẩm bán ra ở các danh mục còn lại để xem mức tập trung đến từ nhu cầu mùa vụ hay cơ cấu danh mục.",
                "Theo dõi biến động tỷ trọng danh mục qua các kỳ tiếp theo trước khi điều chỉnh kế hoạch trưng bày hoặc danh mục hàng.",
            ],
            evidence=evidence,
        )

    return RuleEvaluationItem(
        **base_kwargs,
        status="NOT_TRIGGERED",
        reason_code=None,
        severity="INFO",
        observed_value=rounded_share,
        summary=(
            f"Danh mục dẫn đầu \"{top_category.category}\" chiếm {rounded_share:.2f}% doanh thu "
            f"kỳ hiện tại ({_format_money(top_category.revenue, currency)} / "
            f"{_format_money(current_period.total_revenue, currency)}), thấp hơn ngưỡng >= 60%."
        ),
        suggested_actions=[],
        evidence=evidence,
    )


def _resolve_overview_status(
    current_period: PeriodSummary,
    rules: list[RuleEvaluationItem],
) -> OverviewStatus:
    if current_period.total_records == 0:
        return "EMPTY"
    if any(rule.status == "INSUFFICIENT_DATA" for rule in rules):
        return "PARTIAL"
    return "READY"


def _compute_gross_margin_pct(
    selling_price_str: str | None,
    cost_price_str: str | None,
) -> float | None:
    if not selling_price_str or not cost_price_str:
        return None
    try:
        sell = Decimal(selling_price_str)
        cost = Decimal(cost_price_str)
    except Exception:
        return None
    if sell <= 0 or cost < 0:
        return None
    margin = ((sell - cost) / sell) * Decimal(100)
    return float(margin.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _resolve_recommended_action(
    *,
    alert_type: ProductAlertType,
    linked_proposal: LinkedDecisionProposalBrief | None,
    surplus_transfer_branch: str | None,
    preferred_supplier_name: str | None,
) -> tuple[RecommendedActionType, str]:
    if linked_proposal is not None:
        if linked_proposal.status == "PENDING_APPROVAL":
            return "OPEN_PROPOSAL", "Mở đề xuất chờ phê duyệt"
        if linked_proposal.status == "APPROVED":
            return "OPEN_PROPOSAL", "Xem tiến độ thực hiện"
        return "OPEN_PROPOSAL", "Mở đề xuất nháp"

    if alert_type in (
        "OUT_OF_STOCK_WITH_DEMAND",
        "OUT_OF_STOCK",
        "HIGH_DEMAND_LOW_STOCK",
        "BELOW_REORDER_POINT",
    ):
        if surplus_transfer_branch:
            return "TRANSFER", f"Xem phương án điều chuyển từ {surplus_transfer_branch}"
        if preferred_supplier_name:
            return "REPLENISH", f"Lập đề xuất bổ sung (NCC: {preferred_supplier_name})"
        return "REPLENISH", "Lập đề xuất nhập hàng"

    if alert_type == "SLOW_MOVING_HIGH_STOCK":
        return "PROMOTE_OR_REVIEW", "Xem phương án trưng bày / ưu đãi"
    if alert_type == "MISSING_PRODUCT_DATA":
        return "FIX_DATA", "Bổ sung thông tin còn thiếu"
    return "MONITOR", "Theo dõi định kỳ"


def _evaluate_product_inventory_alerts(
    *,
    inventory_ctx: InventoryDecisionContext | None,
    sales_products: list[TopProductItem],
    analytics_data_mode: str,
    analytics_currency: str,
    window_days: WindowDays,
    observed_days: int,
    has_sales_in_period: bool,
    active_category: str | None,
    search_query: str | None,
    alert_filter: AlertFilter,
    can_view_cost: bool = True,
    settings: Settings | None = None,
) -> tuple[
    InventorySummary,
    list[ProductDecisionAlertItem],
    int,
    DecisionProfitabilityContext,
    int,
    int,
]:
    """Evaluate product-level stock vs recent sales alerts without inventing missing stock."""
    empty_profit = DecisionProfitabilityContext(
        can_view_cost=can_view_cost,
        has_cost_data=False,
        note_vi=(
            "Chưa có dữ liệu giá vốn để đánh giá biên lợi nhuận gộp tham khảo."
            if can_view_cost
            else "Tài khoản hiện không có quyền xem giá vốn và biên lợi nhuận gộp."
        ),
    )
    if inventory_ctx is None:
        return (
            InventorySummary(
                status="UNAVAILABLE",
                has_snapshot=False,
                provenance_status="UNAVAILABLE",
                provenance_message="Chưa kết nối được nguồn danh mục sản phẩm và tồn kho.",
            ),
            [],
            0,
            empty_profit,
            0,
            0,
        )

    if not inventory_ctx.products:
        return (
            InventorySummary(
                status="NO_PRODUCTS",
                has_snapshot=False,
                provenance_status="MATCHED",
                provenance_message="Chưa có dữ liệu danh mục sản phẩm để đối chiếu tồn kho.",
                snapshot_date=inventory_ctx.snapshot_date,
                locations_count=inventory_ctx.locations_count,
            ),
            [],
            0,
            empty_profit,
            0,
            0,
        )

    normalized_sales_currency = analytics_currency.strip().upper()
    manifest_ns_mismatch = False
    if settings is not None and settings.analytics_source_mode != "csv":
        paths = PipelinePaths.from_settings(settings)
        uses_gold = settings.analytics_source_mode == "gold" or (
            settings.analytics_source_mode == "auto"
            and settings.data_source_path == DEFAULT_DATA_PATH
        )
        if uses_gold and paths.published_gold_manifest_path.is_file():
            try:
                manifest = load_active_gold_snapshot(paths).manifest
                if (
                    manifest.source_namespace is not None
                    and manifest.source_namespace != inventory_ctx.source_namespace
                ):
                    manifest_ns_mismatch = True
            except GoldDatasetNotReadyError:
                pass

    classification_mismatch = (
        len(inventory_ctx.classifications_found) != 1
        or inventory_ctx.classifications_found != {analytics_data_mode}
    )
    currency_mismatch = (
        len(inventory_ctx.currencies_found) != 1
        or inventory_ctx.currencies_found != {normalized_sales_currency}
    )
    if classification_mismatch or currency_mismatch or manifest_ns_mismatch:
        return (
            InventorySummary(
                status="SOURCE_MISMATCH",
                has_snapshot=False,
                provenance_status="SOURCE_MISMATCH",
                provenance_message=(
                    "Nguồn danh mục sản phẩm hoặc đơn vị tiền tệ hiện không khớp với dữ liệu bán hàng "
                    "nên tạm ẩn đối chiếu tồn kho để tránh sai lệch."
                ),
                snapshot_date=inventory_ctx.snapshot_date,
                total_catalog_products=len(inventory_ctx.products),
                total_active_products=sum(1 for p in inventory_ctx.products if p.status == "ACTIVE"),
                locations_count=inventory_ctx.locations_count,
            ),
            [],
            0,
            empty_profit,
            0,
            0,
        )

    sales_by_id = {item.product_id: item for item in sales_products}
    revenue_rank_by_id = {
        item.product_id: idx
        for idx, item in enumerate(
            sorted(sales_products, key=lambda x: (-x.revenue, -x.units_sold, x.product_id)),
            start=1,
        )
    }

    catalog_by_external: dict[str, InventoryProductRecord] = {
        prod.external_product_id: prod for prod in inventory_ctx.products
    }

    scoped_catalog = [
        prod
        for prod in inventory_ctx.products
        if active_category is None or prod.category == active_category
    ]
    total_active_products = sum(1 for prod in scoped_catalog if prod.status == "ACTIVE")
    total_catalog_products = len(scoped_catalog)

    common_limitations: list[str] = [
        "Chưa có thông tin tồn kho an toàn và thời gian giao hàng của nhà cung cấp để tính số lượng đặt hàng cụ thể.",
    ]
    if observed_days < window_days:
        common_limitations.append(
            f"Trong cửa sổ {window_days} ngày chỉ ghi nhận {observed_days} ngày có giao dịch; không tự suy diễn ngày thiếu."
        )

    # Case: catalog exists, but no inventory snapshot has ever been imported/adjusted.
    if not inventory_ctx.has_inventory_snapshot:
        alerts: list[ProductDecisionAlertItem] = []
        for prod in scoped_catalog:
            sale = sales_by_id.get(prod.external_product_id)
            units_sold = sale.units_sold if sale is not None else 0
            revenue = sale.revenue if sale is not None else 0
            if prod.status != "ACTIVE" and units_sold == 0:
                continue
            target_key = f"PRODUCT:{prod.external_product_id}"
            alerts.append(
                ProductDecisionAlertItem(
                    target_key=target_key,
                    product_id=prod.external_product_id,
                    catalog_public_id=prod.public_id,
                    product_name=prod.product_name,
                    category=prod.category,
                    unit=prod.unit,
                    product_status=prod.status,  # type: ignore[arg-type]
                    alert_type="MISSING_PRODUCT_DATA",
                    severity="INSUFFICIENT_DATA",
                    alert_label="Chưa có dữ liệu kiểm kê tồn kho",
                    summary=(
                        f"Sản phẩm đã bán {units_sold} {prod.unit or 'đơn vị'} trong {window_days} ngày gần đây "
                        "nhưng chưa có bản ghi tồn kho thực tế; hệ thống không tự suy tồn kho từ doanh thu."
                    ),
                    on_hand_quantity=None,
                    reorder_point=prod.reorder_point,
                    threshold_gap=None,
                    units_sold_in_window=units_sold,
                    revenue_in_window=revenue,
                    avg_daily_units_sold=_round_decimal_2(units_sold, window_days),
                    estimated_days_of_cover=None,
                    observed_days=observed_days,
                    expected_days=window_days,
                    selling_price=prod.selling_price,
                    cost_price=prod.cost_price if can_view_cost else None,
                    currency=prod.currency,
                    suggested_order_quantity=None,
                    suggested_order_note=SUGGESTED_ORDER_MISSING_NOTE,
                    limitations=[
                        "Chưa có dữ liệu kiểm kê tồn kho thực tế cho sản phẩm này.",
                        *common_limitations,
                    ],
                    review=inventory_ctx.reviews_by_target.get(target_key),
                    primary_branch_id=inventory_ctx.selected_location_id,
                    primary_branch_name=inventory_ctx.selected_location_name,
                    linked_proposal=inventory_ctx.active_proposals_by_target.get(target_key),
                    recommended_action_type="FIX_DATA",
                    recommended_action_label="Nhập dữ liệu tồn kho",
                    estimated_gross_margin_pct=(
                        _compute_gross_margin_pct(prod.selling_price, prod.cost_price)
                        if can_view_cost
                        else None
                    ),
                )
            )
        summary = InventorySummary(
            status="NO_INVENTORY_SNAPSHOT",
            has_snapshot=False,
            provenance_status="MATCHED",
            provenance_message="Đã có danh mục sản phẩm nhưng chưa có dữ liệu kiểm kê tồn kho.",
            snapshot_date=inventory_ctx.snapshot_date,
            total_active_products=total_active_products,
            total_catalog_products=total_catalog_products,
            total_on_hand_units=None,
            locations_count=inventory_ctx.locations_count,
            missing_data_count=len(alerts),
        )
        filtered = _filter_and_sort_alerts(
            alerts,
            search_query=search_query,
            alert_filter=alert_filter,
        )
        return summary, filtered, len(alerts), empty_profit, 0, 0

    all_alerts: list[ProductDecisionAlertItem] = []
    total_on_hand_units = 0
    out_of_stock_count = 0
    low_stock_count = 0
    high_stock_count = 0
    missing_data_count = 0
    unmatched_sales_count = 0
    products_with_cost_count = 0
    products_missing_cost_count = 0
    low_margin_count = 0
    priority_unaddressed = 0
    priority_with_proposal = 0

    for prod in scoped_catalog:
        sale = sales_by_id.get(prod.external_product_id)
        units_sold = sale.units_sold if sale is not None else 0
        revenue = sale.revenue if sale is not None else 0
        on_hand = prod.on_hand_quantity

        if on_hand is not None:
            total_on_hand_units += on_hand

        if prod.status != "ACTIVE" and units_sold == 0:
            continue

        gross_margin_pct = (
            _compute_gross_margin_pct(prod.selling_price, prod.cost_price)
            if can_view_cost
            else None
        )
        if prod.cost_price is not None:
            products_with_cost_count += 1
            if can_view_cost and gross_margin_pct is not None and gross_margin_pct < 15.0:
                low_margin_count += 1
        else:
            products_missing_cost_count += 1

        avg_daily = _round_decimal_2(units_sold, window_days)
        if units_sold <= 0 or on_hand is None:
            est_days: float | None = None
        elif on_hand == 0:
            est_days = 0.0
        else:
            est_days = round(on_hand / (units_sold / window_days), 1)

        item_limitations = list(common_limitations)
        if prod.cost_price is None:
            item_limitations.append("Chưa có giá vốn nên chưa đánh giá được biên lợi nhuận gộp.")
        if prod.status != "ACTIVE":
            item_limitations.append("Sản phẩm đang ở trạng thái ngừng bán trong danh mục nhưng vẫn có giao dịch trong kỳ.")

        threshold_gap: int | None = None
        alert_type: ProductAlertType
        severity: ProductAlertSeverity
        alert_label: str
        summary_text: str

        if on_hand is None:
            alert_type = "MISSING_PRODUCT_DATA"
            severity = "INSUFFICIENT_DATA"
            alert_label = "Thiếu bản ghi tồn kho"
            summary_text = "Sản phẩm chưa có số liệu tồn kho hiện hành để đối chiếu."
            missing_data_count += 1
        elif on_hand == 0:
            out_of_stock_count += 1
            if prod.reorder_point is not None:
                threshold_gap = prod.reorder_point
            if units_sold > 0:
                alert_type = "OUT_OF_STOCK_WITH_DEMAND"
                severity = "CRITICAL"
                alert_label = "Hết hàng nhưng đang có sức mua"
                summary_text = (
                    f"Tồn kho hiện tại bằng 0 trong khi {window_days} ngày qua đã bán "
                    f"{units_sold} {prod.unit or 'đơn vị'} ({_format_money(revenue, prod.currency)})."
                )
            else:
                alert_type = "OUT_OF_STOCK"
                severity = "WARNING"
                alert_label = "Đã hết tồn kho"
                summary_text = (
                    f"Tồn kho hiện tại bằng 0 và chưa phát sinh giao dịch trong {window_days} ngày qua."
                )
        elif prod.reorder_point is not None and on_hand <= prod.reorder_point:
            low_stock_count += 1
            threshold_gap = max(0, prod.reorder_point - on_hand)
            rank = revenue_rank_by_id.get(prod.external_product_id, 9999)
            is_high_demand = units_sold > 0 and (
                (est_days is not None and est_days <= 7.0)
                or units_sold >= on_hand
                or rank <= 20
            )
            if is_high_demand:
                alert_type = "HIGH_DEMAND_LOW_STOCK"
                severity = "CRITICAL"
                alert_label = "Bán tốt nhưng tồn kho thấp"
                summary_text = (
                    f"Còn {on_hand} {prod.unit or 'đơn vị'} (thấp hơn ngưỡng {prod.reorder_point}); "
                    f"đã bán {units_sold} trong {window_days} ngày qua"
                    + (f", ước đủ bán khoảng {est_days} ngày." if est_days is not None else ".")
                )
            else:
                alert_type = "BELOW_REORDER_POINT"
                severity = "WARNING"
                alert_label = "Tồn kho dưới ngưỡng tối thiểu"
                summary_text = (
                    f"Còn {on_hand} {prod.unit or 'đơn vị'}, thấp hơn ngưỡng tối thiểu {prod.reorder_point}."
                )
        elif prod.reorder_point is None:
            if has_sales_in_period and (units_sold == 0 or (est_days is not None and est_days >= 60.0)):
                alert_type = "SLOW_MOVING_HIGH_STOCK"
                severity = "INFO"
                alert_label = "Bán chậm, tồn kho cao"
                summary_text = (
                    f"Đang tồn {on_hand} {prod.unit or 'đơn vị'} với nhịp bán chậm trong {window_days} ngày qua."
                )
                high_stock_count += 1
            else:
                alert_type = "MISSING_PRODUCT_DATA"
                severity = "INSUFFICIENT_DATA"
                alert_label = "Chưa cấu hình ngưỡng tồn tối thiểu"
                summary_text = (
                    f"Đang tồn {on_hand} {prod.unit or 'đơn vị'}"
                    + (f" và bán {units_sold} trong kỳ, " if has_sales_in_period else ", ")
                    + "nhưng chưa có ngưỡng tối thiểu để đối chiếu cảnh báo."
                )
                missing_data_count += 1
            item_limitations.append("Chưa khai báo ngưỡng tồn kho tối thiểu cho sản phẩm này.")
        elif (
            has_sales_in_period
            and on_hand > prod.reorder_point * 3
            and (units_sold == 0 or (est_days is not None and est_days >= 60.0))
        ):
            alert_type = "SLOW_MOVING_HIGH_STOCK"
            severity = "INFO"
            alert_label = "Bán chậm, tồn kho cao"
            summary_text = (
                f"Đang tồn {on_hand} {prod.unit or 'đơn vị'} (gấp hơn 3 lần ngưỡng {prod.reorder_point}) "
                f"trong khi bán {units_sold} ở kỳ {window_days} ngày."
            )
            high_stock_count += 1
        else:
            alert_type = "HEALTHY"
            severity = "INFO"
            alert_label = "Tồn kho ổn định"
            summary_text = (
                f"Tồn kho hiện tại ({on_hand} {prod.unit or 'đơn vị'}) đang cao hơn ngưỡng tối thiểu ({prod.reorder_point})."
                if has_sales_in_period
                else f"Tồn kho hiện tại ({on_hand} {prod.unit or 'đơn vị'}) đang cao hơn ngưỡng tối thiểu ({prod.reorder_point}); chưa phát sinh giao dịch trong kỳ để đánh giá tốc độ bán."
            )

        target_key = f"PRODUCT:{prod.external_product_id}"
        linked_prop = inventory_ctx.active_proposals_by_target.get(target_key)
        if alert_type in (
            "OUT_OF_STOCK_WITH_DEMAND",
            "OUT_OF_STOCK",
            "HIGH_DEMAND_LOW_STOCK",
            "BELOW_REORDER_POINT",
        ):
            if linked_prop is not None:
                priority_with_proposal += 1
            else:
                priority_unaddressed += 1

        branch_items: list[ProductBranchStockItem] = [
            ProductBranchStockItem(
                location_id=loc_pub,
                location_name=loc_name,
                on_hand_quantity=qty,
                is_out_of_stock=(qty == 0),
                is_low=(prod.reorder_point is not None and qty <= prod.reorder_point),
            )
            for loc_pub, loc_name, qty in prod.branch_stocks
        ]
        if inventory_ctx.selected_location_id:
            primary_branch_id = inventory_ctx.selected_location_id
            primary_branch_name = inventory_ctx.selected_location_name
        elif branch_items:
            worst = branch_items[0]
            if len(branch_items) == 1:
                primary_branch_id = worst.location_id
                primary_branch_name = worst.location_name
            elif worst.is_out_of_stock or worst.is_low:
                affected_cnt = sum(1 for b in branch_items if b.is_out_of_stock or b.is_low)
                primary_branch_id = worst.location_id
                primary_branch_name = (
                    worst.location_name
                    if affected_cnt <= 1
                    else f"{worst.location_name} (+{affected_cnt - 1} chi nhánh)"
                )
            else:
                primary_branch_id = None
                primary_branch_name = f"Toàn chuỗi ({len(branch_items)} chi nhánh)"
        else:
            primary_branch_id = None
            primary_branch_name = inventory_ctx.selected_location_name

        action_type, action_label = _resolve_recommended_action(
            alert_type=alert_type,
            linked_proposal=linked_prop,
            surplus_transfer_branch=prod.surplus_transfer_branch_name,
            preferred_supplier_name=prod.preferred_supplier_name,
        )

        all_alerts.append(
            ProductDecisionAlertItem(
                target_key=target_key,
                product_id=prod.external_product_id,
                catalog_public_id=prod.public_id,
                product_name=prod.product_name,
                category=prod.category,
                unit=prod.unit,
                product_status=prod.status,  # type: ignore[arg-type]
                alert_type=alert_type,
                severity=severity,
                alert_label=alert_label,
                summary=summary_text,
                on_hand_quantity=on_hand,
                sellable_quantity=prod.sellable_quantity,
                in_transit_inbound_quantity=prod.in_transit_inbound_quantity,
                pending_po_inbound_quantity=prod.pending_po_inbound_quantity,
                preferred_supplier_name=prod.preferred_supplier_name,
                preferred_lead_time_days=prod.preferred_lead_time_days,
                preferred_moq_base_units=prod.preferred_moq_base_units,
                preferred_safety_stock_units=prod.preferred_safety_stock_units,
                reorder_point=prod.reorder_point,
                threshold_gap=threshold_gap,
                units_sold_in_window=units_sold,
                revenue_in_window=revenue,
                avg_daily_units_sold=avg_daily,
                estimated_days_of_cover=est_days,
                observed_days=observed_days,
                expected_days=window_days,
                selling_price=prod.selling_price,
                cost_price=prod.cost_price if can_view_cost else None,
                currency=prod.currency,
                suggested_order_quantity=None,
                suggested_order_note=SUGGESTED_ORDER_MISSING_NOTE,
                limitations=item_limitations,
                review=inventory_ctx.reviews_by_target.get(target_key),
                primary_branch_id=primary_branch_id,
                primary_branch_name=primary_branch_name,
                branch_breakdown=branch_items,
                linked_proposal=linked_prop,
                recommended_action_type=action_type,
                recommended_action_label=action_label,
                suggested_transfer_source_branch=prod.surplus_transfer_branch_name,
                estimated_gross_margin_pct=gross_margin_pct,
            )
        )

    for sale in sales_products:
        if sale.product_id in catalog_by_external:
            continue
        unmatched_sales_count += 1
        missing_data_count += 1
        target_key = f"PRODUCT:{sale.product_id}"
        all_alerts.append(
            ProductDecisionAlertItem(
                target_key=target_key,
                product_id=sale.product_id,
                catalog_public_id=None,
                product_name=sale.product_name,
                category=sale.category,
                unit=None,
                product_status="MISSING_IN_CATALOG",
                alert_type="MISSING_PRODUCT_DATA",
                severity="INSUFFICIENT_DATA",
                alert_label="Chưa có trong danh mục sản phẩm",
                summary=(
                    f"Sản phẩm có phát sinh bán {sale.units_sold} đơn vị "
                    f"({_format_money(sale.revenue, normalized_sales_currency)}) nhưng chưa được khai báo "
                    "trong danh mục sản phẩm và tồn kho."
                ),
                on_hand_quantity=None,
                reorder_point=None,
                threshold_gap=None,
                units_sold_in_window=sale.units_sold,
                revenue_in_window=sale.revenue,
                avg_daily_units_sold=_round_decimal_2(sale.units_sold, window_days),
                estimated_days_of_cover=None,
                observed_days=observed_days,
                expected_days=window_days,
                selling_price=None,
                cost_price=None,
                currency=normalized_sales_currency,
                suggested_order_quantity=None,
                suggested_order_note=SUGGESTED_ORDER_MISSING_NOTE,
                limitations=[
                    "Sản phẩm có giao dịch bán hàng nhưng chưa có hồ sơ danh mục và số liệu tồn kho.",
                    *common_limitations,
                ],
                review=inventory_ctx.reviews_by_target.get(target_key),
                primary_branch_id=inventory_ctx.selected_location_id,
                primary_branch_name=inventory_ctx.selected_location_name,
                linked_proposal=inventory_ctx.active_proposals_by_target.get(target_key),
                recommended_action_type="FIX_DATA",
                recommended_action_label="Bổ sung vào danh mục sản phẩm",
            )
        )

    attention_count = out_of_stock_count + low_stock_count
    summary = InventorySummary(
        status="READY",
        has_snapshot=True,
        provenance_status="MATCHED",
        provenance_message=None,
        snapshot_date=inventory_ctx.snapshot_date,
        total_active_products=total_active_products,
        total_catalog_products=total_catalog_products,
        total_on_hand_units=total_on_hand_units,
        ledger_active=inventory_ctx.ledger_active,
        total_in_transit_units=inventory_ctx.total_in_transit_units,
        total_pending_po_inbound_units=inventory_ctx.total_pending_po_inbound_units,
        total_owned_units=(
            total_on_hand_units + inventory_ctx.total_in_transit_units
            if inventory_ctx.ledger_active
            else None
        ),
        locations_count=inventory_ctx.locations_count,
        out_of_stock_count=out_of_stock_count,
        low_stock_count=low_stock_count,
        attention_count=attention_count,
        high_stock_count=high_stock_count,
        missing_data_count=missing_data_count,
        unmatched_sales_products_count=unmatched_sales_count,
    )

    if not can_view_cost:
        profit_ctx = DecisionProfitabilityContext(
            can_view_cost=False,
            has_cost_data=False,
            note_vi="Tài khoản hiện không có quyền xem giá vốn và biên lợi nhuận gộp.",
        )
    elif products_with_cost_count == 0:
        profit_ctx = DecisionProfitabilityContext(
            can_view_cost=True,
            has_cost_data=False,
            products_with_cost_count=0,
            products_missing_cost_count=products_missing_cost_count,
            low_margin_count=0,
            note_vi="Chưa có dữ liệu giá vốn cho các mặt hàng trong phạm vi chọn nên chưa thể đánh giá biên lợi nhuận gộp.",
        )
    else:
        missing_part = (
            f" ({products_missing_cost_count} mặt hàng chưa có giá vốn)"
            if products_missing_cost_count > 0
            else ""
        )
        profit_ctx = DecisionProfitabilityContext(
            can_view_cost=True,
            has_cost_data=True,
            products_with_cost_count=products_with_cost_count,
            products_missing_cost_count=products_missing_cost_count,
            low_margin_count=low_margin_count,
            note_vi=(
                f"Biên lợi nhuận gộp ước tính từ giá bán trừ giá vốn nhập trên {products_with_cost_count} mặt hàng"
                f"{missing_part}; chưa trừ chi phí mặt bằng, nhân sự và vận hành (không phải lợi nhuận ròng)."
            ),
        )

    filtered = _filter_and_sort_alerts(
        all_alerts,
        search_query=search_query,
        alert_filter=alert_filter,
    )
    return (
        summary,
        filtered,
        len(all_alerts),
        profit_ctx,
        priority_unaddressed,
        priority_with_proposal,
    )


def _filter_and_sort_alerts(
    alerts: list[ProductDecisionAlertItem],
    *,
    search_query: str | None,
    alert_filter: AlertFilter,
) -> list[ProductDecisionAlertItem]:
    filtered = alerts
    if search_query:
        needle = search_query.lower()
        filtered = [
            item
            for item in filtered
            if needle in item.product_id.lower()
            or needle in item.product_name.lower()
            or needle in item.category.lower()
        ]

    if alert_filter == "ATTENTION":
        filtered = [
            item
            for item in filtered
            if item.alert_type
            in (
                "OUT_OF_STOCK_WITH_DEMAND",
                "OUT_OF_STOCK",
                "HIGH_DEMAND_LOW_STOCK",
                "BELOW_REORDER_POINT",
            )
        ]
    elif alert_filter == "OUT_OF_STOCK":
        filtered = [
            item
            for item in filtered
            if item.alert_type in ("OUT_OF_STOCK_WITH_DEMAND", "OUT_OF_STOCK")
        ]
    elif alert_filter == "LOW_STOCK":
        filtered = [
            item
            for item in filtered
            if item.alert_type in ("HIGH_DEMAND_LOW_STOCK", "BELOW_REORDER_POINT")
        ]
    elif alert_filter == "MISSING_DATA":
        filtered = [
            item for item in filtered if item.alert_type == "MISSING_PRODUCT_DATA"
        ]
    elif alert_filter == "HIGH_STOCK":
        filtered = [
            item for item in filtered if item.alert_type == "SLOW_MOVING_HIGH_STOCK"
        ]

    return sorted(
        filtered,
        key=lambda item: (
            _SEVERITY_SORT_ORDER[item.severity],
            -item.revenue_in_window,
            item.on_hand_quantity if item.on_hand_quantity is not None else 10**9,
            item.product_id,
        ),
    )


def build_forecast_context_summary(
    settings: Settings | None,
    *,
    analytics_data_mode: str,
    analytics_currency: str,
    analytics_source_fingerprint: str | None = None,
) -> ForecastContextSummary:
    """Read existing forecast only when active source fingerprint, currency, and provenance match."""
    if settings is None:
        return ForecastContextSummary(
            status="UNAVAILABLE",
            message="Chưa cấu hình đọc dữ liệu dự báo doanh thu.",
        )

    forecast_repo = ForecastRepository(settings=settings)
    try:
        fc_status = forecast_repo.get_status()
    except DataSourceUnavailableError:
        return ForecastContextSummary(
            status="UNAVAILABLE",
            message="Dữ liệu dự báo doanh thu hiện chưa sẵn sàng.",
        )

    if fc_status.status == "NOT_TRAINED":
        return ForecastContextSummary(
            status="NOT_TRAINED",
            message="Chưa có dự báo doanh thu ngắn hạn được kích hoạt.",
        )

    if fc_status.status == "SOURCE_MISMATCH":
        return ForecastContextSummary(
            status="SOURCE_MISMATCH",
            data_classification=fc_status.data_classification,
            message=(
                "Dữ liệu bán hàng hiện tại đã thay đổi so với kỳ dữ liệu trước của phần dự báo, "
                "nên tạm ẩn số dự báo để tránh sai lệch."
            ),
        )

    try:
        active_meta = forecast_repo._active_metadata()
        latest = forecast_repo.get_latest_forecast()
    except Exception:
        return ForecastContextSummary(
            status="SOURCE_MISMATCH",
            message="Dữ liệu dự báo hiện tại không khớp với nguồn dữ liệu đang dùng.",
        )

    normalized_currency = analytics_currency.strip().upper()
    if (
        latest.currency.strip().upper() != normalized_currency
        or latest.data_classification != analytics_data_mode
    ):
        return ForecastContextSummary(
            status="SOURCE_MISMATCH",
            currency=latest.currency,
            data_classification=latest.data_classification,
            message="Đơn vị tiền tệ hoặc phân loại nguồn của phần dự báo không khớp với dữ liệu bán hàng hiện tại.",
        )

    source_fingerprint: str | None = (
        active_meta.source_identity.get("data_fingerprint")
        if active_meta and active_meta.source_identity else active_meta.dataset_checksum if active_meta else None
    )
    if active_meta and active_meta.source_identity and analytics_source_fingerprint != source_fingerprint:
        return ForecastContextSummary(status="SOURCE_MISMATCH", message="Dữ liệu bán hàng đã đổi trong lúc tổng hợp. Vui lòng tải lại.")
    if settings.analytics_source_mode != "csv":
        paths = PipelinePaths.from_settings(settings)
        uses_gold = settings.analytics_source_mode == "gold" or (
            settings.analytics_source_mode == "auto"
            and settings.data_source_path == DEFAULT_DATA_PATH
        )
        if uses_gold and paths.published_gold_manifest_path.is_file():
            try:
                manifest = load_active_gold_snapshot(paths).manifest
                accepted_fingerprints = {
                    fp
                    for fp in (manifest.source_checksum_sha256, manifest.data_fingerprint)
                    if fp
                }
                if (
                    active_meta is not None
                    and accepted_fingerprints
                    and (
                        active_meta.source_identity.get("data_fingerprint")
                        if active_meta.source_identity else active_meta.dataset_checksum
                    ) not in accepted_fingerprints
                ):
                    return ForecastContextSummary(
                        status="SOURCE_MISMATCH",
                        data_classification=manifest.data_classification,
                        message=(
                            "Dữ liệu bán hàng hiện tại đã thay đổi so với phiên dự báo gần nhất, "
                            "nên tạm ẩn số dự báo để tránh sai lệch."
                        ),
                    )
                source_fingerprint = manifest.data_fingerprint or manifest.source_checksum_sha256
            except GoldDatasetNotReadyError:
                pass

    return ForecastContextSummary(
        status="READY",
        forecast_horizon=latest.forecast_horizon,
        forecast_start_date=latest.forecast_start_date,
        forecast_end_date=latest.forecast_end_date,
        cutoff_date=latest.cutoff_date,
        total_forecast_revenue=latest.total_forecast_revenue,
        currency=latest.currency,
        data_classification=latest.data_classification,
        source_fingerprint=source_fingerprint,
        message=(
            f"Dự báo tổng doanh thu {latest.forecast_horizon} ngày tiếp theo "
            f"({latest.forecast_start_date.isoformat()} đến {latest.forecast_end_date.isoformat()}) "
            f"ước đạt {_format_money(latest.total_forecast_revenue, latest.currency)}."
        ),
    )


def build_recommendations_overview(
    repository: AnalyticsDataRepository,
    *,
    window_days: WindowDays = 7,
    as_of_date: date | None = None,
    category: str | None = None,
    q: str | None = None,
    alert_filter: AlertFilter = "ALL",
    inventory_ctx: InventoryDecisionContext | None = None,
    settings: Settings | None = None,
    location_id: str | None = None,
    allowed_channels: tuple[str, ...] | None = None,
    allowed_location_ids: tuple[str, ...] | None = None,
    can_view_cost: bool = True,
    limit: int | None = None,
) -> RecommendationsOverviewResponse:
    """Evaluate grounded decision-support rules combining Sales, Inventory, and verified Forecast."""
    normalized_category = normalize_category_filter(category)
    normalized_q = normalize_search_query(q)
    if as_of_date is not None:
        ensure_valid_window_bounds(as_of_date, window_days)

    meta_kwargs: dict[str, object] = {}
    if location_id is not None:
        meta_kwargs["location_id"] = location_id
    if allowed_channels is not None:
        meta_kwargs["allowed_channels"] = allowed_channels
    if allowed_location_ids is not None:
        meta_kwargs["allowed_location_ids"] = allowed_location_ids
    metadata = (
        repository.get_business_analytics(**meta_kwargs)  # type: ignore[arg-type]
        if meta_kwargs
        else repository.get_business_analytics()
    )
    _validate_analytics_consistency(metadata)

    forecast_context = build_forecast_context_summary(
        settings,
        analytics_data_mode=metadata.data_mode,
        analytics_currency=metadata.currency,
        analytics_source_fingerprint=metadata.source_fingerprint,
    )
    if (
        allowed_channels is not None
        or allowed_location_ids is not None
        or location_id is not None
        or normalized_category
        or normalized_q
        or (
            as_of_date is not None
            and metadata.available_date_range is not None
            and as_of_date != metadata.available_date_range.end_date
        )
    ):
        forecast_context = ForecastContextSummary(
            status="UNAVAILABLE",
            message="Dự báo hiện áp dụng cho tổng doanh thu toàn hệ thống ở ngày dữ liệu mới nhất. Bỏ bộ lọc để xem.",
        )

    resolved_as_of_date = as_of_date
    if resolved_as_of_date is None:
        if metadata.available_date_range is not None:
            resolved_as_of_date = metadata.available_date_range.end_date
            if (resolved_as_of_date - date.min).days < ((2 * window_days) - 1):
                raise DecisionContextInvalidError()
        else:
            empty_period = _to_period_summary(
                None,
                start_date=None,
                end_date=None,
                expected_days=window_days,
            )
            rules = [
                _evaluate_r1(empty_period, empty_period, currency=metadata.currency),
                _evaluate_r2(empty_period, [], currency=metadata.currency),
                _evaluate_r3(
                    empty_period,
                    [],
                    currency=metadata.currency,
                    active_category=normalized_category,
                ),
            ]
            (
                inv_summary,
                prod_alerts,
                total_prod_alerts,
                profit_ctx,
                prio_unaddressed,
                prio_with_prop,
            ) = _evaluate_product_inventory_alerts(
                inventory_ctx=inventory_ctx,
                sales_products=[],
                analytics_data_mode=metadata.data_mode,
                analytics_currency=metadata.currency,
                window_days=window_days,
                observed_days=0,
                has_sales_in_period=False,
                active_category=normalized_category,
                search_query=normalized_q,
                alert_filter=alert_filter,
                can_view_cost=can_view_cost,
                settings=settings,
            )
            expiry_ctx = inventory_ctx.expiry_context if inventory_ctx else DecisionExpiryContext()
            urgent_expiry_unaddressed = sum(
                1
                for item in expiry_ctx.items
                if item.bucket in ("EXPIRED", "EXPIRING_TODAY", "EXPIRING_7D")
                and item.linked_proposal is None
            )
            work_summary = DecisionWorkSummary(
                priority_unaddressed_count=prio_unaddressed + urgent_expiry_unaddressed,
                priority_with_proposal_count=prio_with_prop,
                pending_approval_count=inventory_ctx.pending_approval_count if inventory_ctx else 0,
                in_progress_count=inventory_ctx.in_progress_count if inventory_ctx else 0,
                completed_in_period_count=inventory_ctx.completed_in_period_count if inventory_ctx else 0,
                open_inbox_alerts_count=inventory_ctx.open_inbox_alerts_count if inventory_ctx else 0,
                active_anomalies_count=inventory_ctx.active_anomalies_count if inventory_ctx else 0,
                open_tasks_count=inventory_ctx.open_tasks_count if inventory_ctx else 0,
            )
            truncated = limit is not None and len(prod_alerts) > limit
            sliced_alerts = prod_alerts[:limit] if limit is not None else prod_alerts
            return RecommendationsOverviewResponse(
                data_mode=metadata.data_mode,
                is_demo=metadata.is_demo,
                source_label=metadata.source_label,
                source_layer=metadata.source_layer,
                updated_at=metadata.updated_at,
                currency=metadata.currency,
                status="EMPTY",
                available_date_range=None,
                available_categories=metadata.available_categories,
                applied_filters=AppliedRecommendationsFilter(
                    window_days=window_days,
                    as_of_date=None,
                    category=normalized_category,
                ),
                applied_product_filters=AppliedProductAlertFilter(
                    q=normalized_q,
                    alert_filter=alert_filter,
                ),
                current_period=empty_period,
                previous_period=empty_period,
                triggered_count=0,
                rules=rules,
                inventory_summary=inv_summary,
                product_alerts=sliced_alerts,
                total_product_alerts=total_prod_alerts,
                product_alerts_truncated=truncated,
                has_sales_in_period=False,
                scope_location_id=inventory_ctx.selected_location_id if inventory_ctx else location_id,
                scope_location_name=inventory_ctx.selected_location_name if inventory_ctx else "Toàn hệ thống",
                available_locations=inventory_ctx.available_locations if inventory_ctx else [],
                current_daily_trend=[],
                previous_daily_trend=[],
                expiry_context=expiry_ctx,
                profitability_context=profit_ctx,
                work_summary=work_summary,
                forecast_context=forecast_context,
                limitations=[
                    "Chưa có thông tin tồn kho an toàn và thời gian giao hàng để tự động đề xuất số lượng nhập.",
                ],
                disclaimer=DECISION_DISCLAIMER,
            )

    current_end = resolved_as_of_date
    current_start = resolved_as_of_date - timedelta(days=window_days - 1)
    previous_end = current_start - timedelta(days=1)
    previous_start = previous_end - timedelta(days=window_days - 1)

    curr_kwargs: dict[str, object] = {
        "start_date": current_start,
        "end_date": current_end,
        "category": normalized_category,
    }
    prev_kwargs: dict[str, object] = {
        "start_date": previous_start,
        "end_date": previous_end,
        "category": normalized_category,
    }
    if location_id is not None:
        curr_kwargs["location_id"] = location_id
        prev_kwargs["location_id"] = location_id
    if allowed_channels is not None:
        curr_kwargs["allowed_channels"] = allowed_channels
        prev_kwargs["allowed_channels"] = allowed_channels
    if allowed_location_ids is not None:
        curr_kwargs["allowed_location_ids"] = allowed_location_ids
        prev_kwargs["allowed_location_ids"] = allowed_location_ids

    current_analytics = repository.get_business_analytics(**curr_kwargs)  # type: ignore[arg-type]
    previous_analytics = repository.get_business_analytics(**prev_kwargs)  # type: ignore[arg-type]

    _validate_analytics_consistency(
        current_analytics,
        expected_start=current_start,
        expected_end=current_end,
    )
    _validate_analytics_consistency(
        previous_analytics,
        expected_start=previous_start,
        expected_end=previous_end,
    )
    _validate_provenance_alignment(metadata, current_analytics, previous_analytics)

    current_period = _to_period_summary(
        current_analytics,
        start_date=current_start,
        end_date=current_end,
        expected_days=window_days,
    )
    previous_period = _to_period_summary(
        previous_analytics,
        start_date=previous_start,
        end_date=previous_end,
        expected_days=window_days,
    )

    rules = [
        _evaluate_r1(
            current_period,
            previous_period,
            currency=metadata.currency,
        ),
        _evaluate_r2(
            current_period,
            current_analytics.product_breakdown,
            currency=metadata.currency,
        ),
        _evaluate_r3(
            current_period,
            current_analytics.category_breakdown,
            currency=metadata.currency,
            active_category=normalized_category,
        ),
    ]
    triggered_count = sum(1 for rule in rules if rule.status == "TRIGGERED")
    overview_status = _resolve_overview_status(current_period, rules)

    has_sales_in_period = current_period.total_records > 0
    (
        inv_summary,
        prod_alerts,
        total_prod_alerts,
        profit_ctx,
        prio_unaddressed,
        prio_with_prop,
    ) = _evaluate_product_inventory_alerts(
        inventory_ctx=inventory_ctx,
        sales_products=current_analytics.product_breakdown,
        analytics_data_mode=metadata.data_mode,
        analytics_currency=metadata.currency,
        window_days=window_days,
        observed_days=current_period.observed_days,
        has_sales_in_period=has_sales_in_period,
        active_category=normalized_category,
        search_query=normalized_q,
        alert_filter=alert_filter,
        can_view_cost=can_view_cost,
        settings=settings,
    )

    expiry_ctx = inventory_ctx.expiry_context if inventory_ctx else DecisionExpiryContext()
    urgent_expiry_unaddressed = sum(
        1
        for item in expiry_ctx.items
        if item.bucket in ("EXPIRED", "EXPIRING_TODAY", "EXPIRING_7D")
        and item.linked_proposal is None
    )
    work_summary = DecisionWorkSummary(
        priority_unaddressed_count=prio_unaddressed + urgent_expiry_unaddressed + triggered_count,
        priority_with_proposal_count=prio_with_prop,
        pending_approval_count=inventory_ctx.pending_approval_count if inventory_ctx else 0,
        in_progress_count=inventory_ctx.in_progress_count if inventory_ctx else 0,
        completed_in_period_count=inventory_ctx.completed_in_period_count if inventory_ctx else 0,
        open_inbox_alerts_count=inventory_ctx.open_inbox_alerts_count if inventory_ctx else 0,
        active_anomalies_count=inventory_ctx.active_anomalies_count if inventory_ctx else 0,
        open_tasks_count=inventory_ctx.open_tasks_count if inventory_ctx else 0,
    )

    current_trend = [
        DecisionDailyTrendPoint(
            date=pt.date,
            revenue=pt.revenue,
            orders_count=pt.orders_count,
            units_sold=pt.units_sold,
        )
        for pt in current_analytics.daily_trend
    ]
    previous_trend = [
        DecisionDailyTrendPoint(
            date=pt.date,
            revenue=pt.revenue,
            orders_count=pt.orders_count,
            units_sold=pt.units_sold,
        )
        for pt in previous_analytics.daily_trend
    ]

    truncated = limit is not None and len(prod_alerts) > limit
    sliced_alerts = prod_alerts[:limit] if limit is not None else prod_alerts

    overview_limitations = [
        "Ngưỡng tồn kho tối thiểu và giá vốn là dữ liệu tham khảo ban đầu, chưa bao gồm tồn kho an toàn hay thời gian giao hàng của nhà cung cấp.",
        "Hệ thống không tự suy tồn kho từ doanh thu và không tự động tạo đơn nhập hàng.",
    ]
    if forecast_context.status == "SOURCE_MISMATCH":
        overview_limitations.append(
            "Phần dự báo doanh thu ngắn hạn đang tạm ẩn vì dữ liệu bán hàng hiện tại chưa khớp với kỳ huấn luyện trước đó."
        )

    return RecommendationsOverviewResponse(
        data_mode=metadata.data_mode,
        is_demo=metadata.is_demo,
        source_label=metadata.source_label,
        source_layer=metadata.source_layer,
        updated_at=metadata.updated_at,
        currency=metadata.currency,
        status=overview_status,
        available_date_range=metadata.available_date_range,
        available_categories=metadata.available_categories,
        applied_filters=AppliedRecommendationsFilter(
            window_days=window_days,
            as_of_date=resolved_as_of_date,
            category=normalized_category,
        ),
        applied_product_filters=AppliedProductAlertFilter(
            q=normalized_q,
            alert_filter=alert_filter,
        ),
        current_period=current_period,
        previous_period=previous_period,
        triggered_count=triggered_count,
        rules=rules,
        inventory_summary=inv_summary,
        product_alerts=sliced_alerts,
        total_product_alerts=total_prod_alerts,
        product_alerts_truncated=truncated,
        has_sales_in_period=has_sales_in_period,
        scope_location_id=inventory_ctx.selected_location_id if inventory_ctx else location_id,
        scope_location_name=inventory_ctx.selected_location_name if inventory_ctx else "Toàn hệ thống",
        available_locations=inventory_ctx.available_locations if inventory_ctx else [],
        current_daily_trend=current_trend,
        previous_daily_trend=previous_trend,
        expiry_context=expiry_ctx,
        profitability_context=profit_ctx,
        work_summary=work_summary,
        forecast_context=forecast_context,
        limitations=overview_limitations,
        disclaimer=DECISION_DISCLAIMER,
    )
