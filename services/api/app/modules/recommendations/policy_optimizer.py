"""Smart Budget-Constrained Batch Optimizer & 1-Click Batch Execution (Pillar 3).

Partitions actionable decisions into:
  1. Zero-Cost Actions (0 ₫ cash): Central/Peer Transfers, Loss/Thin-Margin Price Fixes, Urgent Near-Expiry Clearances,
     and Peak Min-Stock Raises.
  2. Cash-Consuming Purchases (BUY_SUPPLIER): Ranked by urgency-weighted gross-profit-per-VND-spent and packed under
     strict `sum(buy_cost) <= budget_vnd`.

Batch execution runs real operational writes grouped cleanly by (source, destination) for transfers and
(destination, supplier) for quick receipts with immediate SupplierPaymentDisbursement cash deduction.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
import hashlib

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError, RolePermissionDeniedError
from app.db.session import session_scope
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.lot_schemas import ReceivedLotLine
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.schemas import QuickExecuteTransferLineInput, QuickExecuteTransferRequest
from app.modules.inventory.service import quick_execute_transfer
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.products.models import Product
from app.modules.products.profitability import user_can_view_cost
from app.modules.purchasing.cashflow_service import (
    create_quick_receipt,
    get_purchasing_cashflow_summary,
)
from app.modules.purchasing.schemas import CreateQuickReceiptRequest, QuickReceiptLineInput
from app.modules.realtime.pulse_engine import emit_realtime_pulse
from app.modules.recommendations.policy_actions import decide_policy
from app.modules.recommendations.policy_board import under_way_ids
from app.modules.recommendations.policy_rows import load_policy_data
from app.modules.recommendations.policy_schemas import (
    ExecuteBatchItemInput,
    ExecuteBatchRequest,
    ExecuteBatchResponse,
    ExecuteBatchResultItem,
    OptimizeBatchItem,
    OptimizeBatchRequest,
    OptimizeBatchResponse,
    PolicyDecisionRequest,
)
from app.modules.sales.profiles import resolve_sales_source_profile

_URGENCY_WEIGHT = {"CRITICAL": 3.0, "WARNING": 1.8, "INFO": 1.0}


def _short_idem(parent_key: str, suffix: str) -> str:
    digest = hashlib.sha256(f"{parent_key}:{suffix}".encode("utf-8")).hexdigest()[:24]
    return f"optb_{digest}"


def _fmt_vnd(val: int) -> str:
    return f"{val:,} ₫".replace(",", ".")


def optimize_policy_batch(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: OptimizeBatchRequest,
) -> OptimizeBatchResponse:
    """Solve multi-objective capital-optimal basket under `budget_vnd`."""
    data = load_policy_data(
        session,
        settings=settings,
        current_user=current_user,
        location_id=payload.location_id,
        horizon_days=payload.horizon_days,
        service_level=payload.service_level,
    )
    cost_visible = data.cost_visible
    available_cashflow: int | None = None
    if cost_visible:
        try:
            cf = get_purchasing_cashflow_summary(
                session,
                settings=settings,
                current_user=current_user,
                preset="30d",
                location_id=payload.location_id,
            )
            available_cashflow = int(round(float(Decimal(str(cf.net_operating_cashflow_vnd)))))
        except Exception:
            available_cashflow = None

    in_flight = under_way_ids(session, ns=data.source_namespace, rows=data.all_rows)
    active_rows = [row for row in data.rows if not row.is_minor and id(row) not in in_flight]

    zero_cost_items: list[OptimizeBatchItem] = []
    buy_candidates: list[OptimizeBatchItem] = []

    for row in active_rows:
        if not row.location_id:
            continue
        sell_price = round(float(row.list_price or 0))
        unit_cost = int(row.unit_cost_vnd or 0) if cost_visible else 0

        if row.kind == "RESTOCK" and row.fulfillment_plan is not None:
            plan = row.fulfillment_plan
            # 1a. Zero-cost leg from Central Warehouse
            if payload.include_zero_cost_actions and plan.central_transfer_qty > 0 and plan.central_location_id:
                saved = plan.central_transfer_qty * unit_cost if cost_visible else 0
                rev = round(plan.central_transfer_qty * sell_price)
                zero_cost_items.append(
                    OptimizeBatchItem(
                        item_key=f"TC:{row.location_id}:{row.product_id}",
                        action_type="TRANSFER_CENTRAL",
                        kind="RESTOCK",
                        selected=True,
                        product_id=row.product_id,
                        product_public_id=row.product_public_id,
                        product_code=row.product_code,
                        product_name=row.product_name,
                        unit=row.unit,
                        location_id=row.location_id,
                        location_name=row.location_name,
                        source_location_id=plan.central_location_id,
                        source_location_name=plan.central_location_name or "Kho tổng",
                        quantity=plan.central_transfer_qty,
                        max_available_qty=plan.central_available_before,
                        unit_cost_vnd=unit_cost if cost_visible else None,
                        estimated_cash_out_vnd=0,
                        capital_saved_vnd=saved,
                        protected_revenue_vnd=rev,
                        priority_score=round(_URGENCY_WEIGHT[row.severity] * 100.0, 2),
                        severity=row.severity,
                        reason_vi=(
                            f"Rút {plan.central_transfer_qty} {row.unit} từ {plan.central_location_name or 'Kho tổng'} "
                            f"(Chi mua mới 0 ₫)"
                        ),
                    )
                )

            # 1b. Zero-cost leg from Surplus Peer Store
            if payload.include_zero_cost_actions and plan.peer_transfer_qty > 0 and plan.peer_location_id:
                saved = plan.peer_transfer_qty * unit_cost if cost_visible else 0
                rev = round(plan.peer_transfer_qty * sell_price)
                zero_cost_items.append(
                    OptimizeBatchItem(
                        item_key=f"TP:{row.location_id}:{row.product_id}",
                        action_type="TRANSFER_PEER",
                        kind="RESTOCK",
                        selected=True,
                        product_id=row.product_id,
                        product_public_id=row.product_public_id,
                        product_code=row.product_code,
                        product_name=row.product_name,
                        unit=row.unit,
                        location_id=row.location_id,
                        location_name=row.location_name,
                        source_location_id=plan.peer_location_id,
                        source_location_name=plan.peer_location_name or "Cơ sở dư",
                        quantity=plan.peer_transfer_qty,
                        max_available_qty=plan.peer_surplus_before,
                        unit_cost_vnd=unit_cost if cost_visible else None,
                        estimated_cash_out_vnd=0,
                        capital_saved_vnd=saved,
                        protected_revenue_vnd=rev,
                        priority_score=round(_URGENCY_WEIGHT[row.severity] * 95.0, 2),
                        severity=row.severity,
                        reason_vi=(
                            f"Luân chuyển chéo {plan.peer_transfer_qty} {row.unit} từ {plan.peer_location_name} "
                            f"(đang dư {plan.peer_surplus_before} · 0 ₫)"
                        ),
                    )
                )

            # 2. Cash-consuming leg from Supplier
            if plan.buy_qty > 0 and cost_visible:
                effective_unit_cost = int(plan.unit_cost_vnd or unit_cost or 0)
                est_cost = (
                    int(plan.estimated_buy_cost_vnd)
                    if plan.estimated_buy_cost_vnd is not None
                    else plan.buy_qty * effective_unit_cost
                )
                if est_cost > 0:
                    unit_gp = max(sell_price - effective_unit_cost, round(sell_price * 0.15), 1000)
                    protected_gp = plan.buy_qty * unit_gp
                    urgency = _URGENCY_WEIGHT[row.severity] + (0.6 if row.online_waiting_customers > 0 else 0.0)
                    score = round((urgency * protected_gp) / max(est_cost, 1), 4)
                    rev = round(plan.buy_qty * sell_price)
                    buy_candidates.append(
                        OptimizeBatchItem(
                            item_key=f"BUY:{row.location_id}:{row.product_id}",
                            action_type="BUY_SUPPLIER",
                            kind="RESTOCK",
                            selected=False,
                            product_id=row.product_id,
                            product_public_id=row.product_public_id,
                            product_code=row.product_code,
                            product_name=row.product_name,
                            unit=row.unit,
                            location_id=row.location_id,
                            location_name=row.location_name,
                            supplier_id=plan.supplier_id,
                            supplier_name=plan.supplier_name or "Nhà cung cấp",
                            quantity=plan.buy_qty,
                            unit_cost_vnd=effective_unit_cost,
                            estimated_cash_out_vnd=est_cost,
                            capital_saved_vnd=0,
                            protected_revenue_vnd=rev,
                            priority_score=score,
                            severity=row.severity,
                            reason_vi=(
                                f"Nhập {plan.buy_qty} {row.unit} từ {plan.supplier_name or 'NCC'} · "
                                f"Chi {_fmt_vnd(est_cost)} · Bảo vệ ~{_fmt_vnd(rev)} doanh thu"
                            ),
                        )
                    )

        elif payload.include_zero_cost_actions and row.kind == "REVIEW_PRICE" and cost_visible and row.suggested_price:
            zero_cost_items.append(
                OptimizeBatchItem(
                    item_key=f"PRC:{row.location_id}:{row.product_id}",
                    action_type="REVIEW_PRICE",
                    kind="REVIEW_PRICE",
                    selected=True,
                    product_id=row.product_id,
                    product_public_id=row.product_public_id,
                    product_code=row.product_code,
                    product_name=row.product_name,
                    unit=row.unit,
                    location_id=row.location_id,
                    location_name=row.location_name,
                    quantity=0,
                    unit_cost_vnd=unit_cost if cost_visible else None,
                    estimated_cash_out_vnd=0,
                    capital_saved_vnd=0,
                    protected_revenue_vnd=int(row.financial_impact_vnd or 0),
                    suggested_price_vnd=int(row.suggested_price),
                    priority_score=90.0 if (row.margin_pct or 0) < 0 else 60.0,
                    severity=row.severity,
                    reason_vi=f"Chỉnh giá lên {_fmt_vnd(int(row.suggested_price))} để chặn bán lỗ / giữ biên ≥ 15%",
                )
            )
        elif payload.include_zero_cost_actions and row.kind == "CLEAR_STOCK" and row.near_expiry_units > 0:
            disc = int(row.discount_pct or 20)
            zero_cost_items.append(
                OptimizeBatchItem(
                    item_key=f"CLR:{row.location_id}:{row.product_id}",
                    action_type="CLEAR_STOCK",
                    kind="CLEAR_STOCK",
                    selected=True,
                    product_id=row.product_id,
                    product_public_id=row.product_public_id,
                    product_code=row.product_code,
                    product_name=row.product_name,
                    unit=row.unit,
                    location_id=row.location_id,
                    location_name=row.location_name,
                    quantity=row.near_expiry_units,
                    estimated_cash_out_vnd=0,
                    capital_saved_vnd=0,
                    protected_revenue_vnd=int(row.financial_impact_vnd or 0),
                    suggested_discount_pct=disc,
                    priority_score=85.0,
                    severity=row.severity,
                    reason_vi=f"Mở xả lô cận hạn {row.near_expiry_units} {row.unit} (-{disc}%) lên trang bán hàng",
                )
            )
        elif (
            payload.include_zero_cost_actions
            and row.kind == "RAISE_MIN_STOCK"
            and row.suggested_minimum
            and row.suggested_minimum > row.minimum_stock
        ):
            zero_cost_items.append(
                OptimizeBatchItem(
                    item_key=f"MIN:{row.location_id}:{row.product_id}",
                    action_type="RAISE_MIN_STOCK",
                    kind="RAISE_MIN_STOCK",
                    selected=True,
                    product_id=row.product_id,
                    product_public_id=row.product_public_id,
                    product_code=row.product_code,
                    product_name=row.product_name,
                    unit=row.unit,
                    location_id=row.location_id,
                    location_name=row.location_name,
                    quantity=int(row.suggested_minimum),
                    estimated_cash_out_vnd=0,
                    capital_saved_vnd=0,
                    protected_revenue_vnd=int(row.financial_impact_vnd or 0),
                    suggested_reorder_level=int(row.suggested_minimum),
                    priority_score=70.0,
                    severity=row.severity,
                    reason_vi=f"Nâng định mức tồn tối thiểu lên {row.suggested_minimum} {row.unit}",
                )
            )

    # Sort buy candidates by capital efficiency descending (urgency * protected GP / cash cost)
    buy_candidates.sort(
        key=lambda item: (
            -item.priority_score,
            item.severity != "CRITICAL",
            item.estimated_cash_out_vnd,
            item.product_name.casefold(),
        )
    )

    selected_buy: list[OptimizeBatchItem] = []
    deferred_buy: list[OptimizeBatchItem] = []
    spent = 0
    budget = int(payload.budget_vnd)
    for item in buy_candidates:
        if spent + item.estimated_cash_out_vnd <= budget:
            selected_buy.append(item.model_copy(update={"selected": True}))
            spent += item.estimated_cash_out_vnd
        else:
            deferred_buy.append(item.model_copy(update={"selected": False}))

    # Deduplicate REVIEW_PRICE across stores by product_id (base price is chain-wide)
    dedup_zero: list[OptimizeBatchItem] = []
    seen_price_pids: set[str] = set()
    for it in zero_cost_items:
        if it.action_type == "REVIEW_PRICE":
            if it.product_id in seen_price_pids:
                continue
            seen_price_pids.add(it.product_id)
        dedup_zero.append(it)

    total_capital_saved = sum(it.capital_saved_vnd for it in dedup_zero)
    total_protected_rev = sum(it.protected_revenue_vnd for it in dedup_zero) + sum(
        it.protected_revenue_vnd for it in selected_buy
    )

    return OptimizeBatchResponse(
        budget_vnd=budget,
        available_cashflow_vnd=available_cashflow,
        cost_visible=cost_visible,
        zero_cost_items=dedup_zero,
        selected_buy_items=selected_buy,
        deferred_buy_items=deferred_buy,
        total_buy_cost_vnd=spent,
        remaining_budget_vnd=max(0, budget - spent),
        total_capital_saved_vnd=total_capital_saved,
        total_protected_revenue_vnd=total_protected_rev,
        zero_cost_count=len(dedup_zero),
        selected_buy_count=len(selected_buy),
        deferred_buy_count=len(deferred_buy),
    )


def execute_policy_batch(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ExecuteBatchRequest,
) -> ExecuteBatchResponse:
    """Execute user-approved batch items atomically per group (Transfers 0₫, Receipts -VND, Price/Clearance/MinStock)."""
    has_buy = any(i.action_type == "BUY_SUPPLIER" and i.quantity > 0 for i in payload.items)
    has_price = any(i.action_type == "REVIEW_PRICE" for i in payload.items)
    has_clearance = any(i.action_type == "CLEAR_STOCK" for i in payload.items)

    if has_buy and not user_can_view_cost(current_user):
        raise RolePermissionDeniedError("Tài khoản cần quyền finance:view_cost để duyệt nhập hàng từ nhà cung cấp.")
    if has_price and not current_user.is_admin and "products:write" not in current_user.permissions:
        raise RolePermissionDeniedError("Tài khoản cần quyền products:write để duyệt cập nhật giá bán.")
    if (
        has_clearance
        and payload.publish_clearances_to_shop
        and not current_user.is_admin
        and "marketing:manage" not in current_user.permissions
    ):
        raise RolePermissionDeniedError("Tài khoản cần quyền marketing:manage để mở ưu đãi xả tồn trên trang bán hàng.")

    ns = resolve_sales_source_profile(settings).source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
        for item in payload.items:
            assert_location_id_permitted(scope, item.location_id)
            if item.action_type in ("TRANSFER_CENTRAL", "TRANSFER_PEER") and item.source_location_id:
                assert_location_id_permitted(scope, item.source_location_id)

    results: list[ExecuteBatchResultItem] = []
    created_transfers: list[str] = []
    created_receipts: list[str] = []
    updated_price_count = 0
    published_clearance_count = 0
    updated_reorder_count = 0
    total_cash_deducted = 0
    total_capital_saved = 0

    # 1. Group Transfers by (source_location_id, destination_location_id)
    transfer_groups: dict[tuple[str, str], list[ExecuteBatchItemInput]] = defaultdict(list)
    buy_groups: dict[tuple[str, str | None], list[ExecuteBatchItemInput]] = defaultdict(list)
    policy_items: list[ExecuteBatchItemInput] = []

    for item in payload.items:
        if item.action_type in ("TRANSFER_CENTRAL", "TRANSFER_PEER"):
            if item.quantity <= 0 or not item.source_location_id:
                results.append(
                    ExecuteBatchResultItem(
                        item_key=item.item_key,
                        action_type=item.action_type,
                        status="SKIPPED",
                        message_vi="Bỏ qua do số lượng bằng 0 hoặc thiếu kho xuất.",
                    )
                )
                continue
            transfer_groups[(item.source_location_id, item.location_id)].append(item)
        elif item.action_type == "BUY_SUPPLIER":
            if item.quantity <= 0:
                results.append(
                    ExecuteBatchResultItem(
                        item_key=item.item_key,
                        action_type=item.action_type,
                        status="SKIPPED",
                        message_vi="Bỏ qua do số lượng nhập bằng 0.",
                    )
                )
                continue
            buy_groups[(item.location_id, item.supplier_id)].append(item)
        else:
            policy_items.append(item)

    today = business_today_vn()

    # Execute Transfer Groups (0 VND)
    for (src_id, dst_id), grp in transfer_groups.items():
        try:
            with session_scope(settings) as session:
                # Aggregate duplicate product lines within same transfer pair
                qty_by_pid: dict[str, int] = defaultdict(int)
                for it in grp:
                    qty_by_pid[it.product_id] += int(it.quantity)
                resp = quick_execute_transfer(
                    session,
                    settings=settings,
                    current_user=current_user,
                    payload=QuickExecuteTransferRequest(
                        source_location_id=src_id,
                        destination_location_id=dst_id,
                        mode="EXECUTE_IMMEDIATELY",
                        note=(payload.note or "Điều chuyển tối ưu vốn từ Bộ tối ưu giỏ quyết định")[:400],
                        idempotency_key=_short_idem(payload.idempotency_key, f"trf:{src_id}:{dst_id}"),
                        lines=[
                            QuickExecuteTransferLineInput(product_id=pid, quantity=qty)
                            for pid, qty in qty_by_pid.items()
                        ],
                    ),
                )
                code = resp.transfer.transfer_code
                created_transfers.append(code)
                for it in grp:
                    saved = int(it.quantity) * int(it.unit_cost_vnd or 0)
                    total_capital_saved += saved
                    results.append(
                        ExecuteBatchResultItem(
                            item_key=it.item_key,
                            action_type=it.action_type,
                            status="EXECUTED",
                            code=code,
                            href=f"/inventory?tab=transfers&transfer={resp.transfer.transfer_id}",
                            message_vi=f"Đã điều chuyển {it.quantity} đơn vị ({code} · 0 ₫).",
                            cash_deducted_vnd=0,
                            capital_saved_vnd=saved,
                        )
                    )
        except Exception as exc:
            msg = exc.message if isinstance(exc, AppServiceError) else str(exc)
            for it in grp:
                results.append(
                    ExecuteBatchResultItem(
                        item_key=it.item_key,
                        action_type=it.action_type,
                        status="FAILED",
                        message_vi=f"Chưa thể điều chuyển: {msg}",
                    )
                )

    # Execute Purchase Groups (Quick Receipt -> immediate cash deduction!)
    for (dst_id, sup_id), grp in buy_groups.items():
        try:
            with session_scope(settings) as session:
                prod_rows = {
                    p.external_product_id: p
                    for p in session.scalars(
                        select(Product).where(
                            Product.source_namespace == ns,
                            Product.external_product_id.in_([it.product_id for it in grp]),
                        )
                    )
                }
                lines: list[QuickReceiptLineInput] = []
                for idx, it in enumerate(grp, start=1):
                    prod = prod_rows.get(it.product_id)
                    u_cost = it.unit_cost_vnd
                    if (u_cost is None or u_cost <= 0) and prod is not None and prod.cost_price:
                        u_cost = round(float(prod.cost_price))
                    if u_cost is None or u_cost <= 0:
                        u_cost = 1000
                    lots: list[ReceivedLotLine] = []
                    if prod is not None and prod.expiry_required:
                        lots.append(
                            ReceivedLotLine(
                                lot_code=f"OPT-{today:%y%m%d}-{idx:02d}",
                                quantity=int(it.quantity),
                                expiry_date=today + timedelta(days=180),
                                expiry_date_type="EXPIRY",
                            )
                        )
                    lines.append(
                        QuickReceiptLineInput(
                            product_id=it.product_id,
                            quantity=int(it.quantity),
                            unit_cost_vnd=int(u_cost),
                            confirm_cost_above_selling_price=True,
                            lots=lots,
                        )
                    )
                resp = create_quick_receipt(
                    session,
                    settings=settings,
                    current_user=current_user,
                    payload=CreateQuickReceiptRequest(
                        destination_location_id=dst_id,
                        supplier_id=sup_id,
                        settlement_mode=payload.payment_mode,
                        payment_method="BANK_TRANSFER",
                        note=(payload.note or "Nhập hàng tối ưu ngân sách từ /decisions")[:400],
                        idempotency_key=_short_idem(payload.idempotency_key, f"grn:{dst_id}:{sup_id or 'auto'}"),
                        lines=lines,
                    ),
                )
                code = resp.receipt.receipt_code
                created_receipts.append(code)
                disb_amt = (
                    int(round(float(Decimal(str(resp.disbursement.amount_vnd)))))
                    if resp.disbursement is not None
                    else 0
                )
                total_cash_deducted += disb_amt
                for it in grp:
                    line_cost = int(it.quantity) * int(it.unit_cost_vnd or 0)
                    results.append(
                        ExecuteBatchResultItem(
                            item_key=it.item_key,
                            action_type=it.action_type,
                            status="EXECUTED",
                            code=code,
                            href=f"/purchasing?receiptId={resp.receipt.receipt_id}",
                            message_vi=f"Đã nhập {it.quantity} đơn vị ({code}).",
                            cash_deducted_vnd=line_cost if payload.payment_mode == "PAY_FULL" else 0,
                        )
                    )
        except Exception as exc:
            msg = exc.message if isinstance(exc, AppServiceError) else str(exc)
            for it in grp:
                results.append(
                    ExecuteBatchResultItem(
                        item_key=it.item_key,
                        action_type=it.action_type,
                        status="FAILED",
                        message_vi=f"Chưa thể nhập hàng: {msg}",
                    )
                )

    # Execute Price / Clearance / Min-Stock Policies
    for idx, it in enumerate(policy_items, start=1):
        try:
            res = decide_policy(
                settings,
                current_user,
                PolicyDecisionRequest(
                    kind=it.kind,
                    product_id=it.product_id,
                    location_id=it.location_id,
                    horizon_days=payload.horizon_days,
                    service_level=payload.service_level,
                    new_selling_price_vnd=it.new_selling_price_vnd,
                    discount_pct=it.discount_pct,
                    publish_to_shop=payload.publish_clearances_to_shop,
                    notify_branch_managers=payload.notify_branch_managers,
                    new_reorder_level=it.new_reorder_level,
                    acknowledge_conflicts=True,
                    note=payload.note,
                    idempotency_key=_short_idem(payload.idempotency_key, f"pol:{idx}:{it.item_key}"),
                ),
                approve=True,
            )
            if it.action_type == "REVIEW_PRICE":
                updated_price_count += 1
            elif it.action_type == "CLEAR_STOCK":
                published_clearance_count += 1
            elif it.action_type == "RAISE_MIN_STOCK":
                updated_reorder_count += 1
            results.append(
                ExecuteBatchResultItem(
                    item_key=it.item_key,
                    action_type=it.action_type,
                    status="EXECUTED",
                    code=res.campaign_code or res.price_audit_id or (res.documents[0].code if res.documents else None),
                    href=res.documents[0].href if res.documents else None,
                    message_vi=res.execution_summary_vi or res.message_vi,
                )
            )
        except Exception as exc:
            msg = exc.message if isinstance(exc, AppServiceError) else str(exc)
            results.append(
                ExecuteBatchResultItem(
                    item_key=it.item_key,
                    action_type=it.action_type,
                    status="FAILED",
                    message_vi=msg,
                )
            )

    emit_realtime_pulse(
        "inventory",
        "purchasing_finance",
        "decisions_alerts",
        "products_pricing",
        "promotions_vouchers",
        "messages_directives",
        source_namespace=ns,
    )

    executed_count = sum(1 for r in results if r.status == "EXECUTED")
    skipped_count = sum(1 for r in results if r.status == "SKIPPED")
    failed_count = sum(1 for r in results if r.status == "FAILED")

    summary_parts = [f"Đã thực thi {executed_count}/{len(results)} hành động"]
    if created_transfers:
        summary_parts.append(f"{len(created_transfers)} phiếu điều chuyển (0 ₫)")
    if created_receipts:
        summary_parts.append(f"{len(created_receipts)} phiếu nhập (trừ {_fmt_vnd(total_cash_deducted)})")
    if updated_price_count:
        summary_parts.append(f"cập nhật {updated_price_count} giá bán")
    if published_clearance_count:
        summary_parts.append(f"mở {published_clearance_count} ưu đãi xả tồn")
    if updated_reorder_count:
        summary_parts.append(f"nâng {updated_reorder_count} định mức tồn")

    return ExecuteBatchResponse(
        executed_count=executed_count,
        skipped_count=skipped_count,
        failed_count=failed_count,
        total_cash_deducted_vnd=total_cash_deducted,
        total_capital_saved_vnd=total_capital_saved,
        created_transfer_codes=created_transfers,
        created_receipt_codes=created_receipts,
        updated_price_count=updated_price_count,
        published_clearance_count=published_clearance_count,
        updated_reorder_count=updated_reorder_count,
        results=results,
        message_vi=" · ".join(summary_parts) + ".",
    )
