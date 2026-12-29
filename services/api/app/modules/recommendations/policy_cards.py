"""Turn a policy row into the short Vietnamese card a manager reads: situation, policy, state."""

from __future__ import annotations

from decimal import Decimal
from typing import Any
from urllib.parse import urlencode

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.modules.inventory.models import StockTransfer, StockTransferLine
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product
from app.modules.purchasing.models import PurchaseOrder, PurchaseOrderLine
from app.modules.recommendations.models import DecisionProposal
from app.modules.recommendations.policy_rows import (
    ACTIONABLE,
    OVERSTOCK_COVER_DAYS,
    POLICY_KEY_PREFIX,
    PolicyData,
    PolicyRow,
    RECENT_DAYS,
    TARGET_MARGIN_PCT,
    open_plan_lines,
)
from app.modules.recommendations.policy_schemas import (
    PolicyActionLine,
    PolicyCard,
    PolicyCardState,
    PolicyConflict,
    PolicyDocument,
    PolicySurge,
)
from app.modules.replenishment.models import ReplenishmentPlan
from app.modules.replenishment.schemas import REFERENCE_SHORTFALL_NOTE_VI
from app.modules.replenishment.service import INTERNAL_TRANSFER_LEAD_TIME_DAYS

SERVICE_LEVEL_PCT = {"SL_80": 80, "SL_90": 90, "SL_95": 95}
TRANSFER_STATUS_VI = {"DRAFT": "Bản nháp", "IN_TRANSIT": "Đang chuyển", "PARTIALLY_RECEIVED": "Đã nhận một phần"}
PO_STATUS_VI = {
    "DRAFT": "Bản nháp",
    "SUBMITTED": "Chờ duyệt",
    "APPROVED": "Đã duyệt",
    "PARTIALLY_RECEIVED": "Đã nhận một phần",
}
PROPOSAL_STATUS_VI = {"DRAFT": "Bản nháp", "PENDING_APPROVAL": "Chờ phê duyệt", "APPROVED": "Đang thực hiện"}

Pair = tuple[str | None, str]


def num(value: float | int, digits: int = 1) -> str:
    """1234.5 -> '1.234,5', without a trailing ',0'."""
    rounded = round(float(value), digits)
    text = f"{int(rounded):,}" if rounded == int(rounded) else f"{rounded:,.{digits}f}"
    return text.replace(",", "\x00").replace(".", ",").replace("\x00", ".")


def money(value: Decimal | str | int) -> str:
    return f"{num(int(Decimal(str(value))), 0)} ₫"


def policy_key(row_kind: str, location_id: str | None, product_public_id: str) -> str:
    return f"{POLICY_KEY_PREFIX}{row_kind}:{location_id or 'all'}:{product_public_id}:"


def transfer_document(public_id: str, code: str, status: str) -> PolicyDocument:
    return PolicyDocument(
        kind="TRANSFER",
        document_id=public_id,
        code=code,
        status=status,
        status_label_vi=TRANSFER_STATUS_VI.get(status, "Đã xử lý"),
        href=f"/inventory?tab=transfers&transfer={public_id}",
    )


def purchase_document(public_id: str, code: str, status: str) -> PolicyDocument:
    return PolicyDocument(
        kind="PURCHASE_ORDER",
        document_id=public_id,
        code=code,
        status=status,
        status_label_vi=PO_STATUS_VI.get(status, "Đã xử lý"),
        href=f"/purchasing?tab=orders&poId={public_id}",
    )


def plan_document(plan: ReplenishmentPlan) -> PolicyDocument:
    return PolicyDocument(
        kind="PLAN",
        document_id=plan.public_id,
        code=plan.plan_code,
        status=plan.status,
        status_label_vi=PROPOSAL_STATUS_VI.get(plan.status, "Đã xử lý"),
        href=f"/replenishment?tab=plans&plan_id={plan.public_id}",
    )


