"""Turns an approval (a decision, a replenishment plan, a store request) into the directive its stores receive.

Each function writes inside the approval's own transaction, so a decision and its directive are saved together or not at
all. Purchase cost is never copied into a directive.
"""

from __future__ import annotations

from collections import defaultdict
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.models import StockTransfer
from app.modules.messaging.directive_schemas import DirectiveDocument, DirectiveFact, DirectivePriority
from app.modules.messaging.directives import DirectiveDraft, issue_directive_in_tx
from app.modules.organization.branch_ops_models import BranchOperationalRequest
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product
from app.modules.purchasing.models import PurchaseOrder, Supplier
from app.modules.recommendations.models import DecisionProposal
from app.modules.replenishment.models import ReplenishmentPlan, ReplenishmentPlanLine

MAX_LINES = 6
REQUEST_LABEL_VI = {
    "REPLENISHMENT_REQUEST": "Đề xuất nhập hàng",
    "STOCK_TRANSFER_REQUEST": "Đề xuất điều chuyển hàng",
    "LOCAL_PRICE_CHANGE": "Đề xuất đổi giá bán tại cơ sở",
    "STAFF_ACCOUNT_REQUEST": "Đề xuất tài khoản nhân viên",
    "EXPIRY_DAMAGE_HANDLING": "Đề xuất xử lý hàng cận hạn, hư hỏng",
}


def _units(value: int) -> str:
    return f"{value:,}".replace(",", ".")


def _price(value: object) -> str:
    return _units(int(round(float(str(value))))) + " ₫"


def _priority(urgent: bool) -> DirectivePriority:
    return "URGENT" if urgent else "IMPORTANT"


def issue_for_plan(session: Session, *, ns: str, actor: AuthUserPublic, plan: ReplenishmentPlan) -> None:
    """One directive per receiving store, holding only the lines of that store."""
    by_store: dict[int, list[ReplenishmentPlanLine]] = defaultdict(list)
    for line in session.scalars(
        select(ReplenishmentPlanLine)
        .where(ReplenishmentPlanLine.plan_id == plan.id)
        .order_by(ReplenishmentPlanLine.priority_score.desc(), ReplenishmentPlanLine.id)
    ):
        if any(_line_quantities(line)):
            by_store[int(line.destination_location_id)].append(line)
    for store_id, lines in by_store.items():
        facts: list[DirectiveFact] = []
        transfers: dict[int, None] = {}
        orders: dict[int, None] = {}
        moved_total = bought_total = 0
        for line in lines:
            moved, bought = _line_quantities(line)
            factor = int(line.unit_conversion_factor_snapshot or 1)
            unit = line.base_unit_snapshot
            moved_total += moved
            bought_total += bought * factor
            if line.generated_transfer_id is not None:
                transfers[int(line.generated_transfer_id)] = None
            if line.generated_po_id is not None:
                orders[int(line.generated_po_id)] = None
            if len(facts) >= MAX_LINES:
                continue
            steps = []
            if moved:
                donor = session.get(OrgLocation, line.donor_location_id) if line.donor_location_id else None
                steps.append(f"điều chuyển {_units(moved)} {unit}" + (f" từ {donor.location_name}" if donor else ""))
            if bought:
                supplier = session.get(Supplier, line.supplier_id) if line.supplier_id else None
                pack = f" (= {_units(bought * factor)} {unit})" if factor > 1 else ""
                steps.append(
                    f"nhập {_units(bought)} {line.purchase_unit_snapshot or unit}{pack}"
                    + (f" từ {supplier.supplier_name}" if supplier else "")
                )
            action = " · ".join(steps)[:300]
            if len(lines) == 1:
                facts = [
                    DirectiveFact(label="Mặt hàng", value=line.product_name_snapshot[:300]),
                    DirectiveFact(label="Hành động", value=action[0].upper() + action[1:]),
                ]
            else:
                facts.append(DirectiveFact(label=line.product_name_snapshot[:300], value=action))
        if len(lines) > MAX_LINES:
            facts.append(DirectiveFact(label="Các mặt hàng khác", value=f"{len(lines) - MAX_LINES} mặt hàng trong phiếu"))
        documents = [
            DirectiveDocument(kind="TRANSFER", code=t.transfer_code, href=f"/inventory?tab=transfers&transfer={t.public_id}")
            for t in session.scalars(select(StockTransfer).where(StockTransfer.id.in_(list(transfers))))
        ] + [
            DirectiveDocument(kind="PURCHASE_ORDER", code=o.po_code, href=f"/purchasing?tab=orders&poId={o.public_id}")
            for o in session.scalars(select(PurchaseOrder).where(PurchaseOrder.id.in_(list(orders))))
        ]
        if not documents:
            documents = [
                DirectiveDocument(kind="PLAN", code=plan.plan_code, href=f"/replenishment?tab=plans&plan_id={plan.public_id}")
            ]
        what = lines[0].product_name_snapshot if len(lines) == 1 else f"{len(lines)} mặt hàng"
        verb = "Điều chuyển và nhập thêm" if moved_total and bought_total else "Điều chuyển" if moved_total else "Nhập thêm"
        todo = []
        if moved_total:
            todo.append("chuẩn bị nhận hàng, kiểm đếm rồi ghi nhận phiếu chuyển")
        if bought_total:
            todo.append("theo dõi đơn mua và nhập kho khi nhà cung cấp giao")
        issue_directive_in_tx(
            session,
            ns=ns,
            actor=actor,
            draft=DirectiveDraft(
                category="STOCK",
                priority=_priority(any(line.priority_tier == "P1_CRITICAL" for line in lines)),
                title=f"{verb} {what}",
                body_text="Việc cần làm: " + "; ".join(todo) + "."
                + (f"\nGhi chú khi duyệt: {plan.decision_reason}" if plan.decision_reason else ""),
                key_metric=f"{_units(moved_total + bought_total)} đơn vị cho {len(lines)} mặt hàng" if len(lines) > 1 else None,
                location_ids=[store_id],
                facts=facts,
                documents=documents,
                source_type="REPLENISHMENT_PLAN",
                source_key=f"plan:{plan.public_id}:{store_id}",
            ),
        )


