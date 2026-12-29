from __future__ import annotations

from dataclasses import asdict
from datetime import date
from typing import Literal

from app.modules.analytics.returns import AfterReturns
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
    "location_id",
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
    "total_cogs": MetricDefinition(
        metric_id="total_cogs",
        version="1.0.0",
        display_name="Tổng giá vốn hàng bán",
        description=(
            "Tổng giá vốn hàng bán theo các dòng giao dịch có dữ liệu giá vốn xác thực hoặc giá gốc tham chiếu danh mục. "
            "Các dòng thiếu giá vốn giữ nguyên trống, không tự gán bằng 0."
        ),
        formula_summary="Tổng (Số lượng × Giá vốn đơn vị) làm tròn đồng VND trên các dòng có giá gốc/giá vốn",
        unit="VND",
        currency="VND",
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="NULL_WHEN_COST_UNAVAILABLE",
        missing_day_policy="Ngày không có dòng nào có giá vốn trả trống thay vì 0 giả.",
        scope_note="Ghi rõ tỷ lệ độ phủ giá vốn; ưu tiên giá vốn bình quân thực tế (WAC), sau đó giá gốc danh mục.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 12, 13),
        required_permission="analytics:view",
    ),
    "gross_profit": MetricDefinition(
        metric_id="gross_profit",
        version="1.0.0",
        display_name="Lợi nhuận gộp",
        description=(
            "Chênh lệch giữa doanh thu các dòng có dữ liệu giá vốn và tổng giá vốn hàng bán trong phạm vi lọc. "
            "Đây là lợi nhuận gộp trước chi phí vận hành, không phải lợi nhuận ròng."
        ),
        formula_summary="Tổng (Doanh thu dòng có giá vốn − Giá vốn dòng) làm tròn đồng VND",
        unit="VND",
        currency="VND",
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="NULL_WHEN_COST_UNAVAILABLE",
        missing_day_policy="Ngày thiếu dữ liệu giá vốn trả trống, không suy diễn bằng 0.",
        scope_note="Lợi nhuận gộp vận hành trước chi phí quản lý, mặt bằng, nhân sự và thuế.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 12, 13),
        required_permission="analytics:view",
    ),
    "gross_margin_pct": MetricDefinition(
        metric_id="gross_margin_pct",
        version="1.0.0",
        display_name="Biên lợi nhuận gộp",
        description="Tỷ lệ phần trăm lợi nhuận gộp trên doanh thu có độ phủ giá vốn.",
        formula_summary="(Lợi nhuận gộp ÷ Doanh thu có giá vốn) × 100%, làm tròn 2 chữ số thập phân",
        unit="%",
        currency=None,
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="NULL_WHEN_ZERO_DENOMINATOR",
        missing_day_policy="Trả trống khi doanh thu có giá vốn bằng 0.",
        scope_note="Tính đúng trên phần doanh thu có dữ liệu giá vốn để không làm méo tỷ suất lợi nhuận.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 12, 13),
        required_permission="analytics:view",
    ),
    "cost_coverage_pct": MetricDefinition(
        metric_id="cost_coverage_pct",
        version="1.0.0",
        display_name="Độ phủ dữ liệu giá vốn",
        description="Tỷ trọng doanh thu đã có giá vốn thực tế hoặc giá gốc tham chiếu danh mục trên tổng doanh thu kỳ.",
        formula_summary="(Doanh thu có giá vốn ÷ Tổng doanh thu) × 100%",
        unit="%",
        currency=None,
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="ZERO_WHEN_EMPTY",
        missing_day_policy="Trả 0% khi không có dòng nào có dữ liệu giá vốn.",
        scope_note="Chỉ số minh bạch giúp đánh giá mức độ đầy đủ của dữ liệu lợi nhuận gộp.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 12, 13),
        required_permission="analytics:view",
    ),
    "returned_revenue": MetricDefinition(
        metric_id="returned_revenue",
        version="1.0.0",
        display_name="Giá trị hàng trả",
        description="Giá trị theo giá lúc bán của hàng khách đã trả và được cửa hàng chấp nhận, tính vào ngày nhận trả.",
        formula_summary="Tổng giá trị các dòng trả hàng có ngày trả trong phạm vi lọc",
        unit="VND",
        currency="VND",
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="NULL_WHEN_RETURNS_UNAVAILABLE",
        missing_day_policy="Ngày không có hàng trả là 0.",
        scope_note="Không gồm khoản hoàn tiền không kèm trả hàng.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 12, 22),
        required_permission="analytics:view",
    ),
    "net_revenue": MetricDefinition(
        metric_id="net_revenue",
        version="1.0.0",
        display_name="Doanh thu thuần",
        description="Doanh thu gộp trong kỳ trừ giá trị hàng trả trong kỳ. Đơn bán gốc vẫn giữ nguyên trong doanh thu gộp.",
        formula_summary="Tổng doanh thu − Giá trị hàng trả",
        unit="VND",
        currency="VND",
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="NULL_WHEN_RETURNS_UNAVAILABLE",
        missing_day_policy="Ngày không có giao dịch là 0; ngày chỉ có hàng trả có thể âm.",
        scope_note="Hàng trả tính vào ngày trả, không sửa lại ngày bán.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 12, 22),
        required_permission="analytics:view",
    ),
    "cogs_after_returns": MetricDefinition(
        metric_id="cogs_after_returns",
        version="1.0.0",
        display_name="Giá vốn sau trả hàng",
        description="Giá vốn hàng đã bán trừ giá vốn của hàng trả đã nhập lại kho. Hàng hỏng hoặc không thu hồi vẫn tính giá vốn.",
        formula_summary="Tổng giá vốn − Giá vốn hàng trả nhập lại kho",
        unit="VND",
        currency="VND",
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="NULL_WHEN_COST_UNAVAILABLE",
        missing_day_policy="Trống khi còn dòng thiếu giá vốn.",
        scope_note="Chỉ có giá trị khi mọi dòng bán và hàng nhập lại đều có giá vốn.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 12, 22),
        required_permission="analytics:view",
    ),
    "gross_profit_after_returns": MetricDefinition(
        metric_id="gross_profit_after_returns",
        version="1.0.0",
        display_name="Lợi nhuận gộp sau trả hàng",
        description="Doanh thu thuần trừ giá vốn sau trả hàng, trước chi phí vận hành.",
        formula_summary="Doanh thu thuần − Giá vốn sau trả hàng",
        unit="VND",
        currency="VND",
        supported_grains=list(_STANDARD_GRAINS),
        supported_dimensions=list(_STANDARD_DIMENSIONS),
        null_policy="NULL_WHEN_COST_UNAVAILABLE",
        missing_day_policy="Trống khi còn dòng thiếu giá vốn.",
        scope_note="Không phải lợi nhuận ròng.",
        owner="Tầng phân tích bán lẻ",
        effective_date=date(2026, 12, 22),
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
    total_cogs: int | None = None,
    gross_profit: int | None = None,
    gross_margin_pct: float | None = None,
    cost_coverage_pct: float | None = None,
    after_returns: AfterReturns = AfterReturns(),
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
        "total_cogs": total_cogs,
        "gross_profit": gross_profit,
        "gross_margin_pct": gross_margin_pct,
        "cost_coverage_pct": cost_coverage_pct,
        **asdict(after_returns),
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