def proposal_document(proposal: DecisionProposal) -> PolicyDocument:
    return PolicyDocument(
        kind="PROPOSAL",
        document_id=proposal.public_id,
        code=proposal.proposal_code,
        status=proposal.status,
        status_label_vi=PROPOSAL_STATUS_VI.get(proposal.status, "Đã xử lý"),
        href=f"/decisions?tab=proposals&proposal_id={proposal.public_id}",
    )


def load_open_documents(session: Session, *, ns: str, rows: list[PolicyRow]) -> dict[Pair, list[PolicyDocument]]:
    """What is already under way for the cards on screen, so nobody orders the same goods twice."""
    documents: dict[Pair, list[PolicyDocument]] = {}
    pairs = {row.key for row in rows}
    external_ids = {external for _, external in pairs}
    if not pairs:
        return documents
    for loc_pub, external, public_id, code, status in session.execute(
        select(
            OrgLocation.public_id,
            Product.external_product_id,
            StockTransfer.public_id,
            StockTransfer.transfer_code,
            StockTransfer.status,
        )
        .join(StockTransferLine, StockTransferLine.transfer_id == StockTransfer.id)
        .join(Product, Product.id == StockTransferLine.product_id)
        .join(OrgLocation, OrgLocation.id == StockTransfer.destination_location_id)
        .where(
            StockTransfer.source_namespace == ns,
            StockTransfer.status.in_(tuple(TRANSFER_STATUS_VI)),
            Product.external_product_id.in_(external_ids),
        )
        .order_by(StockTransfer.id.desc())
    ):
        if (loc_pub, external) in pairs:
            documents.setdefault((loc_pub, external), []).append(transfer_document(public_id, code, status))
    for loc_pub, external, public_id, code, status in session.execute(
        select(
            OrgLocation.public_id,
            Product.external_product_id,
            PurchaseOrder.public_id,
            PurchaseOrder.po_code,
            PurchaseOrder.status,
        )
        .join(PurchaseOrderLine, PurchaseOrderLine.purchase_order_id == PurchaseOrder.id)
        .join(Product, Product.id == PurchaseOrderLine.product_id)
        .join(OrgLocation, OrgLocation.id == PurchaseOrder.destination_location_id)
        .where(
            PurchaseOrder.source_namespace == ns,
            PurchaseOrder.status.in_(tuple(PO_STATUS_VI)),
            Product.external_product_id.in_(external_ids),
        )
        .order_by(PurchaseOrder.id.desc())
    ):
        if (loc_pub, external) in pairs:
            documents.setdefault((loc_pub, external), []).append(purchase_document(public_id, code, status))
    for pair, plans in open_plan_lines(session, ns=ns, pairs=pairs).items():
        documents.setdefault(pair, []).extend(plan_document(plan) for plan in plans)
    return documents


def load_open_proposals(session: Session, *, ns: str, rows: list[PolicyRow]) -> dict[str, DecisionProposal]:
    """The latest unfinished decision per policy key (kind + location + product)."""
    keys = [
        policy_key(row.kind, row.location_id, row.product_public_id) for row in rows if row.kind != "RESTOCK"
    ]
    if not keys:
        return {}
    found: dict[str, DecisionProposal] = {}
    for proposal in session.scalars(
        select(DecisionProposal)
        .where(
            DecisionProposal.source_namespace == ns,
            DecisionProposal.status.in_(tuple(PROPOSAL_STATUS_VI)),
            or_(*(DecisionProposal.source_alert_target_key.startswith(key, autoescape=True) for key in keys)),
        )
        .order_by(DecisionProposal.id)
    ):
        found[str(proposal.source_alert_target_key).rsplit(":", 1)[0] + ":"] = proposal
    return found


def load_decided_keys(session: Session, *, ns: str) -> set[str]:
    """Policy keys (kind + location + product) that already have an unfinished decision."""
    keys = session.scalars(
        select(DecisionProposal.source_alert_target_key).where(
            DecisionProposal.source_namespace == ns,
            DecisionProposal.status.in_(tuple(PROPOSAL_STATUS_VI)),
            DecisionProposal.source_alert_target_key.startswith(POLICY_KEY_PREFIX, autoescape=True),
        )
    )
    return {str(key).rsplit(":", 1)[0] + ":" for key in keys}