def _line_quantities(line: ReplenishmentPlanLine) -> tuple[int, int]:
    """(units moved, purchase units bought), as the approver left them."""
    if line.eligibility_status == "ABSTAINED_MISSING_INPUTS":
        return 0, 0
    moved = line.manager_transfer_base_qty
    bought = line.manager_buy_purchase_qty
    return (
        int(moved if moved is not None else line.system_suggested_transfer_base_qty or 0),
        int(bought if bought is not None else line.system_suggested_buy_purchase_qty or 0),
    )


def issue_for_proposal(
    session: Session,
    *,
    ns: str,
    actor: AuthUserPublic,
    proposal: DecisionProposal,
    steps_vi: list[str],
    urgent: bool,
) -> None:
    store_id = (
        session.scalar(
            select(OrgLocation.id).where(
                OrgLocation.source_namespace == ns, OrgLocation.public_id == proposal.location_public_id
            )
        )
        if proposal.location_public_id
        else None
    )
    facts = []
    if proposal.external_product_id:
        name = session.scalar(
            select(Product.product_name).where(
                Product.source_namespace == ns, Product.external_product_id == proposal.external_product_id
            )
        )
        if name:
            facts.append(DirectiveFact(label="Mặt hàng", value=name[:300]))
    if steps_vi:
        facts.append(DirectiveFact(label="Hành động", value=" · ".join(steps_vi)[:300]))
    if proposal.due_date:
        facts.append(DirectiveFact(label="Hoàn thành trước", value=f"{proposal.due_date:%d/%m/%Y}"))
    issue_directive_in_tx(
        session,
        ns=ns,
        actor=actor,
        draft=DirectiveDraft(
            category={"PRICE_ADJUSTMENT": "PRICE_PROMO", "ASSORTMENT_FOCUS": "STOCK", "STOCK_REPLENISHMENT_ADVISORY": "STOCK"}.get(
                proposal.proposal_type, "REVENUE_OPS"
            ),  # type: ignore[arg-type]
            priority=_priority(urgent),
            title=proposal.title,
            body_text=proposal.summary or "Thực hiện theo quyết định đã phê duyệt.",
            location_ids=[int(store_id)] if store_id is not None else None,
            facts=facts,
            documents=[
                DirectiveDocument(
                    kind="PROPOSAL",
                    code=proposal.proposal_code,
                    href=f"/decisions?tab=proposals&proposal_id={proposal.public_id}",
                )
            ],
            source_type="DECISION",
            source_key=f"proposal:{proposal.public_id}",
        ),
    )


def issue_for_branch_request(session: Session, *, ns: str, actor: AuthUserPublic, request: BranchOperationalRequest) -> None:
    payload = json.loads(request.payload_json) if request.payload_json else {}
    facts = [DirectiveFact(label="Đề xuất", value=REQUEST_LABEL_VI.get(request.request_type, "Đề xuất của cơ sở"))]
    if payload.get("product_name"):
        facts.append(DirectiveFact(label="Mặt hàng", value=str(payload["product_name"])[:300]))
    if payload.get("requested_quantity"):
        facts.append(DirectiveFact(label="Số lượng duyệt", value=f"{_units(int(payload['requested_quantity']))} đơn vị"))
    if request.request_type == "LOCAL_PRICE_CHANGE" and payload.get("proposed_selling_price"):
        facts.append(DirectiveFact(label="Giá bán mới", value=_price(payload["proposed_selling_price"])))
    done = request.execution_status == "COMPLETED"
    issue_directive_in_tx(
        session,
        ns=ns,
        actor=actor,
        draft=DirectiveDraft(
            category={"LOCAL_PRICE_CHANGE": "PRICE_PROMO", "STAFF_ACCOUNT_REQUEST": "REVENUE_OPS"}.get(
                request.request_type, "STOCK"
            ),  # type: ignore[arg-type]
            priority="IMPORTANT",
            title=f"Đã duyệt: {request.title}",
            body_text=(
                "Giá mới đã áp dụng cho cơ sở theo thời gian hiệu lực."
                if done
                else "Cơ sở lập chứng từ thực hiện và cập nhật kết quả khi hoàn tất."
            )
            + (f"\nGhi chú khi duyệt: {request.decision_note}" if request.decision_note else ""),
            location_ids=[int(request.location_id)],
            facts=facts,
            documents=[
                DirectiveDocument(
                    kind="BRANCH_REQUEST",
                    code=request.public_id,
                    href=f"/ops?tab=requests&request_id={request.public_id}",
                )
            ],
            source_type="BRANCH_REQUEST",
            source_key=f"request:{request.public_id}",
        ),
    )
