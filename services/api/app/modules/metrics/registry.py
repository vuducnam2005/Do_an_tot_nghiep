from __future__ import annotations

from datetime import date
from typing import Literal

from app.modules.metrics.schemas import (
    MetricDefinition,
    MetricId,
    MetricNullReason,
    MetricReference,
    PctChangeStatus,
)

METRIC_REGISTRY_VERSION = "1.0.0"

_STANDARD_GRAINS: list[Literal["day", "week", "month", "year"]] = [
    "day",
    "week",
    "month",
    "year",
]
_STANDARD_DIMENSIONS: list[str] = [
    "date_range",
    "category",
    "product_id",
    "channel",
]

METRIC_DEFINITIONS: dict[MetricId, MetricDefinition] = {
    "gross_revenue": MetricDefinition(
        metric_id="gross_revenue",
        version="1.0.0",
        display_name="Tổng doanh thu",
        description=(
            "Tổng giá trị bán hàng gộp theo các dòng giao dịch hợp lệ trong phạm vi đang lọc. "
            "Chưa khấu trừ hoàn trả hoặc giá vốn hàng bán."
        ),
        formula_summary="Tổng của (Số lượng × Đơn giá) làm tròn đồng VND theo từng dòng bán hàng hợp lệ",
        unit="VND",
        currency="VND",
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="ZERO_WHEN_EMPTY",
        missing_day_policy=(
            "Không nội suy doanh thu cho ngày không có giao dịch; điền 0 khi bật chế độ đủ lịch ngày."
        ),
        scope_note="Doanh thu gộp theo đơn bán hàng hợp lệ; chưa bao gồm giá vốn hoặc hoàn trả.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 11, 24),
        required_permission="analytics:view",
    ),
    "distinct_orders": MetricDefinition(
        metric_id="distinct_orders",
        version="1.0.0",
        display_name="Số đơn hàng",
        description=(
            "Số lượng đơn hàng duy nhất có phát sinh giao dịch trong phạm vi lọc. "
            "Một đơn có nhiều sản phẩm hoặc nhiều danh mục chỉ được tính 1 lần."
        ),
        formula_summary="Đếm duy nhất theo mã đơn hàng trên toàn bộ tập giao dịch thỏa bộ lọc",
        unit="đơn",
        currency=None,
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="ZERO_WHEN_EMPTY",
        missing_day_policy=(
            "Đếm riêng trong từng khoảng ngày/tuần/tháng/năm; tổng toàn kỳ đếm lại duy nhất, không cộng dồn nhóm chồng lấn."
        ),
        scope_note="Đơn hàng duy nhất ở mức tổng hợp; không cộng gộp số đơn giữa các nhóm hàng chồng lấn.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 11, 24),
        required_permission="analytics:view",
    ),
    "units_sold": MetricDefinition(
        metric_id="units_sold",
        version="1.0.0",
        display_name="Số lượng đã bán",
        description="Tổng số đơn vị sản phẩm đã bán ra trên các dòng giao dịch hợp lệ trong kỳ.",
        formula_summary="Tổng cột Số lượng bán trên toàn bộ dòng giao dịch hợp lệ thuộc phạm vi lọc",
        unit="sản phẩm",
        currency=None,
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="ZERO_WHEN_EMPTY",
        missing_day_policy="Ngày không phát sinh giao dịch được tính là 0 khi điền đủ lịch.",
        scope_note="Tổng số lượng bán ra theo dòng giao dịch; chưa phản ánh điều chỉnh kiểm kho.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 11, 24),
        required_permission="analytics:view",
    ),
    "average_order_value": MetricDefinition(
        metric_id="average_order_value",
        version="1.0.0",
        display_name="Giá trị đơn trung bình",
        description=(
            "Giá trị doanh thu bình quân trên mỗi đơn hàng duy nhất trong phạm vi đang xét. "
            "Khi số đơn hàng bằng 0, giá trị không xác định (không chia cho 0)."
        ),
        formula_summary="Tổng doanh thu chia cho Số đơn hàng duy nhất, làm tròn nguyên đồng VND",
        unit="VND",
        currency="VND",
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="NULL_WHEN_ZERO_DENOMINATOR",
        missing_day_policy=(
            "Ngày có 0 đơn hàng sẽ trả giá trị trống do mẫu số bằng 0, không hiển thị 0 giả."
        ),
        scope_note="Chỉ số tỷ lệ tính trên tổng kỳ hoặc từng bucket thời gian có ít nhất 1 đơn hàng.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 11, 24),
        required_permission="analytics:view",
    ),
}


def list_metric_definitions() -> list[MetricDefinition]:
    """Return ordered list of governed metric definitions."""
    return list(METRIC_DEFINITIONS.values())


def get_metric_definition(metric_id: MetricId) -> MetricDefinition:
    """Resolve one static metric definition by allowlisted ID."""
    return METRIC_DEFINITIONS[metric_id]


def compute_average_order_value_int(total_revenue: int, distinct_orders: int) -> int:
    """Canonical integer-rounded AOV returning 0 for legacy non-nullable schemas when orders == 0."""
    return round(total_revenue / distinct_orders) if distinct_orders > 0 else 0


def compute_average_order_value_nullable(
    total_revenue: int,
    distinct_orders: int,
) -> tuple[int | None, MetricNullReason | None]:
    """Canonical AOV returning (None, 'ZERO_DENOMINATOR') whenever distinct_orders <= 0."""
    if distinct_orders <= 0:
        return None, "ZERO_DENOMINATOR"
    return round(total_revenue / distinct_orders), None


def compute_pct_change(
    current_value: int | float | None,
    previous_value: int | float | None,
) -> tuple[float | None, PctChangeStatus]:
    """Safely compute percentage change without dividing by zero."""
    if current_value is None or previous_value is None:
        return None, "UNAVAILABLE"
    if previous_value == 0:
        return None, "ZERO_DENOMINATOR"
    return round((current_value - previous_value) * 100.0 / previous_value, 2), "COMPUTED"


def build_metric_references(
    *,
    total_revenue: int,
    total_orders: int,
    total_units_sold: int,
    average_order_value: int | None,
    currency: str | None,
    period_start: date | None,
    period_end: date | None,
    scope: str,
    metric_ids: tuple[MetricId, ...] = (
        "gross_revenue",
        "distinct_orders",
        "units_sold",
        "average_order_value",
    ),
) -> list[MetricReference]:
    """Build deterministic metric_references entries aligned with METRIC_REGISTRY_VERSION."""
    values_map: dict[MetricId, int | float | None] = {
        "gross_revenue": total_revenue,
        "distinct_orders": total_orders,
        "units_sold": total_units_sold,
        "average_order_value": average_order_value,
    }
    references: list[MetricReference] = []
    for idx, metric_id in enumerate(metric_ids, start=1):
        defn = METRIC_DEFINITIONS[metric_id]
        references.append(
            MetricReference(
                ref_id=f"mref_{idx}_{metric_id}",
                metric_id=metric_id,
                metric_version=defn.version,
                display_name=defn.display_name,
                value=values_map[metric_id],
                unit=defn.unit,
                currency=currency if defn.currency is not None else None,
                period_start=period_start,
                period_end=period_end,
                scope=scope,
            )
        )
    return references