def is_under_way(row: PolicyRow, documents: list[PolicyDocument]) -> bool:
    """A restock need is under way when its plan waits for approval, or open documents already cover it."""
    if any(doc.kind == "PLAN" for doc in documents):
        return True
    actionable = row.line is not None and row.line.eligibility_status in ACTIONABLE
    return bool(documents) and not actionable


def _badge(row: PolicyRow) -> str:
    if row.kind == "RESTOCK":
        return "Khẩn cấp" if row.severity == "CRITICAL" else "Cần bù hàng"
    if row.kind == "RAISE_MIN_STOCK":
        return "Sức mua tăng cao"
    if row.kind == "REVIEW_PRICE":
        return "Bán dưới giá vốn" if (row.margin_pct or 0) < 0 else "Biên lãi mỏng"
    return "Cận hạn" if row.near_expiry_units else "Tồn cao"


def _headline(row: PolicyRow, *, horizon: int) -> str:
    unit, place = row.unit, row.location_name
    if row.kind == "RESTOCK":
        demand = ""
        if row.demand_in_horizon:
            if horizon == 1:
                if row.daily_basis == "FORECAST":
                    basis = "Dự báo hôm nay"
                elif row.daily_basis == "BENCHMARK":
                    basis = "Ước tính chuẩn hôm nay"
                else:
                    basis = "Theo nhịp bán hôm nay"
            else:
                if row.daily_basis == "FORECAST":
                    basis = f"Dự báo {horizon} ngày tới"
                elif row.daily_basis == "BENCHMARK":
                    basis = f"Ước tính chuẩn, {horizon} ngày tới"
                else:
                    basis = f"Theo nhịp bán, {horizon} ngày tới"
            demand = f" ({basis} cần {num(row.demand_in_horizon)} {unit})"
        if row.sellable == 0:
            return f"Đã hết hàng bán được tại {place}{demand}."
        if row.days_of_cover is not None:
            return (
                f"Còn bán được {num(row.sellable)} {unit} tại {place} — "
                f"dự kiến hết trong {num(row.days_of_cover)} ngày{demand}."
            )
        return f"Còn {num(row.sellable)} {unit} tại {place} — dưới ngưỡng tồn tối thiểu {num(row.minimum_stock)} {unit}."
    if row.kind == "RAISE_MIN_STOCK":
        sold = (
            f"{num(row.sales.current_units)} {unit} hôm nay"
            if horizon == 1
            else f"{num(row.sales.current_units)} {unit} trong {horizon} ngày"
        )
        prev_label = "hôm qua" if horizon == 1 else "kỳ trước"
        cover = f" Tồn còn đủ khoảng {num(row.days_of_cover)} ngày." if row.days_of_cover is not None else ""
        if row.surge_pct is None:
            return f"Sức mua mới phát sinh tại {place}: bán {sold}, {prev_label} chưa bán.{cover}"
        return (
            f"Sức mua tăng {num(row.surge_pct)}% tại {place}: bán {sold}, "
            f"{prev_label} {num(row.sales.previous_units)} {unit}.{cover}"
        )
    if row.kind == "REVIEW_PRICE":
        if (row.margin_pct or 0) < 0:
            return f"Đang bán dưới giá vốn: biên gộp {num(row.margin_pct or 0)}% trong {RECENT_DAYS} ngày."
        return f"Biên gộp chỉ {num(row.margin_pct or 0)}% trong {RECENT_DAYS} ngày."
    if row.near_expiry_units and row.earliest_expiry:
        return (
            f"{num(row.near_expiry_units)} {unit} tại {place} sắp hết hạn, "
            f"lô sớm nhất ngày {row.earliest_expiry:%d/%m/%Y}."
        )
    if row.days_of_cover is not None:
        return (
            f"Tồn {num(row.sellable)} {unit} tại {place}, đủ bán khoảng {num(row.days_of_cover, 0)} ngày — "
            f"dư {num(row.excess_units)} {unit} so với nhu cầu {OVERSTOCK_COVER_DAYS} ngày."
        )
    return f"Tồn {num(row.sellable)} {unit} tại {place} nhưng {RECENT_DAYS} ngày qua chưa bán được."


