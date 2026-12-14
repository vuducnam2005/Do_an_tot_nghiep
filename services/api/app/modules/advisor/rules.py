"""Pure deterministic rule evaluator and conflict resolver for Business Advisor (advisor-rules-v1.0)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, ROUND_HALF_UP

from app.modules.advisor.schemas import (
    ADVISOR_RULE_VERSION,
    AdvisorActionCode,
    AdvisorActionItem,
    AdvisorEvidenceChip,
    AdvisorPriorityLevel,
    SalesTierCode,
)
from app.modules.products.profitability import CostVisibility, MarginBand
from app.modules.recommendations.decision_schemas import DecisionProposalType

ACTION_LABELS_VI: dict[AdvisorActionCode, str] = {
    "CHECK_EXPIRY_OR_DATA": "Kiểm tra lô quá hạn / Bổ sung dữ liệu",
    "CONSIDER_RESTOCK": "Cân nhắc bổ sung hàng",
    "ADJUST_SELLING_OR_PRICE": "Điều chỉnh cách bán / Kiểm tra giá",
    "PAUSE_RESTOCK": "Tạm dừng nhập / Giảm ưu tiên nhập",
    "REVIEW_DISCONTINUE": "Xem xét ngừng kinh doanh",
    "CONTINUE_SELL": "Tiếp tục bán / Theo dõi",
    "INSUFFICIENT_EVIDENCE": "Chưa đủ căn cứ",
}

SALES_TIER_LABELS_VI: dict[SalesTierCode, str] = {
    "BEST_SELLER": "Bán tốt",
    "STEADY": "Bán ổn định",
    "SLOW_MOVING": "Bán chậm",
    "NO_SALES_IN_PERIOD": "Không phát sinh bán",
    "OUT_OF_STOCK_NO_SALES": "Hết hàng — không phát sinh bán",
    "NEW_PRODUCT_OBSERVING": "Hàng mới — cần theo dõi",
    "DISCONTINUED": "Đã ngừng bán",
}


def _fmt_vnd(val: int | None) -> str:
    if val is None:
        return "Chưa rõ"
    return f"{val:,}".replace(",", ".") + " ₫"


def _fmt_pct(val: float | None, *, signed: bool = False) -> str:
    if val is None:
        return "Chưa rõ"
    prefix = "+" if signed and val > 0 else ""
    return f"{prefix}{val:.1f}%"


@dataclass(frozen=True)
class AdvisorRuleInput:
    """Normalized factual signals for a single product in the active scope."""

    product_id: str
    product_name: str
    category: str
    unit: str | None
    product_status: str  # ACTIVE | INACTIVE
    product_age_days: int | None
    location_id: str | None
    location_name: str

    # Sales signals (strictly current & previous period)
    window_days: int
    sales_tier: SalesTierCode
    revenue_vnd: int
    previous_revenue_vnd: int | None
    revenue_growth_pct: float | None
    units_sold: int
    distinct_orders: int
    active_sales_days: int
    revenue_share_pct: float | None

    # Stock & supply signals (as-of current inventory)
    has_stock_record: bool
    on_hand_quantity: int
    sellable_quantity: int
    inbound_quantity: int  # in_transit + pending_po
    reorder_level: int | None
    daily_velocity: float
    days_of_cover: float | None
    has_supplier_terms: bool
    suggested_order_qty: int | None

    # Expiry lot signals (as-of current business date)
    has_any_lot_for_item: bool
    expired_units: int
    expiring_today_units: int
    near_expiry_7d_units: int
    near_expiry_30d_units: int
    earliest_expiry_date: date | None

    # Profitability signals (strictly None when RESTRICTED!)
    cost_visibility: CostVisibility
    period_gross_profit_vnd: int | None = None
    period_gross_margin_pct: float | None = None
    cost_coverage_pct: float | None = None
    margin_band: MarginBand | None = None
    cost_basis_source: str | None = None

    as_of_sales_end: date | None = None
    as_of_inventory_date: date = field(default_factory=date.today)
    can_propose_decisions: bool = False


def evaluate_item_recommendation(inp: AdvisorRuleInput) -> AdvisorActionItem:
    """Evaluate a deterministic, conflict-aware business recommendation for one item.

    Guarantees:
    - Never recommends selling expired goods.
    - Never recommends restocking when heavy near-expiry stock exists without flagging the conflict.
    - Never labels an out-of-stock 0-sales item as slow-moving or recommends discontinuing it.
    - Never recommends discontinuing from a single period or for a newly added item.
    - Never leaks cost/margin/loss signals when `cost_visibility == 'RESTRICTED'`.
    - Priority score is explicitly NOT probability of success (`is_probability_of_success=False`).
    """
    can_see_cost = inp.cost_visibility == "VISIBLE"
    unit_suffix = f" {inp.unit}" if inp.unit else ""
    near_30d_total = inp.expiring_today_units + inp.near_expiry_7d_units + inp.near_expiry_30d_units

    conflicts: list[str] = []
    conflict_notes: list[str] = []
    missing_inputs: list[str] = []
    evidence: list[AdvisorEvidenceChip] = [
        AdvisorEvidenceChip(
            label_vi="Doanh thu kỳ",
            value_vi=_fmt_vnd(inp.revenue_vnd),
            tone="positive" if inp.sales_tier == "BEST_SELLER" else "neutral",
        ),
        AdvisorEvidenceChip(
            label_vi="Sản lượng bán",
            value_vi=f"{inp.units_sold:,}".replace(",", ".") + unit_suffix,
            tone="neutral",
        ),
    ]

    if inp.has_stock_record:
        evidence.append(
            AdvisorEvidenceChip(
                label_vi="Tồn khả dụng",
                value_vi=f"{inp.sellable_quantity:,}".replace(",", ".") + unit_suffix,
                tone=(
                    "danger"
                    if inp.sellable_quantity == 0
                    else "warning"
                    if inp.reorder_level is not None and inp.sellable_quantity <= inp.reorder_level
                    else "neutral"
                ),
            )
        )
    else:
        missing_inputs.append("Chưa có bản ghi tồn kho hiện tại cho mặt hàng này trong phạm vi chọn.")

    if inp.days_of_cover is not None:
        evidence.append(
            AdvisorEvidenceChip(
                label_vi="Ước lượng đủ bán",
                value_vi=f"{inp.days_of_cover:.1f} ngày",
                tone="danger" if inp.days_of_cover < 5 else "warning" if inp.days_of_cover < 10 else "neutral",
            )
        )

    if inp.expired_units > 0:
        evidence.append(
            AdvisorEvidenceChip(
                label_vi="Lô đã quá hạn",
                value_vi=f"{inp.expired_units:,}".replace(",", ".") + unit_suffix,
                tone="danger",
            )
        )
    elif near_30d_total > 0:
        evidence.append(
            AdvisorEvidenceChip(
                label_vi="Lô cận hạn ≤30 ngày",
                value_vi=f"{near_30d_total:,}".replace(",", ".") + unit_suffix,
                tone="warning",
            )
        )

    if can_see_cost:
        if inp.period_gross_margin_pct is not None:
            evidence.append(
                AdvisorEvidenceChip(
                    label_vi="Biên lãi gộp kỳ",
                    value_vi=_fmt_pct(inp.period_gross_margin_pct),
                    tone=(
                        "danger"
                        if inp.period_gross_margin_pct < 0
                        else "warning"
                        if inp.period_gross_margin_pct < 15
                        else "positive"
                    ),
                )
            )
        elif inp.revenue_vnd > 0:
            missing_inputs.append("Chưa có giá vốn hợp lệ để đánh giá biên lãi gộp.")
        if inp.cost_coverage_pct is not None and inp.cost_coverage_pct < 99.9 and inp.revenue_vnd > 0:
            missing_inputs.append(
                f"Độ phủ giá vốn mới đạt {inp.cost_coverage_pct:.1f}% doanh thu kỳ này."
            )

    if not inp.has_supplier_terms:
        missing_inputs.append("Chưa cấu hình thời gian giao hàng và lượng đặt tối thiểu từ nhà cung cấp.")
    if not inp.has_any_lot_for_item and inp.on_hand_quantity > 0:
        missing_inputs.append("Chưa gắn thông tin lô và hạn sử dụng cho lượng tồn hiện tại.")

    # Helper flags
    is_low_stock = inp.has_stock_record and (
        inp.sellable_quantity == 0
        or (
            inp.reorder_level is not None
            and (inp.sellable_quantity + inp.inbound_quantity) <= inp.reorder_level
        )
        or (inp.days_of_cover is not None and inp.days_of_cover < 7.0)
    )
    is_overstock = inp.has_stock_record and inp.sellable_quantity > 0 and (
        (inp.days_of_cover is not None and inp.days_of_cover >= 60.0)
        or (
            inp.reorder_level is not None
            and inp.reorder_level > 0
            and inp.sellable_quantity >= inp.reorder_level * 3
            and inp.sales_tier in ("SLOW_MOVING", "NO_SALES_IN_PERIOD")
        )
    )
    heavy_near_expiry = near_30d_total > 0 and (
        inp.expiring_today_units > 0
        or inp.near_expiry_7d_units > 0
        or (inp.on_hand_quantity > 0 and (near_30d_total / max(1, inp.on_hand_quantity)) >= 0.4)
    )
    is_loss = can_see_cost and inp.period_gross_margin_pct is not None and inp.period_gross_margin_pct < 0
    is_thin_margin = (
        can_see_cost
        and inp.period_gross_margin_pct is not None
        and 0 <= inp.period_gross_margin_pct < 15.0
    )
    is_good_margin = (
        can_see_cost
        and inp.period_gross_margin_pct is not None
        and inp.period_gross_margin_pct >= 20.0
    )

    action_code: AdvisorActionCode
    priority_level: AdvisorPriorityLevel
    priority_score: float
    reason_vi: str
    next_step_vi: str
    proposal_type: DecisionProposalType = "ASSORTMENT_FOCUS"

    # RULE 1: EXPIRED LOTS ALWAYS TOP SAFETY PRIORITY — NEVER RECOMMEND SELLING!
    if inp.expired_units > 0:
        action_code = "CHECK_EXPIRY_OR_DATA"
        priority_level = "HIGH"
        priority_score = 95.0
        proposal_type = "DATA_HYGIENE_ACTION"
        reason_vi = (
            f"Có {inp.expired_units:,}{unit_suffix} đã quá hạn sử dụng cần tách khỏi khu bán ngay. "
            "Tuyệt đối không bán hoặc thay đổi nhãn hạn dùng."
        ).replace(",", ".")
        next_step_vi = "Cách ly lô quá hạn, ghi nhận kiểm tra kho và lập chứng từ xử lý theo quy trình."
        if is_low_stock and inp.sales_tier in ("BEST_SELLER", "STEADY"):
            conflicts.append("CONFLICT_EXPIRED_VS_RESTOCK")
            conflict_notes.append(
                "Mặt hàng có nhu cầu bán nhưng đang có lô quá hạn: cần cách ly/xử lý sạch lô quá hạn trước khi cân nhắc nhập lô mới."
            )

    # RULE 2: EXPIRING TODAY OR HEAVY NEAR-EXPIRY 7D CONFLICTS WITH RESTOCK
    elif inp.expiring_today_units > 0 or (heavy_near_expiry and is_low_stock):
        action_code = "CHECK_EXPIRY_OR_DATA"
        priority_level = "HIGH"
        priority_score = 88.0 if inp.expiring_today_units > 0 else 82.0
        proposal_type = "ASSORTMENT_FOCUS"
        if is_low_stock:
            conflicts.append("CONFLICT_NEAR_EXPIRY_VS_RESTOCK")
            conflict_notes.append(
                "Không khuyên nhập thêm lúc này dù sức bán tốt vì đang có lượng hàng cận hạn cần xử lý ưu tiên để tránh hư hỏng chồng chéo."
            )
        reason_vi = (
            f"Có {near_30d_total:,}{unit_suffix} cận hạn trong 30 ngày "
            f"(trong đó {inp.expiring_today_units + inp.near_expiry_7d_units:,}{unit_suffix} đến hạn trong 7 ngày). "
            "Cần kiểm tra chất lượng lô và ưu tiên tiêu thụ hợp lệ trước khi nhập mới."
        ).replace(",", ".")
        next_step_vi = "Mở danh sách lô để kiểm tra thực tế và lên phương án xả hàng hợp lệ hoặc cách ly nếu không đạt chuẩn."

    # RULE 3: DISCONTINUED PRODUCT
    elif inp.product_status == "INACTIVE" or inp.sales_tier == "DISCONTINUED":
        if inp.on_hand_quantity > 0:
            action_code = "PAUSE_RESTOCK"
            priority_level = "MEDIUM"
            priority_score = 62.0
            proposal_type = "ASSORTMENT_FOCUS"
            reason_vi = (
                f"Mặt hàng đã chuyển trạng thái ngừng kinh doanh nhưng vẫn còn tồn {inp.on_hand_quantity:,}{unit_suffix}. "
                "Không nhập thêm và rà soát phương án giải phóng tồn còn hợp lệ."
            ).replace(",", ".")
            next_step_vi = "Kiểm tra tồn kho còn lại tại chi nhánh và xử lý nốt theo chính sách."
        else:
            action_code = "INSUFFICIENT_EVIDENCE"
            priority_level = "LOW"
            priority_score = 20.0
            proposal_type = "ASSORTMENT_FOCUS"
            reason_vi = "Mặt hàng đang ở trạng thái ngừng kinh doanh và tồn kho bằng 0."
            next_step_vi = "Không cần thao tác bổ sung."

    # RULE 4: OUT OF STOCK WITH 0 SALES — DO NOT LABEL SLOW OR DISCONTINUE!
    elif inp.sales_tier == "OUT_OF_STOCK_NO_SALES":
        action_code = "CONSIDER_RESTOCK" if (inp.previous_revenue_vnd or 0) > 0 else "CHECK_EXPIRY_OR_DATA"
        priority_level = "HIGH" if (inp.previous_revenue_vnd or 0) > 0 else "MEDIUM"
        priority_score = 80.0 if (inp.previous_revenue_vnd or 0) > 0 else 58.0
        proposal_type = "STOCK_REPLENISHMENT_ADVISORY"
        conflicts.append("CONFLICT_STOCKOUT_MASKING_DEMAND")
        conflict_notes.append(
            "Không phát sinh đơn trong kỳ nhưng tồn hiện tại bằng 0: không kết luận mặt hàng bán chậm hay ngừng kinh doanh vì có thể đứt hàng."
        )
        reason_vi = (
            "Không ghi nhận doanh số trong kỳ nhưng tồn khả dụng hiện bằng 0. "
            "Cần kiểm tra lịch sử đứt hàng trước khi đánh giá sức mua thực tế."
        )
        next_step_vi = (
            "Kiểm tra nhu cầu kỳ trước và bổ sung điều khoản nhà cung cấp nếu tiếp tục kinh doanh."
        )

    # RULE 5: NEW PRODUCT (< 14 DAYS) — DO NOT JUMP TO STRONG NEGATIVE ACTIONS
    elif inp.sales_tier == "NEW_PRODUCT_OBSERVING":
        action_code = "INSUFFICIENT_EVIDENCE"
        priority_level = "LOW"
        priority_score = 32.0
        proposal_type = "ASSORTMENT_FOCUS"
        reason_vi = (
            "Mặt hàng mới đưa vào danh mục chưa đủ tối thiểu 14 ngày quan sát để kết luận sức bán hoặc ngừng kinh doanh."
        )
        next_step_vi = "Tiếp tục theo dõi sức bán và tồn kho trong 2–4 tuần đầu."

    # RULE 6: GROSS LOSS (ONLY WHEN COST VISIBLE!)
    elif is_loss and inp.revenue_vnd > 0:
        action_code = "ADJUST_SELLING_OR_PRICE"
        priority_level = "HIGH"
        priority_score = 90.0
        proposal_type = "PRICE_ADJUSTMENT"
        if is_low_stock:
            conflicts.append("CONFLICT_LOSS_VS_RESTOCK")
            conflict_notes.append(
                "Mặt hàng sắp hết hàng nhưng đang ghi nhận lỗ gộp: cần rà soát giá bán/giá vốn trước khi nhập bổ sung."
            )
        reason_vi = (
            f"Mặt hàng đang ghi nhận lỗ gộp trong kỳ (biên {_fmt_pct(inp.period_gross_margin_pct)}, "
            f"lãi gộp {_fmt_vnd(inp.period_gross_profit_vnd)}). Cần kiểm tra lại giá bán, chiết khấu hoặc giá nhập."
        )
        next_step_vi = "Tạo đề xuất rà soát bảng giá và kiểm tra giá nhập tại danh mục sản phẩm."

    # RULE 7: CONSIDER RESTOCK (STRONG/STEADY DEMAND + LOW STOCK + NO NEAR-EXPIRY CONFLICT)
    elif is_low_stock and inp.sales_tier in ("BEST_SELLER", "STEADY"):
        action_code = "CONSIDER_RESTOCK"
        priority_level = "HIGH" if inp.sellable_quantity == 0 or (inp.days_of_cover is not None and inp.days_of_cover < 4.0) else "MEDIUM"
        priority_score = 86.0 if inp.sellable_quantity == 0 else 76.0
        proposal_type = "STOCK_REPLENISHMENT_ADVISORY"
        if is_thin_margin:
            conflicts.append("CONFLICT_THIN_MARGIN_VS_RESTOCK")
            conflict_notes.append(
                "Mặt hàng bán đều nhưng biên lãi gộp mỏng (<15%): cân nhắc đàm phán lại giá nhập khi đặt bổ sung."
            )
        qty_note = (
            f" Lượng gợi ý tham khảo: {inp.suggested_order_qty:,}{unit_suffix}.".replace(",", ".")
            if inp.suggested_order_qty is not None
            else " Chưa đủ dữ liệu thời gian giao hàng và lượng đặt tối thiểu để tính tự động số lượng đặt."
        )
        reason_vi = (
            f"Sức bán ổn định ({inp.units_sold:,}{unit_suffix} trong {inp.window_days} ngày) trong khi tồn khả dụng "
            f"còn {inp.sellable_quantity:,}{unit_suffix}.{qty_note}"
        ).replace(",", ".")
        next_step_vi = "Kiểm tra hàng đang về và tạo đề xuất bổ sung tồn kho chờ quản lý duyệt."

    # RULE 8: REVIEW DISCONTINUE — STRICT MULTI-PERIOD EVIDENCE REQUIRED!
    elif (
        inp.window_days >= 30
        and inp.sales_tier in ("NO_SALES_IN_PERIOD", "SLOW_MOVING")
        and inp.units_sold <= 1
        and (inp.previous_revenue_vnd is not None and inp.previous_revenue_vnd == 0)
        and inp.has_stock_record
        and inp.on_hand_quantity > 0
        and (inp.product_age_days is None or inp.product_age_days >= 30)
        and not is_good_margin
    ):
        action_code = "REVIEW_DISCONTINUE"
        priority_level = "MEDIUM"
        priority_score = 68.0
        proposal_type = "ASSORTMENT_FOCUS"
        reason_vi = (
            "Mặt hàng hầu như không phát sinh bán qua cả kỳ hiện tại lẫn kỳ liền trước dù vẫn còn tồn kho hiện tại. "
            "Cần rà soát lịch sử trưng bày/giá bán trước khi xem xét thu gọn danh mục."
        )
        next_step_vi = "Tạo đề xuất rà soát danh mục chờ quản lý đánh giá (hệ thống không tự ngừng bán)."

    # RULE 9: PAUSE RESTOCK (OVERSTOCK OR HEAVY NEAR-EXPIRY ON SLOW ITEM)
    elif is_overstock or (heavy_near_expiry and inp.sales_tier in ("SLOW_MOVING", "NO_SALES_IN_PERIOD")):
        action_code = "PAUSE_RESTOCK"
        priority_level = "HIGH" if heavy_near_expiry else "MEDIUM"
        priority_score = 78.0 if heavy_near_expiry else 66.0
        proposal_type = "ASSORTMENT_FOCUS"
        reason_vi = (
            f"Tồn kho hiện tại ({inp.sellable_quantity:,}{unit_suffix}) cao so với tốc độ tiêu thụ thực tế"
            + (
                f", kèm {near_30d_total:,}{unit_suffix} cận hạn trong 30 ngày."
                if heavy_near_expiry
                else "."
            )
            + " Nên tạm giãn nhập để tránh ứ đọng vốn (vẫn tiếp tục bán phần tồn hợp lệ)."
        ).replace(",", ".")
        next_step_vi = "Tạm giảm ưu tiên nhập hàng và xem xét trưng bày/khuyến mãi hợp lệ để giải phóng tồn."

    # RULE 10: ADJUST SELLING OR PRICE (SLOW MOVING OR THIN MARGIN WITH ENOUGH SAMPLES)
    elif (
        inp.sales_tier in ("SLOW_MOVING", "NO_SALES_IN_PERIOD")
        and inp.has_stock_record
        and inp.on_hand_quantity > 0
    ) or (is_thin_margin and inp.revenue_vnd > 0 and inp.distinct_orders >= 3):
        action_code = "ADJUST_SELLING_OR_PRICE"
        priority_level = "MEDIUM"
        priority_score = 64.0 if is_thin_margin else 56.0
        proposal_type = "PRICE_ADJUSTMENT" if is_thin_margin else "ASSORTMENT_FOCUS"
        if is_good_margin and inp.sales_tier in ("SLOW_MOVING", "NO_SALES_IN_PERIOD"):
            conflicts.append("CONFLICT_SLOW_BUT_GOOD_MARGIN")
            conflict_notes.append(
                "Bán chậm nhưng biên lãi gộp tốt: ưu tiên cải thiện trưng bày hoặc gói bán kèm thay vì vội ngừng bán."
            )
        if is_thin_margin and inp.sales_tier not in ("SLOW_MOVING", "NO_SALES_IN_PERIOD"):
            reason_vi = (
                f"Biên lãi gộp kỳ này mỏng ({_fmt_pct(inp.period_gross_margin_pct)}) dù có đơn phát sinh. "
                "Nên rà soát giá bán, chi phí chiết khấu hoặc thương lượng lại giá vốn."
            )
        else:
            reason_vi = (
                f"Mặt hàng bán chậm ({inp.units_sold:,}{unit_suffix} / {inp.distinct_orders} đơn trong kỳ) "
                f"trong khi tồn hiện tại còn {inp.on_hand_quantity:,}{unit_suffix}. "
                "Lưu ý chỉ có mốc tồn hiện tại, chưa khẳng định cả kỳ luôn đủ hàng trên kệ."
            ).replace(",", ".")
        next_step_vi = "Kiểm tra vị trí trưng bày, mức giá cạnh tranh và tạo đề xuất điều chỉnh nếu cần."

    # RULE 11: CONTINUE SELL / MONITOR
    elif inp.sales_tier in ("BEST_SELLER", "STEADY"):
        action_code = "CONTINUE_SELL"
        priority_level = "LOW"
        priority_score = 35.0
        proposal_type = "ASSORTMENT_FOCUS"
        if can_see_cost and (inp.cost_coverage_pct is None or inp.cost_coverage_pct < 50.0):
            conflicts.append("CONFLICT_LOW_COST_COVERAGE")
            conflict_notes.append(
                "Sức bán tốt nhưng độ phủ giá vốn chưa đầy đủ — chưa đủ căn cứ khẳng định hiệu quả sinh lời thực tế."
            )
        reason_vi = (
            f"Sức bán tốt ({_fmt_vnd(inp.revenue_vnd)}, {inp.distinct_orders} đơn), tồn kho đang ở mức an toàn."
        )
        next_step_vi = "Duy trì trưng bày, theo dõi nhịp bán và hạn dùng định kỳ."

    # RULE 12: FALLBACK INSUFFICIENT EVIDENCE
    else:
        action_code = "INSUFFICIENT_EVIDENCE"
        priority_level = "LOW"
        priority_score = 25.0
        proposal_type = "DATA_HYGIENE_ACTION"
        reason_vi = (
            "Chưa đủ tín hiệu đồng nhất về bán hàng, tồn kho hoặc giá vốn để đưa ra khuyến nghị hành động mạnh."
        )
        next_step_vi = "Bổ sung đầy đủ dữ liệu tồn kho, giá gốc và hạn dùng để hệ thống đánh giá chính xác hơn."

    score_quantized = float(
        Decimal(str(priority_score)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    )
    action_key = f"{action_code.lower()}:{inp.product_id}:{inp.location_id or 'all'}"

    return AdvisorActionItem(
        action_key=action_key,
        action_code=action_code,
        action_label_vi=ACTION_LABELS_VI[action_code],
        priority_level=priority_level,
        priority_score=score_quantized,
        is_probability_of_success=False,
        product_id=inp.product_id,
        product_name=inp.product_name,
        category=inp.category,
        unit=inp.unit,
        location_id=inp.location_id,
        location_name=inp.location_name,
        summary_reason_vi=reason_vi,
        evidence_metrics=evidence,
        conflict_codes=conflicts,
        conflict_notes_vi=conflict_notes,
        missing_inputs_vi=missing_inputs,
        next_step_vi=next_step_vi,
        handoff_proposal_type=proposal_type,
        can_handoff_proposal=inp.can_propose_decisions and action_code != "CONTINUE_SELL",
        rule_version=ADVISOR_RULE_VERSION,
        as_of_sales_end=inp.as_of_sales_end,
        as_of_inventory_date=inp.as_of_inventory_date,
    )
