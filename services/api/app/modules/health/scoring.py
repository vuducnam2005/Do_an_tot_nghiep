"""Pure deterministic 6-pillar Business Health scoring engine (formula_version='health-v1.0').

Zero database, filesystem, or LLM side effects — 100% unit-testable and transparent.
When optional sub-metrics (such as business targets, returns, or branch closing records)
are missing, weights are transparently renormalized across available sub-metrics without
division-by-zero or unfair score penalties.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.modules.health.schemas import (
    HealthCostVisibility,
    HealthDataAvailability,
    HealthGrade,
    HealthPillarKey,
    HealthPillarScore,
    HealthRedFlagItem,
    HealthStrengthItem,
    HealthSubMetricItem,
)

FORMULA_VERSION = "health-v1.0"

PILLAR_WEIGHTS: dict[HealthPillarKey, float] = {
    "revenue_growth": 20.0,
    "profitability_margin": 25.0,
    "inventory_supply": 20.0,
    "portfolio_balance": 15.0,
    "operational_stability": 10.0,
    "data_and_forecast": 10.0,
}

PILLAR_LABELS_VI: dict[HealthPillarKey, str] = {
    "revenue_growth": "Doanh thu & Đà tăng trưởng",
    "profitability_margin": "Lợi nhuận & Biên lãi gộp",
    "inventory_supply": "Tồn kho & Cung ứng",
    "portfolio_balance": "Cân bằng Cơ cấu & Rủi ro Tập trung",
    "operational_stability": "Ổn định Vận hành & Trả hàng",
    "data_and_forecast": "Tin cậy Dữ liệu & Triển vọng Dự báo",
}

HEALTH_GRADE_LABELS_VI: dict[HealthGrade, str] = {
    "EXCELLENT": "Rất khỏe",
    "GOOD": "Ổn định",
    "WATCH": "Cần chú ý",
    "CRITICAL": "Cảnh báo rủi ro",
}


@dataclass(frozen=True)
class HealthScoringInputs:
    """Normalized quantitative metrics for one evaluation scope (chain or single branch)."""

    # Pillar 1 — Revenue & Growth (20%)
    current_revenue: int = 0
    previous_revenue: int | None = None
    revenue_growth_pct: float | None = None
    daily_cv: float | None = None
    target_progress_pct: float | None = None

    # Pillar 2 — Profitability & Gross Margin (25%)
    gross_margin_pct: float | None = None
    previous_gross_margin_pct: float | None = None
    margin_delta_pp: float | None = None
    loss_product_ratio_pct: float | None = None
    low_margin_product_ratio_pct: float | None = None
    loss_products_count: int = 0
    low_margin_products_count: int = 0
    cost_coverage_pct: float | None = None

    # Pillar 3 — Inventory & Supply (20%)
    total_tracked_stock_items: int = 0
    out_of_stock_count: int = 0
    low_stock_count: int = 0
    slow_moving_count: int = 0
    out_of_stock_ratio_pct: float | None = None
    low_stock_ratio_pct: float | None = None
    slow_moving_ratio_pct: float | None = None

    # Pillar 4 — Portfolio Balance & Concentration Risk (15%)
    top3_product_share_pct: float | None = None
    top1_category_share_pct: float | None = None
    top1_branch_share_pct: float | None = None
    branch_hhi: float | None = None
    active_branch_count: int = 1

    # Pillar 5 — Operational Stability & Returns (10%)
    open_high_alerts_count: int = 0
    recent_negative_anomalies_count: int = 0
    return_rate_pct: float | None = None
    closing_completion_rate_pct: float | None = None

    # Pillar 6 — Data Trust & Forecast Outlook (10%)
    data_quality_score_pct: float | None = None
    forecast_direction_pct: float | None = None
    forecast_error_pct: float | None = None


@dataclass(frozen=True)
class HealthScoringOutput:
    """Complete deterministic output for one evaluated scope."""

    overall_score: float
    health_grade: HealthGrade
    health_grade_label_vi: str
    summary_vi: str
    pillars: list[HealthPillarScore]
    pillar_scores: dict[HealthPillarKey, float]
    red_flags: list[HealthRedFlagItem]
    strengths: list[HealthStrengthItem]
    weakest_pillar_key: HealthPillarKey
    weakest_pillar_label_vi: str
    weakest_pillar_score: float


def grade_from_score(score: float) -> HealthGrade:
    if score >= 85.0:
        return "EXCELLENT"
    if score >= 70.0:
        return "GOOD"
    if score >= 50.0:
        return "WATCH"
    return "CRITICAL"


def grade_label_vi(grade: HealthGrade) -> str:
    return HEALTH_GRADE_LABELS_VI[grade]


def _clamp_score(value: float) -> float:
    return round(max(0.0, min(100.0, float(value))), 2)


def _piecewise_linear(value: float, points: tuple[tuple[float, float], ...]) -> float:
    """Evaluate a piecewise linear curve defined by monotonically increasing x-coordinates."""
    if not points:
        return 60.0
    if value <= points[0][0]:
        return _clamp_score(points[0][1])
    if value >= points[-1][0]:
        return _clamp_score(points[-1][1])
    for idx in range(len(points) - 1):
        x0, y0 = points[idx]
        x1, y1 = points[idx + 1]
        if x0 <= value <= x1:
            if x1 == x0:
                return _clamp_score(y1)
            ratio = (value - x0) / (x1 - x0)
            return _clamp_score(y0 + ratio * (y1 - y0))
    return _clamp_score(points[-1][1])


def _fmt_pct(value: float | None, *, signed: bool = False) -> str:
    if value is None:
        return "Chưa có dữ liệu"
    prefix = "+" if signed and value > 0 else ""
    return f"{prefix}{value:.2f}%"


def _fmt_pp(value: float | None) -> str:
    if value is None:
        return "Chưa có dữ liệu"
    prefix = "+" if value > 0 else ""
    return f"{prefix}{value:.2f} điểm %"


def _weighted_pillar_score(
    entries: list[tuple[float | None, float, bool]],
) -> tuple[float, HealthDataAvailability]:
    """Compute renormalized weighted score from (score, weight, is_optional) tuples.

    Never divides by zero and never penalizes unconfigured optional inputs.
    """
    available_weight = sum(w for s, w, _ in entries if s is not None and w > 0)
    if available_weight <= 0.0:
        return 60.0, "LIMITED"

    weighted_sum = sum(s * w for s, w, _ in entries if s is not None and w > 0)
    score = _clamp_score(weighted_sum / available_weight)

    required_entries = [e for e in entries if not e[2]]
    all_required_present = all(s is not None for s, _, _ in required_entries)
    missing_any = any(s is None for s, _, _ in entries)
    if all_required_present and not missing_any:
        return score, "FULL"
    if all_required_present:
        return score, "FULL"
    return score, "PARTIAL"


def _build_revenue_growth_pillar(
    inp: HealthScoringInputs,
    *,
    is_single_branch: bool,
) -> HealthPillarScore:
    growth_score = (
        _piecewise_linear(
            inp.revenue_growth_pct,
            (
                (-30.0, 5.0),
                (-20.0, 20.0),
                (-10.0, 42.0),
                (-3.0, 60.0),
                (0.0, 70.0),
                (5.0, 82.0),
                (12.0, 93.0),
                (20.0, 100.0),
            ),
        )
        if inp.revenue_growth_pct is not None
        else None
    )
    cv_score = (
        _piecewise_linear(
            inp.daily_cv,
            (
                (0.12, 98.0),
                (0.22, 88.0),
                (0.35, 74.0),
                (0.55, 52.0),
                (0.85, 25.0),
                (1.20, 10.0),
            ),
        )
        if inp.daily_cv is not None
        else None
    )
    target_score = (
        _piecewise_linear(
            inp.target_progress_pct,
            (
                (25.0, 15.0),
                (55.0, 45.0),
                (75.0, 68.0),
                (90.0, 84.0),
                (100.0, 95.0),
                (110.0, 100.0),
            ),
        )
        if inp.target_progress_pct is not None
        else None
    )

    score, availability = _weighted_pillar_score(
        [
            (growth_score, 50.0, False),
            (cv_score, 25.0, False),
            (target_score, 25.0, True),
        ]
    )
    if inp.current_revenue == 0 and growth_score is None and cv_score is None:
        score = 25.0
        availability = "LIMITED"

    grade = grade_from_score(score)
    scope_txt = "chi nhánh" if is_single_branch else "toàn chuỗi"
    if inp.revenue_growth_pct is not None:
        summary = (
            f"Doanh thu {scope_txt} biến động {_fmt_pct(inp.revenue_growth_pct, signed=True)} so với kỳ liền trước"
            + (
                f", hệ số dao động ngày đạt {inp.daily_cv:.2f}."
                if inp.daily_cv is not None
                else "."
            )
        )
    else:
        summary = f"Chưa đủ kỳ liền trước để so sánh tăng trưởng doanh thu của {scope_txt}; điểm được tính từ các chỉ số hiện có."

    metrics = [
        HealthSubMetricItem(
            key="revenue_growth_pct",
            label_vi="Tăng trưởng doanh thu so kỳ trước",
            formatted_value=_fmt_pct(inp.revenue_growth_pct, signed=True),
            raw_value=inp.revenue_growth_pct,
            unit="%",
            benchmark_vi="Mục tiêu lành mạnh >= +5%",
            score=growth_score,
            weight_pct=50.0,
            available=growth_score is not None,
        ),
        HealthSubMetricItem(
            key="daily_cv",
            label_vi="Độ ổn định doanh thu theo ngày (hệ số biến thiên)",
            formatted_value=f"{inp.daily_cv:.2f}" if inp.daily_cv is not None else "Chưa có dữ liệu",
            raw_value=inp.daily_cv,
            unit="hệ số",
            benchmark_vi="Ổn định tốt <= 0.25",
            score=cv_score,
            weight_pct=25.0,
            available=cv_score is not None,
        ),
        HealthSubMetricItem(
            key="target_progress_pct",
            label_vi="Tiến độ hoàn thành mục tiêu kinh doanh",
            formatted_value=_fmt_pct(inp.target_progress_pct)
            if inp.target_progress_pct is not None
            else "Chưa thiết lập mục tiêu (tái chuẩn hóa)",
            raw_value=inp.target_progress_pct,
            unit="%",
            benchmark_vi="Đạt tiến độ >= 95%",
            score=target_score,
            weight_pct=25.0,
            available=target_score is not None,
        ),
    ]
    return HealthPillarScore(
        pillar_key="revenue_growth",
        label_vi=PILLAR_LABELS_VI["revenue_growth"],
        weight_pct=PILLAR_WEIGHTS["revenue_growth"],
        score=score,
        status=grade,
        status_label_vi=grade_label_vi(grade),
        summary_vi=summary,
        metrics=metrics,
        formula_note_vi=(
            "Trọng số gốc: Tăng trưởng kỳ (50%), Ổn định doanh thu ngày (25%), Tiến độ mục tiêu (25%). "
            "Nếu chưa đặt mục tiêu doanh thu trong kỳ, trọng số tự động tái chuẩn hóa trên các chỉ số có dữ liệu."
        ),
        data_availability=availability,
    )


def _build_profitability_pillar(
    inp: HealthScoringInputs,
    *,
    cost_visibility: HealthCostVisibility,
) -> HealthPillarScore:
    margin_score = (
        _piecewise_linear(
            inp.gross_margin_pct,
            (
                (-5.0, 0.0),
                (0.0, 10.0),
                (6.0, 32.0),
                (12.0, 54.0),
                (18.0, 74.0),
                (24.0, 88.0),
                (32.0, 100.0),
            ),
        )
        if inp.gross_margin_pct is not None
        else None
    )
    margin_delta_score = (
        _piecewise_linear(
            inp.margin_delta_pp,
            (
                (-8.0, 15.0),
                (-4.0, 40.0),
                (-1.0, 64.0),
                (0.0, 76.0),
                (2.0, 90.0),
                (5.0, 100.0),
            ),
        )
        if inp.margin_delta_pp is not None
        else None
    )

    unhealthy_ratio: float | None = None
    if inp.loss_product_ratio_pct is not None or inp.low_margin_product_ratio_pct is not None:
        loss_r = inp.loss_product_ratio_pct or 0.0
        low_r = inp.low_margin_product_ratio_pct or 0.0
        unhealthy_ratio = round(min(100.0, loss_r * 2.0 + low_r), 2)
    unhealthy_score = (
        _piecewise_linear(
            unhealthy_ratio,
            (
                (0.0, 98.0),
                (5.0, 86.0),
                (12.0, 70.0),
                (25.0, 45.0),
                (45.0, 18.0),
                (70.0, 5.0),
            ),
        )
        if unhealthy_ratio is not None
        else None
    )

    coverage_score = (
        _piecewise_linear(
            inp.cost_coverage_pct,
            (
                (0.0, 10.0),
                (40.0, 38.0),
                (70.0, 66.0),
                (90.0, 88.0),
                (98.0, 100.0),
            ),
        )
        if inp.cost_coverage_pct is not None
        else None
    )

    score, availability = _weighted_pillar_score(
        [
            (margin_score, 45.0, False),
            (margin_delta_score, 20.0, True),
            (unhealthy_score, 20.0, True),
            (coverage_score, 15.0, False),
        ]
    )
    grade = grade_from_score(score)

    if cost_visibility == "RESTRICTED":
        summary = (
            "Điểm trụ cột lợi nhuận được tổng hợp an toàn ở mức chỉ số sức khỏe; "
            "chi tiết giá vốn và biên lãi bị ẩn theo quyền tài khoản hiện tại."
        )
        metrics = [
            HealthSubMetricItem(
                key="gross_margin_pct",
                label_vi="Biên lợi nhuận gộp",
                formatted_value="Ẩn theo quyền xem giá vốn",
                raw_value=None,
                unit="%",
                benchmark_vi="Mục tiêu lành mạnh >= 20%",
                score=margin_score,
                weight_pct=45.0,
                available=margin_score is not None,
            ),
            HealthSubMetricItem(
                key="cost_coverage_pct",
                label_vi="Độ phủ dữ liệu giá vốn",
                formatted_value=_fmt_pct(inp.cost_coverage_pct),
                raw_value=inp.cost_coverage_pct,
                unit="%",
                benchmark_vi="Đầy đủ >= 95%",
                score=coverage_score,
                weight_pct=15.0,
                available=coverage_score is not None,
            ),
        ]
    else:
        if inp.gross_margin_pct is not None:
            summary = (
                f"Biên lợi nhuận gộp đạt {_fmt_pct(inp.gross_margin_pct)}"
                + (
                    f" ({_fmt_pp(inp.margin_delta_pp)} so kỳ trước)"
                    if inp.margin_delta_pp is not None
                    else ""
                )
                + (
                    f", độ phủ giá vốn {_fmt_pct(inp.cost_coverage_pct)}."
                    if inp.cost_coverage_pct is not None
                    else "."
                )
            )
        else:
            summary = "Chưa có đủ dữ liệu giá vốn trong kỳ để tính biên lợi nhuận gộp; cần bổ sung giá gốc sản phẩm."

        metrics = [
            HealthSubMetricItem(
                key="gross_margin_pct",
                label_vi="Biên lợi nhuận gộp thực tế",
                formatted_value=_fmt_pct(inp.gross_margin_pct),
                raw_value=inp.gross_margin_pct,
                unit="%",
                benchmark_vi="Mục tiêu lành mạnh >= 20%",
                score=margin_score,
                weight_pct=45.0,
                available=margin_score is not None,
            ),
            HealthSubMetricItem(
                key="margin_delta_pp",
                label_vi="Biến động biên lợi nhuận so kỳ trước",
                formatted_value=_fmt_pp(inp.margin_delta_pp),
                raw_value=inp.margin_delta_pp,
                unit="điểm %",
                benchmark_vi="Ổn định hoặc tăng >= 0 điểm %",
                score=margin_delta_score,
                weight_pct=20.0,
                available=margin_delta_score is not None,
            ),
            HealthSubMetricItem(
                key="unhealthy_margin_product_ratio_pct",
                label_vi="Tỷ lệ mặt hàng bán lỗ hoặc biên mỏng",
                formatted_value=(
                    f"Lỗ {_fmt_pct(inp.loss_product_ratio_pct)} · Biên mỏng {_fmt_pct(inp.low_margin_product_ratio_pct)}"
                    if unhealthy_ratio is not None
                    else "Chưa có dữ liệu"
                ),
                raw_value=unhealthy_ratio,
                unit="%",
                benchmark_vi="Lý tưởng: 0% bán lỗ, <= 5% biên mỏng",
                score=unhealthy_score,
                weight_pct=20.0,
                available=unhealthy_score is not None,
            ),
            HealthSubMetricItem(
                key="cost_coverage_pct",
                label_vi="Độ phủ dữ liệu giá vốn trên doanh thu",
                formatted_value=_fmt_pct(inp.cost_coverage_pct),
                raw_value=inp.cost_coverage_pct,
                unit="%",
                benchmark_vi="Chuẩn đối soát >= 95%",
                score=coverage_score,
                weight_pct=15.0,
                available=coverage_score is not None,
            ),
        ]

    return HealthPillarScore(
        pillar_key="profitability_margin",
        label_vi=PILLAR_LABELS_VI["profitability_margin"],
        weight_pct=PILLAR_WEIGHTS["profitability_margin"],
        score=score,
        status=grade,
        status_label_vi=grade_label_vi(grade),
        summary_vi=summary,
        metrics=metrics,
        formula_note_vi=(
            "Trọng số gốc: Biên lợi nhuận gộp (45%), Biến động biên lãi (20%), Tỷ lệ mặt hàng bán lỗ/biên mỏng (20%), Độ phủ giá vốn (15%). "
            "Thiếu dữ liệu kỳ trước hoặc thiếu danh mục giá gốc sẽ tự động tái chuẩn hóa trọng số."
        ),
        data_availability=availability,
    )


def _build_inventory_supply_pillar(inp: HealthScoringInputs) -> HealthPillarScore:
    oos_score = (
        _piecewise_linear(
            inp.out_of_stock_ratio_pct,
            (
                (0.0, 100.0),
                (3.0, 86.0),
                (8.0, 66.0),
                (15.0, 42.0),
                (30.0, 14.0),
                (50.0, 5.0),
            ),
        )
        if inp.out_of_stock_ratio_pct is not None
        else None
    )
    low_score = (
        _piecewise_linear(
            inp.low_stock_ratio_pct,
            (
                (0.0, 98.0),
                (8.0, 84.0),
                (18.0, 65.0),
                (30.0, 44.0),
                (50.0, 18.0),
                (75.0, 5.0),
            ),
        )
        if inp.low_stock_ratio_pct is not None
        else None
    )
    slow_score = (
        _piecewise_linear(
            inp.slow_moving_ratio_pct,
            (
                (0.0, 98.0),
                (10.0, 86.0),
                (22.0, 68.0),
                (40.0, 46.0),
                (65.0, 22.0),
                (85.0, 10.0),
            ),
        )
        if inp.slow_moving_ratio_pct is not None
        else None
    )

    score, availability = _weighted_pillar_score(
        [
            (oos_score, 45.0, False),
            (low_score, 35.0, False),
            (slow_score, 20.0, True),
        ]
    )
    grade = grade_from_score(score)
    if inp.total_tracked_stock_items > 0:
        summary = (
            f"Theo dõi {inp.total_tracked_stock_items} mặt hàng tồn kho: "
            f"{inp.out_of_stock_count} hết hàng ({_fmt_pct(inp.out_of_stock_ratio_pct)}), "
            f"{inp.low_stock_count} dưới ngưỡng tối thiểu ({_fmt_pct(inp.low_stock_ratio_pct)})."
        )
    else:
        summary = "Chưa có dữ liệu tồn kho theo phạm vi chọn; trụ cột tạm chấm mức trung tính chờ cập nhật kiểm kê."

    metrics = [
        HealthSubMetricItem(
            key="out_of_stock_ratio_pct",
            label_vi="Tỷ lệ mặt hàng hết hàng",
            formatted_value=_fmt_pct(inp.out_of_stock_ratio_pct),
            raw_value=inp.out_of_stock_ratio_pct,
            unit="%",
            benchmark_vi="Mục tiêu <= 3%",
            score=oos_score,
            weight_pct=45.0,
            available=oos_score is not None,
        ),
        HealthSubMetricItem(
            key="low_stock_ratio_pct",
            label_vi="Tỷ lệ mặt hàng dưới ngưỡng đặt lại",
            formatted_value=_fmt_pct(inp.low_stock_ratio_pct),
            raw_value=inp.low_stock_ratio_pct,
            unit="%",
            benchmark_vi="Mục tiêu <= 10%",
            score=low_score,
            weight_pct=35.0,
            available=low_score is not None,
        ),
        HealthSubMetricItem(
            key="slow_moving_ratio_pct",
            label_vi="Tỷ lệ hàng tồn chưa phát sinh bán trong kỳ",
            formatted_value=_fmt_pct(inp.slow_moving_ratio_pct),
            raw_value=inp.slow_moving_ratio_pct,
            unit="%",
            benchmark_vi="Kiểm soát tốt <= 15%",
            score=slow_score,
            weight_pct=20.0,
            available=slow_score is not None,
        ),
    ]
    return HealthPillarScore(
        pillar_key="inventory_supply",
        label_vi=PILLAR_LABELS_VI["inventory_supply"],
        weight_pct=PILLAR_WEIGHTS["inventory_supply"],
        score=score,
        status=grade,
        status_label_vi=grade_label_vi(grade),
        summary_vi=summary,
        metrics=metrics,
        formula_note_vi=(
            "Trọng số gốc: Tỷ lệ hết hàng (45%), Tỷ lệ dưới ngưỡng đặt lại (35%), Tỷ lệ hàng bán chậm tồn cao (20%)."
        ),
        data_availability=availability,
    )


def _build_portfolio_balance_pillar(
    inp: HealthScoringInputs,
    *,
    is_single_branch: bool,
) -> HealthPillarScore:
    top3_score = (
        _piecewise_linear(
            inp.top3_product_share_pct,
            (
                (12.0, 98.0),
                (22.0, 88.0),
                (35.0, 72.0),
                (50.0, 52.0),
                (70.0, 26.0),
                (90.0, 10.0),
            ),
        )
        if inp.top3_product_share_pct is not None
        else None
    )
    top1_cat_score = (
        _piecewise_linear(
            inp.top1_category_share_pct,
            (
                (22.0, 98.0),
                (35.0, 86.0),
                (48.0, 70.0),
                (62.0, 48.0),
                (80.0, 24.0),
                (95.0, 10.0),
            ),
        )
        if inp.top1_category_share_pct is not None
        else None
    )

    branch_conc_score: float | None = None
    branch_conc_available = False
    if not is_single_branch and inp.active_branch_count >= 2 and inp.top1_branch_share_pct is not None:
        branch_conc_available = True
        branch_conc_score = _piecewise_linear(
            inp.top1_branch_share_pct,
            (
                (38.0, 96.0),
                (48.0, 85.0),
                (60.0, 68.0),
                (75.0, 44.0),
                (90.0, 20.0),
            ),
        )

    score, availability = _weighted_pillar_score(
        [
            (top3_score, 40.0, False),
            (top1_cat_score, 35.0, False),
            (branch_conc_score, 25.0, True),
        ]
    )
    grade = grade_from_score(score)
    if inp.top3_product_share_pct is not None and inp.top1_category_share_pct is not None:
        summary = (
            f"3 mặt hàng dẫn đầu chiếm {_fmt_pct(inp.top3_product_share_pct)} doanh thu, "
            f"ngành hàng lớn nhất chiếm {_fmt_pct(inp.top1_category_share_pct)}"
            + (
                f", chi nhánh dẫn đầu chiếm {_fmt_pct(inp.top1_branch_share_pct)}."
                if branch_conc_available
                else "."
            )
        )
    else:
        summary = "Chưa đủ giao dịch bán hàng trong kỳ để đánh giá độ tập trung cơ cấu sản phẩm và danh mục."

    metrics = [
        HealthSubMetricItem(
            key="top3_product_share_pct",
            label_vi="Tỷ trọng 3 mặt hàng dẫn đầu",
            formatted_value=_fmt_pct(inp.top3_product_share_pct),
            raw_value=inp.top3_product_share_pct,
            unit="%",
            benchmark_vi="Cân bằng tốt <= 25%",
            score=top3_score,
            weight_pct=40.0,
            available=top3_score is not None,
        ),
        HealthSubMetricItem(
            key="top1_category_share_pct",
            label_vi="Tỷ trọng ngành hàng lớn nhất",
            formatted_value=_fmt_pct(inp.top1_category_share_pct),
            raw_value=inp.top1_category_share_pct,
            unit="%",
            benchmark_vi="Đa dạng tốt <= 38%",
            score=top1_cat_score,
            weight_pct=35.0,
            available=top1_cat_score is not None,
        ),
        HealthSubMetricItem(
            key="top1_branch_share_pct",
            label_vi="Tỷ trọng chi nhánh lớn nhất toàn chuỗi",
            formatted_value=(
                _fmt_pct(inp.top1_branch_share_pct)
                if branch_conc_available
                else "Không áp dụng cho phạm vi đơn chi nhánh (tái chuẩn hóa)"
            ),
            raw_value=inp.top1_branch_share_pct if branch_conc_available else None,
            unit="%",
            benchmark_vi="Phân bổ đều <= 50%",
            score=branch_conc_score,
            weight_pct=25.0,
            available=branch_conc_available,
        ),
    ]
    return HealthPillarScore(
        pillar_key="portfolio_balance",
        label_vi=PILLAR_LABELS_VI["portfolio_balance"],
        weight_pct=PILLAR_WEIGHTS["portfolio_balance"],
        score=score,
        status=grade,
        status_label_vi=grade_label_vi(grade),
        summary_vi=summary,
        metrics=metrics,
        formula_note_vi=(
            "Trọng số gốc: Tỷ trọng 3 mặt hàng dẫn đầu (40%), Ngành hàng lớn nhất (35%), Chi nhánh lớn nhất (25% — chỉ tính ở chế độ Toàn chuỗi >= 2 chi nhánh)."
        ),
        data_availability=availability,
    )


def _build_operational_stability_pillar(inp: HealthScoringInputs) -> HealthPillarScore:
    alerts_score = _piecewise_linear(
        float(inp.open_high_alerts_count),
        (
            (0.0, 100.0),
            (1.0, 84.0),
            (3.0, 65.0),
            (6.0, 42.0),
            (10.0, 18.0),
            (15.0, 8.0),
        ),
    )
    anomalies_score = _piecewise_linear(
        float(inp.recent_negative_anomalies_count),
        (
            (0.0, 98.0),
            (1.0, 80.0),
            (2.0, 64.0),
            (4.0, 40.0),
            (7.0, 16.0),
        ),
    )
    returns_score = (
        _piecewise_linear(
            inp.return_rate_pct,
            (
                (0.0, 98.0),
                (2.0, 86.0),
                (5.0, 66.0),
                (10.0, 40.0),
                (20.0, 15.0),
            ),
        )
        if inp.return_rate_pct is not None
        else None
    )
    closing_score = (
        _piecewise_linear(
            inp.closing_completion_rate_pct,
            (
                (0.0, 25.0),
                (40.0, 52.0),
                (70.0, 76.0),
                (90.0, 92.0),
                (100.0, 100.0),
            ),
        )
        if inp.closing_completion_rate_pct is not None
        else None
    )

    score, availability = _weighted_pillar_score(
        [
            (alerts_score, 35.0, False),
            (anomalies_score, 30.0, False),
            (returns_score, 20.0, True),
            (closing_score, 15.0, True),
        ]
    )
    grade = grade_from_score(score)
    summary = (
        f"Hiện có {inp.open_high_alerts_count} cảnh báo mức cao đang mở và "
        f"{inp.recent_negative_anomalies_count} bất thường suy giảm mạnh trong 14 ngày gần nhất."
    )

    metrics = [
        HealthSubMetricItem(
            key="open_high_alerts_count",
            label_vi="Cảnh báo vận hành mức cao/khẩn cấp đang mở",
            formatted_value=f"{inp.open_high_alerts_count} cảnh báo",
            raw_value=float(inp.open_high_alerts_count),
            unit="cảnh báo",
            benchmark_vi="Lý tưởng: 0 cảnh báo mở",
            score=alerts_score,
            weight_pct=35.0,
            available=True,
        ),
        HealthSubMetricItem(
            key="recent_negative_anomalies_count",
            label_vi="Bất thường sụt giảm mạnh (14 ngày gần nhất)",
            formatted_value=f"{inp.recent_negative_anomalies_count} sự kiện",
            raw_value=float(inp.recent_negative_anomalies_count),
            unit="sự kiện",
            benchmark_vi="Ổn định: 0 sự kiện giảm bất thường",
            score=anomalies_score,
            weight_pct=30.0,
            available=True,
        ),
        HealthSubMetricItem(
            key="return_rate_pct",
            label_vi="Tỷ lệ giá trị trả hàng trên doanh thu",
            formatted_value=(
                _fmt_pct(inp.return_rate_pct)
                if inp.return_rate_pct is not None
                else "Chưa phát sinh phiếu trả hàng (tái chuẩn hóa)"
            ),
            raw_value=inp.return_rate_pct,
            unit="%",
            benchmark_vi="Kiểm soát tốt <= 2%",
            score=returns_score,
            weight_pct=20.0,
            available=returns_score is not None,
        ),
        HealthSubMetricItem(
            key="closing_completion_rate_pct",
            label_vi="Tỷ lệ chốt sổ chi nhánh đạt xác nhận",
            formatted_value=(
                _fmt_pct(inp.closing_completion_rate_pct)
                if inp.closing_completion_rate_pct is not None
                else "Chưa có phiếu chốt sổ trong kỳ (tái chuẩn hóa)"
            ),
            raw_value=inp.closing_completion_rate_pct,
            unit="%",
            benchmark_vi="Kỷ luật tốt >= 90%",
            score=closing_score,
            weight_pct=15.0,
            available=closing_score is not None,
        ),
    ]
    return HealthPillarScore(
        pillar_key="operational_stability",
        label_vi=PILLAR_LABELS_VI["operational_stability"],
        weight_pct=PILLAR_WEIGHTS["operational_stability"],
        score=score,
        status=grade,
        status_label_vi=grade_label_vi(grade),
        summary_vi=summary,
        metrics=metrics,
        formula_note_vi=(
            "Trọng số gốc: Cảnh báo mở mức cao (35%), Bất thường giảm mạnh 14 ngày (30%), Tỷ lệ trả hàng (20%), Tỷ lệ chốt sổ đúng hạn (15%)."
        ),
        data_availability=availability,
    )


def _build_data_and_forecast_pillar(inp: HealthScoringInputs) -> HealthPillarScore:
    dq_score = (
        _piecewise_linear(
            inp.data_quality_score_pct,
            (
                (50.0, 20.0),
                (70.0, 50.0),
                (85.0, 74.0),
                (92.0, 88.0),
                (98.0, 100.0),
            ),
        )
        if inp.data_quality_score_pct is not None
        else None
    )
    fc_dir_score = (
        _piecewise_linear(
            inp.forecast_direction_pct,
            (
                (-22.0, 16.0),
                (-12.0, 40.0),
                (-5.0, 62.0),
                (0.0, 76.0),
                (4.0, 88.0),
                (12.0, 98.0),
            ),
        )
        if inp.forecast_direction_pct is not None
        else None
    )
    fc_err_score = (
        _piecewise_linear(
            inp.forecast_error_pct,
            (
                (6.0, 98.0),
                (12.0, 88.0),
                (20.0, 72.0),
                (30.0, 50.0),
                (45.0, 20.0),
                (60.0, 10.0),
            ),
        )
        if inp.forecast_error_pct is not None
        else None
    )

    score, availability = _weighted_pillar_score(
        [
            (dq_score, 45.0, False),
            (fc_dir_score, 30.0, True),
            (fc_err_score, 25.0, True),
        ]
    )
    grade = grade_from_score(score)
    parts: list[str] = []
    if inp.data_quality_score_pct is not None:
        parts.append(f"Chất lượng dữ liệu đạt {_fmt_pct(inp.data_quality_score_pct)}")
    if inp.forecast_direction_pct is not None:
        parts.append(
            f"dự báo 7 ngày tới dự kiến {_fmt_pct(inp.forecast_direction_pct, signed=True)} so trung bình 7 ngày gần nhất"
        )
    if inp.forecast_error_pct is not None:
        parts.append(f"tỷ lệ sai số dự báo {_fmt_pct(inp.forecast_error_pct)}")
    summary = (
        (", ".join(parts) + ".")
        if parts
        else "Chưa có dữ liệu chất lượng hoặc mô hình dự báo khả dụng cho phạm vi này."
    )

    metrics = [
        HealthSubMetricItem(
            key="data_quality_score_pct",
            label_vi="Điểm chất lượng dữ liệu 4 tiêu chí",
            formatted_value=_fmt_pct(inp.data_quality_score_pct),
            raw_value=inp.data_quality_score_pct,
            unit="%",
            benchmark_vi="Tin cậy cao >= 95%",
            score=dq_score,
            weight_pct=45.0,
            available=dq_score is not None,
        ),
        HealthSubMetricItem(
            key="forecast_direction_pct",
            label_vi="Chiều hướng dự báo 7 ngày tới so 7 ngày gần nhất",
            formatted_value=(
                _fmt_pct(inp.forecast_direction_pct, signed=True)
                if inp.forecast_direction_pct is not None
                else "Chưa có dự báo khớp nguồn (tái chuẩn hóa)"
            ),
            raw_value=inp.forecast_direction_pct,
            unit="%",
            benchmark_vi="Tích cực >= 0%",
            score=fc_dir_score,
            weight_pct=30.0,
            available=fc_dir_score is not None,
        ),
        HealthSubMetricItem(
            key="forecast_error_pct",
            label_vi="Tỷ lệ sai số dự báo trên tập kiểm chứng",
            formatted_value=(
                _fmt_pct(inp.forecast_error_pct)
                if inp.forecast_error_pct is not None
                else "Chưa có chỉ số sai số (tái chuẩn hóa)"
            ),
            raw_value=inp.forecast_error_pct,
            unit="%",
            benchmark_vi="Độ chính xác tốt <= 15%",
            score=fc_err_score,
            weight_pct=25.0,
            available=fc_err_score is not None,
        ),
    ]
    return HealthPillarScore(
        pillar_key="data_and_forecast",
        label_vi=PILLAR_LABELS_VI["data_and_forecast"],
        weight_pct=PILLAR_WEIGHTS["data_and_forecast"],
        score=score,
        status=grade,
        status_label_vi=grade_label_vi(grade),
        summary_vi=summary,
        metrics=metrics,
        formula_note_vi=(
            "Trọng số gốc: Chất lượng dữ liệu 4 tiêu chí (45%), Chiều hướng dự báo 7 ngày (30%), Tỷ lệ sai số dự báo (25%)."
        ),
        data_availability=availability,
    )


def _derive_flags_and_strengths(
    inp: HealthScoringInputs,
    pillars: list[HealthPillarScore],
    *,
    cost_visibility: HealthCostVisibility,
    is_single_branch: bool,
) -> tuple[list[HealthRedFlagItem], list[HealthStrengthItem]]:
    red_flags: list[HealthRedFlagItem] = []
    strengths: list[HealthStrengthItem] = []

    # --- Red Flags ---
    if inp.revenue_growth_pct is not None and inp.revenue_growth_pct <= -10.0:
        red_flags.append(
            HealthRedFlagItem(
                flag_id="rev_drop_sharp",
                severity="HIGH" if inp.revenue_growth_pct <= -15.0 else "MEDIUM",
                pillar_key="revenue_growth",
                title_vi="Doanh thu sụt giảm đáng kể so với kỳ liền trước",
                evidence_vi=f"Tăng trưởng doanh thu trong kỳ chỉ đạt {_fmt_pct(inp.revenue_growth_pct, signed=True)}.",
                action_label_vi="Phân tích biến động doanh thu",
                action_href="/analytics?tab=decomposition",
            )
        )

    if cost_visibility == "VISIBLE":
        if inp.loss_products_count > 0:
            red_flags.append(
                HealthRedFlagItem(
                    flag_id="loss_products_detected",
                    severity="HIGH",
                    pillar_key="profitability_margin",
                    title_vi="Phát hiện mặt hàng đang bán dưới giá gốc (bán lỗ)",
                    evidence_vi=(
                        f"Có {inp.loss_products_count} mặt hàng bán lỗ "
                        f"({_fmt_pct(inp.loss_product_ratio_pct)} danh mục có giá gốc)."
                    ),
                    action_label_vi="Rà soát mặt hàng bán lỗ",
                    action_href="/products?margin_band=LOSS",
                )
            )
        if inp.gross_margin_pct is not None and inp.gross_margin_pct < 15.0:
            red_flags.append(
                HealthRedFlagItem(
                    flag_id="low_gross_margin",
                    severity="HIGH" if inp.gross_margin_pct < 10.0 else "MEDIUM",
                    pillar_key="profitability_margin",
                    title_vi="Biên lợi nhuận gộp đang thấp hơn ngưỡng an toàn",
                    evidence_vi=f"Biên lợi nhuận gộp đạt {_fmt_pct(inp.gross_margin_pct)} (khuyến nghị tối thiểu 18%–20%).",
                    action_label_vi="Mở báo cáo lợi nhuận",
                    action_href="/reports?report_type=branch_profitability",
                )
            )
        elif inp.low_margin_product_ratio_pct is not None and inp.low_margin_product_ratio_pct >= 15.0:
            red_flags.append(
                HealthRedFlagItem(
                    flag_id="many_low_margin_products",
                    severity="MEDIUM",
                    pillar_key="profitability_margin",
                    title_vi="Tỷ trọng mặt hàng biên lợi nhuận mỏng ở mức cao",
                    evidence_vi=(
                        f"Có {inp.low_margin_products_count} mặt hàng biên mỏng "
                        f"({_fmt_pct(inp.low_margin_product_ratio_pct)} danh mục có giá gốc)."
                    ),
                    action_label_vi="Kiểm tra nhóm biên mỏng",
                    action_href="/products?margin_band=LOW_MARGIN",
                )
            )
    if inp.cost_coverage_pct is not None and inp.cost_coverage_pct < 80.0:
        red_flags.append(
            HealthRedFlagItem(
                flag_id="low_cost_coverage",
                severity="MEDIUM",
                pillar_key="profitability_margin",
                title_vi="Độ phủ dữ liệu giá vốn chưa đầy đủ",
                evidence_vi=f"Mới đối soát được giá vốn trên {_fmt_pct(inp.cost_coverage_pct)} doanh thu.",
                action_label_vi="Bổ sung giá gốc sản phẩm",
                action_href="/products",
            )
        )

    if inp.out_of_stock_ratio_pct is not None and inp.out_of_stock_ratio_pct >= 8.0:
        red_flags.append(
            HealthRedFlagItem(
                flag_id="high_out_of_stock",
                severity="HIGH" if inp.out_of_stock_ratio_pct >= 15.0 else "MEDIUM",
                pillar_key="inventory_supply",
                title_vi="Tỷ lệ mặt hàng hết tồn kho ở mức rủi ro mất doanh thu",
                evidence_vi=f"{inp.out_of_stock_count} mặt hàng hết hàng ({_fmt_pct(inp.out_of_stock_ratio_pct)} tổng danh mục tồn).",
                action_label_vi="Xử lý nhập bổ sung tồn kho",
                action_href="/inventory",
            )
        )
    elif inp.low_stock_ratio_pct is not None and inp.low_stock_ratio_pct >= 20.0:
        red_flags.append(
            HealthRedFlagItem(
                flag_id="high_low_stock",
                severity="MEDIUM",
                pillar_key="inventory_supply",
                title_vi="Nhiều mặt hàng chạm dưới ngưỡng đặt lại",
                evidence_vi=f"{inp.low_stock_count} mặt hàng dưới ngưỡng an toàn ({_fmt_pct(inp.low_stock_ratio_pct)}).",
                action_label_vi="Xem kế hoạch nhập hàng",
                action_href="/inventory",
            )
        )

    if inp.top3_product_share_pct is not None and inp.top3_product_share_pct >= 45.0:
        red_flags.append(
            HealthRedFlagItem(
                flag_id="high_product_concentration",
                severity="MEDIUM",
                pillar_key="portfolio_balance",
                title_vi="Doanh thu phụ thuộc cao vào 3 mặt hàng dẫn đầu",
                evidence_vi=f"3 mặt hàng dẫn đầu chiếm tới {_fmt_pct(inp.top3_product_share_pct)} tổng doanh thu.",
                action_label_vi="Xem phân tích cơ cấu hàng hóa",
                action_href="/analytics?tab=abc_xyz",
            )
        )
    if (
        not is_single_branch
        and inp.active_branch_count >= 2
        and inp.top1_branch_share_pct is not None
        and inp.top1_branch_share_pct >= 65.0
    ):
        red_flags.append(
            HealthRedFlagItem(
                flag_id="high_branch_concentration",
                severity="MEDIUM",
                pillar_key="portfolio_balance",
                title_vi="Mức độ tập trung doanh thu vào một chi nhánh quá cao",
                evidence_vi=f"Chi nhánh dẫn đầu đang chiếm {_fmt_pct(inp.top1_branch_share_pct)} doanh thu toàn chuỗi.",
                action_label_vi="So sánh hiệu suất chi nhánh",
                action_href="/reports?report_type=multi_branch_consolidated",
            )
        )

    if inp.open_high_alerts_count >= 3:
        red_flags.append(
            HealthRedFlagItem(
                flag_id="open_high_alerts",
                severity="HIGH" if inp.open_high_alerts_count >= 5 else "MEDIUM",
                pillar_key="operational_stability",
                title_vi="Tồn đọng cảnh báo vận hành mức cao chưa xử lý",
                evidence_vi=f"Có {inp.open_high_alerts_count} cảnh báo mức cao/khẩn cấp đang mở.",
                action_label_vi="Mở hộp cảnh báo vận hành",
                action_href="/decisions",
            )
        )
    if inp.recent_negative_anomalies_count >= 2:
        red_flags.append(
            HealthRedFlagItem(
                flag_id="negative_anomalies",
                severity="MEDIUM",
                pillar_key="operational_stability",
                title_vi="Xuất hiện chuỗi bất thường suy giảm trong 14 ngày gần nhất",
                evidence_vi=f"Phát hiện {inp.recent_negative_anomalies_count} đợt sụt giảm bất thường cần kiểm tra nguyên nhân.",
                action_label_vi="Kiểm tra bất thường",
                action_href="/decisions",
            )
        )
    if inp.data_quality_score_pct is not None and inp.data_quality_score_pct < 85.0:
        red_flags.append(
            HealthRedFlagItem(
                flag_id="low_data_quality",
                severity="HIGH" if inp.data_quality_score_pct < 70.0 else "MEDIUM",
                pillar_key="data_and_forecast",
                title_vi="Chất lượng dữ liệu chưa đạt chuẩn tin cậy cao",
                evidence_vi=f"Điểm chất lượng dữ liệu hiện ở mức {_fmt_pct(inp.data_quality_score_pct)}.",
                action_label_vi="Kiểm tra chất lượng dữ liệu",
                action_href="/data-quality",
            )
        )

    # Sort HIGH before MEDIUM and cap at 8
    severity_rank = {"HIGH": 0, "MEDIUM": 1}
    red_flags.sort(key=lambda item: (severity_rank[item.severity], item.pillar_key))
    red_flags = red_flags[:8]

    # --- Strengths ---
    if inp.revenue_growth_pct is not None and inp.revenue_growth_pct >= 5.0:
        strengths.append(
            HealthStrengthItem(
                pillar_key="revenue_growth",
                title_vi="Đà tăng trưởng doanh thu tích cực",
                evidence_vi=f"Doanh thu tăng {_fmt_pct(inp.revenue_growth_pct, signed=True)} so với kỳ đối chiếu.",
            )
        )
    if cost_visibility == "VISIBLE" and inp.gross_margin_pct is not None and inp.gross_margin_pct >= 20.0:
        strengths.append(
            HealthStrengthItem(
                pillar_key="profitability_margin",
                title_vi="Biên lợi nhuận gộp duy trì vững chắc",
                evidence_vi=(
                    f"Biên lợi nhuận gộp đạt {_fmt_pct(inp.gross_margin_pct)} với độ phủ giá vốn "
                    f"{_fmt_pct(inp.cost_coverage_pct)}."
                ),
            )
        )
    if inp.out_of_stock_ratio_pct is not None and inp.out_of_stock_ratio_pct <= 3.0 and inp.total_tracked_stock_items > 0:
        strengths.append(
            HealthStrengthItem(
                pillar_key="inventory_supply",
                title_vi="Kiểm soát tồn kho và độ sẵn hàng tốt",
                evidence_vi=f"Tỷ lệ hết hàng duy trì ở mức thấp ({_fmt_pct(inp.out_of_stock_ratio_pct)}).",
            )
        )
    if inp.top3_product_share_pct is not None and inp.top3_product_share_pct <= 25.0:
        strengths.append(
            HealthStrengthItem(
                pillar_key="portfolio_balance",
                title_vi="Cơ cấu danh mục sản phẩm phân bổ cân bằng",
                evidence_vi=f"3 mặt hàng dẫn đầu chỉ chiếm {_fmt_pct(inp.top3_product_share_pct)}, hạn chế rủi ro phụ thuộc.",
            )
        )
    if inp.data_quality_score_pct is not None and inp.data_quality_score_pct >= 95.0:
        strengths.append(
            HealthStrengthItem(
                pillar_key="data_and_forecast",
                title_vi="Nền tảng dữ liệu vận hành đạt độ tin cậy cao",
                evidence_vi=f"Điểm chất lượng dữ liệu 4 tiêu chí đạt {_fmt_pct(inp.data_quality_score_pct)}.",
            )
        )
    if not strengths:
        top_p = max(pillars, key=lambda p: p.score)
        strengths.append(
            HealthStrengthItem(
                pillar_key=top_p.pillar_key,
                title_vi=f"Trụ cột nổi trội nhất: {top_p.label_vi}",
                evidence_vi=f"Đạt {top_p.score:.2f}/100 điểm ({top_p.status_label_vi}).",
            )
        )

    return red_flags, strengths[:5]


def compute_business_health_score(
    inp: HealthScoringInputs,
    *,
    cost_visibility: HealthCostVisibility = "VISIBLE",
    is_single_branch: bool = False,
) -> HealthScoringOutput:
    """Compute transparent 0–100 score across the 6 retail business health pillars."""
    pillars = [
        _build_revenue_growth_pillar(inp, is_single_branch=is_single_branch),
        _build_profitability_pillar(inp, cost_visibility=cost_visibility),
        _build_inventory_supply_pillar(inp),
        _build_portfolio_balance_pillar(inp, is_single_branch=is_single_branch),
        _build_operational_stability_pillar(inp),
        _build_data_and_forecast_pillar(inp),
    ]

    total_weight = sum(p.weight_pct for p in pillars)
    overall_score = _clamp_score(
        sum(p.score * p.weight_pct for p in pillars) / total_weight
        if total_weight > 0
        else 60.0
    )
    overall_grade = grade_from_score(overall_score)
    overall_label = grade_label_vi(overall_grade)

    pillar_scores: dict[HealthPillarKey, float] = {
        p.pillar_key: p.score for p in pillars
    }
    weakest = min(pillars, key=lambda p: p.score)
    strongest = max(pillars, key=lambda p: p.score)

    red_flags, strengths = _derive_flags_and_strengths(
        inp,
        pillars,
        cost_visibility=cost_visibility,
        is_single_branch=is_single_branch,
    )

    scope_noun = "Chi nhánh" if is_single_branch else "Doanh nghiệp"
    summary_vi = (
        f"{scope_noun} đạt {overall_score:.2f}/100 điểm sức khỏe ({overall_label}). "
        f"Trụ cột vững nhất là {strongest.label_vi} ({strongest.score:.2f} điểm), "
        f"ưu tiên cải thiện trước là {weakest.label_vi} ({weakest.score:.2f} điểm)"
        + (
            f" với {len(red_flags)} tín hiệu rủi ro cần lưu ý."
            if red_flags
            else " và hiện chưa ghi nhận tín hiệu rủi ro nghiêm trọng."
        )
    )

    return HealthScoringOutput(
        overall_score=overall_score,
        health_grade=overall_grade,
        health_grade_label_vi=overall_label,
        summary_vi=summary_vi,
        pillars=pillars,
        pillar_scores=pillar_scores,
        red_flags=red_flags,
        strengths=strengths,
        weakest_pillar_key=weakest.pillar_key,
        weakest_pillar_label_vi=weakest.label_vi,
        weakest_pillar_score=weakest.score,
    )