def _restock_actions(row: PolicyRow, data: PolicyData) -> list[PolicyActionLine]:
    line, unit = row.line, row.unit
    actions: list[PolicyActionLine] = []
    if line is not None and line.eligibility_status in ACTIONABLE:
        moved = int(line.system_suggested_transfer_base_qty or 0)
        if moved > 0:
            surplus = int(line.donor_surplus_available_qty or 0)
            actions.append(
                PolicyActionLine(
                    action="TRANSFER",
                    text_vi=(
                        f"Xuất điều chuyển {num(moved)} {unit} từ {line.donor_location_name} "
                        f"(đang dư {num(surplus)} {unit}, nhận sau ~{INTERNAL_TRANSFER_LEAD_TIME_DAYS} ngày)"
                    ),
                    base_qty=moved,
                    source_location_id=line.donor_location_id,
                    source_location_name=line.donor_location_name,
                    source_surplus_units=surplus,
                    lead_time_days=INTERNAL_TRANSFER_LEAD_TIME_DAYS,
                )
            )
        bought = int(line.system_suggested_buy_purchase_qty or 0)
        if bought > 0:
            base = int(line.system_suggested_buy_base_qty or 0)
            same_unit = int(line.unit_conversion_factor or 1) == 1
            quantity = f"{num(base)} {unit}" if same_unit else f"{num(bought)} {line.purchase_unit} (= {num(base)} {unit})"
            notes = [f"đệm an toàn {SERVICE_LEVEL_PCT[data.service_level]}%"]
            if data.cost_visible and line.estimated_buy_cost_vnd is not None:
                notes.append(f"vốn dự kiến {money(line.estimated_buy_cost_vnd)}")
            actions.append(
                PolicyActionLine(
                    action="BUY",
                    text_vi=f"Đặt mua bổ sung {quantity} từ {line.supplier_name} ({' · '.join(notes)})",
                    base_qty=base,
                    purchase_qty=bought,
                    purchase_unit=line.purchase_unit,
                    unit_conversion_factor=line.unit_conversion_factor,
                    min_purchase_qty=line.moq_purchase_units,
                    purchase_multiple=line.order_multiple_purchase_units,
                    lead_time_days=line.lead_time_days,
                    supplier_name=line.supplier_name,
                    estimated_cost_vnd=line.estimated_buy_cost_vnd if data.cost_visible else None,
                )
            )
    if row.reference_units:
        actions.append(
            PolicyActionLine(
                action="REFERENCE_SHORTFALL",
                text_vi=f"{'Còn thiếu' if actions else 'Đang thiếu'} ước tính {num(row.reference_units)} {unit}",
                base_qty=row.reference_units,
            )
        )
    return actions


def _actions(row: PolicyRow, data: PolicyData) -> tuple[str, list[PolicyActionLine]]:
    unit = row.unit
    if row.kind == "RESTOCK":
        return "Bổ sung hàng", _restock_actions(row, data)
    if row.kind == "RAISE_MIN_STOCK":
        target = int(row.suggested_minimum or 0)
        prioritize = PolicyActionLine(
            action="PRIORITIZE_STOCK", text_vi=f"Ưu tiên phân bổ tồn cho {row.location_name}", base_qty=None
        )
        if target <= row.minimum_stock:
            return "Giữ hàng cho cao điểm", [prioritize]
        return "Nâng ngưỡng tồn", [
            PolicyActionLine(
                action="RAISE_MIN_STOCK",
                text_vi=(
                    f"Nâng ngưỡng tồn tối thiểu lên {num(target)} {unit} "
                    f"(hiện {num(row.minimum_stock)}, mức phục vụ cao điểm 95%)"
                ),
                base_qty=target,
            ),
            prioritize,
        ]
    if row.kind == "REVIEW_PRICE":
        now = [
            f"{label} {money(round(value))}"
            for label, value in (("đang bán bình quân", row.average_price), ("giá niêm yết", row.list_price))
            if value
        ]
        return "Rà soát giá", [
            PolicyActionLine(
                action="REVIEW_PRICE",
                text_vi=_proposal(row) + (f" ({', '.join(now)})" if now else ""),
                base_qty=None,
            )
        ]
    pause = PolicyActionLine(action="PAUSE_BUYING", text_vi="Tạm dừng nhập mới", base_qty=None)
    if row.near_expiry_units and row.earliest_expiry:
        clear = PolicyActionLine(
            action="CLEAR_STOCK",
            text_vi=(
                f"Ưu tiên xả tồn / điều chuyển {num(row.near_expiry_units)} {unit} cận hạn "
                f"trước ngày {row.earliest_expiry:%d/%m}"
            ),
            base_qty=row.near_expiry_units,
        )
    else:
        clear = PolicyActionLine(
            action="CLEAR_STOCK",
            text_vi=f"Điều chuyển hoặc xả bớt {num(row.excess_units)} {unit} đang dư",
            base_qty=row.excess_units,
        )
    return "Xả tồn", [pause, clear]


def _proposal(row: PolicyRow) -> str:
    """The decision in one sentence."""
    unit, place, line = row.unit, row.location_name, row.line
    if row.kind == "RESTOCK":
        plan = row.fulfillment_plan
        parts: list[str] = []
        if line is not None and line.eligibility_status in ACTIONABLE:
            moved = int(line.system_suggested_transfer_base_qty or 0)
            bought = int(line.system_suggested_buy_purchase_qty or 0)
            if moved > 0:
                parts.append(f"điều chuyển ngay {num(moved)} {unit} từ {line.donor_location_name} về {place}")
            if bought > 0:
                base = int(line.system_suggested_buy_base_qty or 0)
                same = int(line.unit_conversion_factor or 1) == 1
                quantity = f"{num(base)} {unit}" if same else f"{num(bought)} {line.purchase_unit} ({num(base)} {unit})"
                parts.append(f"đặt nhập {quantity} từ {line.supplier_name}")
        if not parts and plan is not None:
            if plan.mode == "TRANSFER_FROM_CENTRAL" and plan.transfer_qty > 0:
                parts.append(
                    f"điều chuyển ngay {num(plan.transfer_qty, 0)} {unit} "
                    f"từ {plan.central_location_name or 'Kho tổng'} về {place}"
                )
            elif plan.mode == "TRANSFER_FROM_PEER_STORE" and plan.peer_transfer_qty > 0:
                parts.append(
                    f"luân chuyển chéo {num(plan.peer_transfer_qty, 0)} {unit} "
                    f"từ {plan.peer_location_name or 'cơ sở đang dư'} về {place}"
                )
            elif plan.mode == "HYBRID_TRANSFER_AND_BUY":
                if plan.central_transfer_qty > 0:
                    parts.append(
                        f"điều chuyển {num(plan.central_transfer_qty, 0)} {unit} "
                        f"từ {plan.central_location_name or 'Kho tổng'}"
                    )
                if plan.peer_transfer_qty > 0:
                    parts.append(
                        f"luân chuyển {num(plan.peer_transfer_qty, 0)} {unit} "
                        f"từ {plan.peer_location_name or 'cơ sở dư'}"
                    )
                if plan.buy_qty > 0:
                    parts.append(
                        f"nhập thêm {num(plan.buy_qty, 0)} {unit} từ {plan.supplier_name or 'nhà cung cấp'}"
                    )
            elif plan.mode == "BUY_FROM_SUPPLIER" and plan.buy_qty > 0:
                parts.append(
                    f"đặt nhập {num(plan.buy_qty, 0)} {unit} từ {plan.supplier_name or 'nhà cung cấp'} về {place}"
                )
        if not parts:
            parts.append(
                f"bổ sung khoảng {num(row.reference_units)} {unit} cho {place}"
                if row.reference_units
                else f"theo dõi hàng đang về {place}"
            )
        text = " và ".join(parts)
        return text[0].upper() + text[1:]
    if row.kind == "RAISE_MIN_STOCK":
        target = int(row.suggested_minimum or 0)
        if target <= row.minimum_stock:
            return f"Ưu tiên giữ hàng cho {place}, chưa cần nhập thêm"
        return f"Nâng mức tồn tối thiểu tại {place} lên {num(target)} {unit}"
    if row.kind == "REVIEW_PRICE":
        if not row.suggested_price:
            return f"Rà soát giá bán tại {place}"
        floor = money(row.suggested_price)
        if row.list_price and row.suggested_price <= row.list_price:
            return f"Bớt giảm giá: bán từ {floor} trở lên tại {place} để giữ biên lãi {num(TARGET_MARGIN_PCT)}%"
        return f"Nâng giá bán lên {floor} tại {place} để đạt biên lãi {num(TARGET_MARGIN_PCT)}%"
    offer = f", ưu đãi đến {row.discount_pct}% mà không lỗ vốn" if row.discount_pct else ""
    if row.near_expiry_units and row.earliest_expiry:
        return f"Xả {num(row.near_expiry_units)} {unit} cận hạn trước ngày {row.earliest_expiry:%d/%m}{offer}; tạm dừng nhập mới"
    return f"Xả bớt hoặc luân chuyển {num(row.excess_units)} {unit} đang dư{offer}; tạm dừng nhập mới"


def conflicts_of(row: PolicyRow) -> list[PolicyConflict]:
    """Reasons to think twice before bringing more of this item in."""
    if row.kind not in ("RESTOCK", "RAISE_MIN_STOCK"):
        return []
    found: list[PolicyConflict] = []
    if row.is_near_expiry_heavy and row.earliest_expiry:
        found.append(
            PolicyConflict(
                code="NEAR_EXPIRY",
                message_vi=(
                    f"Còn {num(row.near_expiry_units)} {row.unit} cận hạn (lô sớm nhất {row.earliest_expiry:%d/%m/%Y}). "
                    "Nên bán hết lô cũ trước khi nhập thêm."
                ),
            )
        )
    if row.margin_pct is not None and row.margin_pct < 0:
        found.append(
            PolicyConflict(
                code="SELLING_AT_LOSS",
                message_vi=f"Mặt hàng đang bán dưới giá vốn (biên gộp {num(row.margin_pct)}%). Nên rà soát giá trước.",
            )
        )
    return found


def build_card(
    row: PolicyRow,
    data: PolicyData,
    *,
    documents: list[PolicyDocument],
    proposal: DecisionProposal | None,
    image_url: str | None = None,
    recent_daily_units: list[int] | None = None,
) -> PolicyCard:
    title, actions = _actions(row, data)
    docs = list(documents) if row.kind == "RESTOCK" else []
    if proposal is not None:
        docs.append(proposal_document(proposal))
    state: PolicyCardState = "READY"
    note: str | None = None
    setup: tuple[str, str] | None = None
    actionable = row.line is not None and row.line.eligibility_status in ACTIONABLE
    waiting_plan = any(doc.kind == "PLAN" for doc in docs)
    if row.kind == "RESTOCK":
        plan = row.fulfillment_plan
        is_transfer_covered = (
            plan is not None
            and plan.mode in ("TRANSFER_FROM_CENTRAL", "TRANSFER_FROM_PEER_STORE")
            and plan.transfer_qty > 0
        )
        if is_under_way(row, docs):
            state = "DOCUMENT_OPEN"
            note = "Đề xuất đang chờ phê duyệt." if waiting_plan else "Đã có phiếu cho phần thiếu này."
        elif not actionable and not is_transfer_covered:
            state = "NEEDS_SETUP"
        if row.reference_units and state != "DOCUMENT_OPEN":
            if is_transfer_covered:
                note = None
                setup = None
            elif row.line is None or row.line.supplier_term_id is None:
                note = REFERENCE_SHORTFALL_NOTE_VI
                query: dict[str, Any] = {"product_id": row.product_id}
                setup = ("/purchasing?" + urlencode({"tab": "suppliers", **query}), "Cấu hình điều khoản NCC")
            else:
                note = None
                setup = None
    elif proposal is not None:
        state = "DOCUMENT_OPEN"
        note = "Đã có quyết định cho mặt hàng này."
    if row.kind == "RESTOCK" and state == "DOCUMENT_OPEN" and not actions:
        actions = [
            PolicyActionLine(
                action="PRIORITIZE_STOCK",
                text_vi=f"Theo dõi {num(row.inbound + row.open_drafts)} {row.unit} đang về hoặc trên phiếu nháp",
                base_qty=row.inbound + row.open_drafts,
            )
        ]
    if row.kind == "RESTOCK" and state == "NEEDS_SETUP" and not actions:
        actions = [PolicyActionLine(action="PRIORITIZE_STOCK", text_vi="Kiểm tra hàng đang về cho cơ sở này")]
    return PolicyCard(
        card_id=f"{row.kind}:{row.location_id or 'all'}:{row.product_id}",
        kind=row.kind,
        lane=row.lane,
        groups=row.groups,
        severity=row.severity,
        badge_vi=_badge(row),
        proposal_vi=_proposal(row),
        image_url=image_url,
        product_id=row.product_id,
        product_public_id=row.product_public_id,
        product_code=row.product_code,
        product_name=row.product_name,
        category=row.category,
        unit=row.unit,
        location_id=row.location_id,
        location_name=row.location_name,
        headline_vi=_headline(row, horizon=data.horizon_days),
        sellable_units=row.sellable,
        inbound_units=row.inbound,
        open_draft_units=row.open_drafts,
        daily_units=row.daily_units,
        daily_basis=row.daily_basis,
        horizon_days=data.horizon_days,
        demand_in_horizon_units=row.demand_in_horizon,
        days_of_cover=row.days_of_cover,
        near_expiry_units=row.near_expiry_units,
        earliest_expiry_date=row.earliest_expiry,
        minimum_stock_units=row.minimum_stock,
        excess_units=row.excess_units,
        central_units=row.central_units,
        central_location_id=data.central_location_id if row.central_units is not None else None,
        central_name=data.central_name if row.central_units is not None else None,
        fulfillment_plan=row.fulfillment_plan,
        financial_impact_vnd=row.financial_impact_vnd if data.cost_visible else None,
        financial_impact_label_vi=row.financial_impact_label_vi if data.cost_visible else None,
        capital_saved_vnd=row.capital_saved_vnd if data.cost_visible else None,
        online_waiting_customers=row.online_waiting_customers,
        unit_cost_vnd=row.unit_cost_vnd if data.cost_visible else None,
        growth_pct=row.growth_pct,
        recent_daily_units=recent_daily_units or [],
        surge=(
            PolicySurge(
                window_days=data.horizon_days,
                current_units=row.sales.current_units,
                previous_units=row.sales.previous_units,
                current_orders=row.sales.current_orders,
                previous_orders=row.sales.previous_orders,
                growth_pct=row.surge_pct,
            )
            if "SURGE" in row.groups
            else None
        ),
        gross_margin_pct=row.margin_pct if data.cost_visible else None,
        average_price_vnd=round(row.average_price) if row.average_price is not None else None,
        list_price_vnd=round(row.list_price) if row.list_price is not None else None,
        suggested_price_vnd=row.suggested_price if data.cost_visible else None,
        suggested_discount_pct=row.discount_pct if data.cost_visible else None,
        policy_title_vi=title,
        actions=actions,
        conflicts=conflicts_of(row),
        state=state,
        state_note_vi=note,
        setup_href=setup[0] if setup else None,
        setup_label_vi=setup[1] if setup else None,
        documents=docs,
    )
