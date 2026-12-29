"""Transactional quick-receipts, supplier payment disbursements, and operating cashflow summary."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable, Sequence

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.business_time import VIETNAM_TZ, vietnam_date
from app.core.config import Settings
from app.core.errors import (
    AppServiceError,
    InvalidPurchasingOperationError,
    LocationAccessDeniedError,
    PurchasingConflictError,
    PurchasingNotFoundError,
)
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import CommerceOrder
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.finance.models import SalesCustomerReturn
from app.modules.inventory.lot_flow import LotShare, add_lots_in_tx
from app.modules.inventory.models import StockBalance
from app.modules.inventory.service import (
    _append_ledger_and_apply_balance,
    _ensure_and_lock_balances,
    _sync_legacy_projections_for_products_in_tx,
    has_applied_cutover,
)
from app.modules.inventory.valuation import value_receipt
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductPriceAudit
from app.modules.products.profitability import (
    format_signed_decimal_amount,
    user_can_view_cost,
)
from app.modules.products.repository import resolve_product_by_identifier
from app.modules.products.schemas import format_decimal_amount
from app.modules.purchasing.models import (
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseCostSnapshot,
    PurchaseOrder,
    PurchaseOrderEvent,
    PurchaseOrderLine,
    Supplier,
    SupplierPaymentDisbursement,
    SupplierProductTerm,
)
from app.modules.purchasing.schemas import (
    CashflowPeriodPreset,
    CreateQuickReceiptRequest,
    CreateReceiptPaymentRequest,
    DisbursementPaymentMethod,
    LocationCashflowBreakdown,
    PurchasingCashflowSummaryResponse,
    QuickReceiptResponse,
    ReceiptPaymentResponse,
    SettlementMode,
    SupplierDisbursementItem,
    SupplierDisbursementListResponse,
)
from app.modules.sales.models import (
    OperationalSaleCollection,
    OperationalSaleOrder,
    SalesOrder,
)
from app.modules.sales.profiles import resolve_sales_source_profile

_ZERO = Decimal("0.00")
_CENT = Decimal("0.01")


def _q2(value: Decimal | int | float) -> Decimal:
    return Decimal(value).quantize(_CENT, rounding=ROUND_HALF_UP)


def _vnd_label(value: Decimal) -> str:
    return f"{int(value.quantize(Decimal('1'), rounding=ROUND_HALF_UP)):,} ₫".replace(",", ".")


def _require_cost_permission(current_user: AuthUserPublic) -> None:
    if not user_can_view_cost(current_user):
        raise AppServiceError(
            403,
            "FINANCE_COST_PERMISSION_REQUIRED",
            "Tài khoản hiện tại chưa được cấp quyền xem giá nhập và quản lý dòng tiền chi nhập hàng.",
        )


def _resolve_scope(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
) -> UserLocationScope:
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    return scope


def compute_receipt_remaining_payable(grn: GoodsReceipt) -> Decimal:
    """Exact remaining payable = max(0, actual_cost - returned_credit - paid_amount)."""
    if grn.payment_settlement_status == "UNTRACKED_NO_AP_SCOPE":
        return _ZERO
    net_payable = max(
        _ZERO,
        _q2(grn.total_actual_cost_amount) - _q2(grn.returned_credit_amount_vnd or _ZERO),
    )
    return max(_ZERO, net_payable - _q2(grn.paid_amount_vnd or _ZERO))


def sync_po_settlement_status_in_tx(session: Session, po: PurchaseOrder) -> None:
    """Recompute PurchaseOrder.payment_settlement_status from its posted receipts."""
    receipts = list(
        session.scalars(
            select(GoodsReceipt).where(GoodsReceipt.purchase_order_id == po.id)
        ).all()
    )
    tracked = [r for r in receipts if r.payment_settlement_status != "UNTRACKED_NO_AP_SCOPE"]
    if not tracked:
        return
    tot_net = sum(
        (
            max(_ZERO, _q2(r.total_actual_cost_amount) - _q2(r.returned_credit_amount_vnd or _ZERO))
            for r in tracked
        ),
        _ZERO,
    )
    tot_paid = sum((_q2(r.paid_amount_vnd or _ZERO) for r in tracked), _ZERO)
    if tot_net <= _ZERO or tot_paid >= tot_net:
        po.payment_settlement_status = "PAID"
    elif tot_paid > _ZERO:
        po.payment_settlement_status = "PARTIALLY_PAID"
    else:
        po.payment_settlement_status = "UNPAID"


def apply_receipt_settlement_in_tx(
    session: Session,
    *,
    grn: GoodsReceipt,
    po: PurchaseOrder,
    settlement_mode: SettlementMode,
    payment_method: DisbursementPaymentMethod,
    upfront_paid_vnd: Decimal | None,
    payment_due_date: date | None,
    reference_note: str | None,
    actor_user_id: int,
    now: datetime,
    idempotency_key: str | None = None,
) -> SupplierPaymentDisbursement | None:
    """Apply PAY_FULL / PAY_PARTIAL / CREDIT_PAY_LATER atomically on a posted GoodsReceipt."""
    from app.modules.purchasing.service import _gen_code, _gen_id

    total_cost = _q2(grn.total_actual_cost_amount)
    grn.payment_due_date = payment_due_date

    if settlement_mode == "CREDIT_PAY_LATER":
        grn.paid_amount_vnd = _ZERO
        grn.payment_settlement_status = "PAID" if total_cost <= _ZERO else "UNPAID"
        sync_po_settlement_status_in_tx(session, po)
        return None

    if settlement_mode == "PAY_FULL":
        paid_now = total_cost
        grn.paid_amount_vnd = paid_now
        grn.payment_settlement_status = "PAID"
    elif settlement_mode == "PAY_PARTIAL":
        if upfront_paid_vnd is None or upfront_paid_vnd <= _ZERO:
            raise InvalidPurchasingOperationError(
                "Khi chọn trả trước một phần, vui lòng nhập số tiền trả trước lớn hơn 0 ₫."
            )
        paid_now = _q2(upfront_paid_vnd)
        if paid_now >= total_cost:
            raise InvalidPurchasingOperationError(
                f"Số tiền trả trước ({_vnd_label(paid_now)}) phải nhỏ hơn tổng tiền hàng ({_vnd_label(total_cost)}). "
                "Vui lòng chọn 'Thanh toán đủ ngay' nếu trả 100%."
            )
        grn.paid_amount_vnd = paid_now
        grn.payment_settlement_status = "PARTIALLY_PAID"
    else:
        raise InvalidPurchasingOperationError("Chế độ thanh toán nhập hàng không hợp lệ.")

    disb: SupplierPaymentDisbursement | None = None
    if paid_now > _ZERO:
        disb = SupplierPaymentDisbursement(
            public_id=_gen_id("spay"),
            source_namespace=grn.source_namespace,
            disbursement_code=_gen_code("PC", now),
            supplier_id=grn.supplier_id,
            goods_receipt_id=grn.id,
            purchase_order_id=po.id,
            location_id=grn.destination_location_id,
            entry_type="DISBURSEMENT",
            payment_method=payment_method,
            amount_vnd=paid_now,
            reference_note=(
                reference_note
                or (
                    f"Thanh toán đủ phiếu nhập {grn.receipt_code}"
                    if settlement_mode == "PAY_FULL"
                    else f"Trả trước một phần phiếu nhập {grn.receipt_code}"
                )
            )[:300],
            paid_at=now,
            recorded_by_user_id=actor_user_id,
            idempotency_key=idempotency_key[:64] if idempotency_key else None,
            created_at=now,
        )
        session.add(disb)
        session.flush()

    sync_po_settlement_status_in_tx(session, po)
    return disb


def _serialize_disbursements(
    session: Session,
    rows: Sequence[SupplierPaymentDisbursement],
) -> list[SupplierDisbursementItem]:
    if not rows:
        return []
    sup_ids = {r.supplier_id for r in rows}
    loc_ids = {r.location_id for r in rows}
    grn_ids = {r.goods_receipt_id for r in rows if r.goods_receipt_id is not None}
    po_ids = {r.purchase_order_id for r in rows if r.purchase_order_id is not None}
    user_ids = {r.recorded_by_user_id for r in rows}

    sup_map = {s.id: s for s in session.scalars(select(Supplier).where(Supplier.id.in_(sup_ids))).all()}
    loc_map = {l.id: l for l in session.scalars(select(OrgLocation).where(OrgLocation.id.in_(loc_ids))).all()}
    grn_map = (
        {g.id: g for g in session.scalars(select(GoodsReceipt).where(GoodsReceipt.id.in_(grn_ids))).all()}
        if grn_ids
        else {}
    )
    po_map = (
        {p.id: p for p in session.scalars(select(PurchaseOrder).where(PurchaseOrder.id.in_(po_ids))).all()}
        if po_ids
        else {}
    )
    user_map = {
        u.id: u.display_name
        for u in session.scalars(select(AuthUser).where(AuthUser.id.in_(user_ids))).all()
    }

    items: list[SupplierDisbursementItem] = []
    for r in rows:
        sup = sup_map.get(r.supplier_id)
        loc = loc_map.get(r.location_id)
        grn = grn_map.get(r.goods_receipt_id) if r.goods_receipt_id else None
        po = po_map.get(r.purchase_order_id) if r.purchase_order_id else None
        items.append(
            SupplierDisbursementItem(
                disbursement_id=r.public_id,
                disbursement_code=r.disbursement_code,
                supplier_id=sup.public_id if sup else "",
                supplier_name=sup.supplier_name if sup else str(r.supplier_id),
                goods_receipt_id=grn.public_id if grn else None,
                receipt_code=grn.receipt_code if grn else None,
                purchase_order_id=po.public_id if po else None,
                po_code=po.po_code if po else None,
                location_id=loc.public_id if loc else "",
                location_code=loc.location_code if loc else "",
                location_name=loc.location_name if loc else str(r.location_id),
                entry_type=r.entry_type,  # type: ignore[arg-type]
                payment_method=r.payment_method,  # type: ignore[arg-type]
                amount_vnd=format_decimal_amount(r.amount_vnd) or "0",
                reference_note=r.reference_note,
                paid_at=r.paid_at,
                recorded_by_display_name=user_map.get(r.recorded_by_user_id, "Quản lý"),
                created_at=r.created_at,
            )
        )
    return items


def _recompute_product_chain_wac(
    session: Session,
    *,
    source_namespace: str,
    product_id: int,
    fallback_unit_cost: Decimal,
) -> Decimal:
    """Compute chain-wide verified weighted average cost for a product after receipt."""
    row = session.execute(
        select(
            func.coalesce(func.sum(StockBalance.verified_cost_pool_amount), 0),
            func.coalesce(func.sum(StockBalance.verified_costed_quantity), 0),
        ).where(
            StockBalance.source_namespace == source_namespace,
            StockBalance.product_id == product_id,
            StockBalance.verified_costed_quantity > 0,
        )
    ).one()
    tot_pool = Decimal(row[0] or 0)
    tot_qty = int(row[1] or 0)
    if tot_qty > 0 and tot_pool > _ZERO:
        return (tot_pool / Decimal(tot_qty)).quantize(_CENT, rounding=ROUND_HALF_UP)
    return fallback_unit_cost.quantize(_CENT, rounding=ROUND_HALF_UP)


def create_quick_receipt(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateQuickReceiptRequest,
) -> QuickReceiptResponse:
    """1-step atomic Quick Receipt + PO + Stock Ledger + Lot + WAC + Supplier Disbursement."""
    from app.modules.purchasing.service import (
        _gen_code,
        _gen_id,
        _hash_payload,
        _lock_key,
        _resolve_purchasing_destination,
        _resolve_supplier,
        _utc_now,
        get_goods_receipt_detail,
    )

    _require_cost_permission(current_user)
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    if not has_applied_cutover(session, source_namespace=ns):
        raise PurchasingConflictError(
            "Vui lòng hoàn tất mở sổ tồn kho đầu kỳ tại màn hình Sổ kho trước khi nhập hàng.",
            error_code="CUTOVER_REQUIRED",
        )

    loc = _resolve_purchasing_destination(
        session,
        source_namespace=ns,
        location_id=payload.destination_location_id,
        scope=scope,
    )

    req_hash = _hash_payload(payload.model_dump(mode="json"))
    if payload.idempotency_key:
        _lock_key(session, f"quick_grn:{ns}:{payload.idempotency_key}")
        existing_po = session.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.source_namespace == ns,
                PurchaseOrder.create_idempotency_key == payload.idempotency_key,
            )
        )
        if existing_po is not None:
            if existing_po.create_payload_hash and existing_po.create_payload_hash != req_hash:
                raise PurchasingConflictError(
                    "Khóa chống trùng lặp phiếu nhập nhanh đã dùng cho nội dung khác.",
                    error_code="IDEMPOTENCY_KEY_CONFLICT",
                )
            existing_grn = session.scalar(
                select(GoodsReceipt).where(GoodsReceipt.purchase_order_id == existing_po.id)
            )
            if existing_grn is not None:
                existing_disb = session.scalar(
                    select(SupplierPaymentDisbursement)
                    .where(SupplierPaymentDisbursement.goods_receipt_id == existing_grn.id)
                    .order_by(SupplierPaymentDisbursement.id.asc())
                    .limit(1)
                )
                return QuickReceiptResponse(
                    purchase_order_id=existing_po.public_id,
                    po_code=existing_po.po_code,
                    receipt=get_goods_receipt_detail(
                        session,
                        settings=settings,
                        current_user=current_user,
                        receipt_id=existing_grn.public_id,
                        idempotent_replay=True,
                    ),
                    disbursement=(
                        _serialize_disbursements(session, [existing_disb])[0]
                        if existing_disb is not None
                        else None
                    ),
                    idempotent_replay=True,
                )

    # Resolve products & validate logical pricing rules BEFORE any write
    resolved_lines: list[tuple[Product, int, Decimal, Decimal, Decimal, Decimal, Decimal | None, list, str | None]] = []
    seen_pids: set[int] = set()
    can_update_chain_selling = current_user.is_admin or (
        scope.has_all_access and "products:write" in current_user.permissions
    )

    for line_in in payload.lines:
        prod = resolve_product_by_identifier(
            session, source_namespace=ns, product_ref=line_in.product_id.strip()
        )
        if prod.id in seen_pids:
            raise InvalidPurchasingOperationError("Không được chọn trùng sản phẩm trong cùng phiếu nhập.")
        seen_pids.add(prod.id)
        if prod.status != "ACTIVE":
            raise InvalidPurchasingOperationError(
                f"Sản phẩm '{prod.product_name}' đang ngừng kinh doanh."
            )

        qty = int(line_in.quantity)
        unit_cost = _q2(line_in.unit_cost_vnd)
        if unit_cost <= _ZERO:
            raise InvalidPurchasingOperationError("Đơn giá nhập phải lớn hơn 0 ₫.")

        landed = _q2(line_in.landed_extra_cost_amount)
        line_total = _q2(unit_cost * Decimal(qty) + landed)
        actual_unit_cost_base = (line_total / Decimal(qty)).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )

        new_sell = _q2(line_in.new_selling_price_vnd) if line_in.new_selling_price_vnd is not None else None
        if new_sell is not None and not can_update_chain_selling:
            raise LocationAccessDeniedError(
                "Tài khoản chi nhánh không được phép tự sửa giá bán toàn chuỗi. "
                "Vui lòng giữ nguyên giá bán hoặc đề xuất điều chỉnh giá tới quản trị viên."
            )

        effective_sell = new_sell if new_sell is not None else prod.selling_price
        if (
            effective_sell is not None
            and effective_sell > _ZERO
            and actual_unit_cost_base >= effective_sell
            and not line_in.confirm_cost_above_selling_price
        ):
            raise InvalidPurchasingOperationError(
                f"Giá nhập ({_vnd_label(actual_unit_cost_base)}) của '{prod.product_name}' đang cao hơn hoặc bằng "
                f"giá bán hiện tại ({_vnd_label(effective_sell)}) — sẽ gây lỗ nếu không tăng giá bán! "
                "Hãy xác nhận chủ đích hoặc cập nhật giá bán mới hợp lý.",
                error_code="COST_ABOVE_SELLING_PRICE",
            )

        dated = sum(lot.quantity for lot in line_in.lots if lot.expiry_date is not None)
        if prod.expiry_required and dated != qty:
            raise AppServiceError(
                422,
                "LOT_EXPIRY_REQUIRED",
                f"'{prod.product_name}' bắt buộc có mã lô và hạn dùng cho đủ {qty} {prod.unit or 'đơn vị'}.",
            )

        resolved_lines.append(
            (prod, qty, unit_cost, landed, line_total, actual_unit_cost_base, new_sell, line_in.lots, line_in.line_note)
        )

    # Resolve supplier (explicit or preferred of first product or first active supplier)
    sup: Supplier | None = None
    if payload.supplier_id:
        sup = _resolve_supplier(session, source_namespace=ns, supplier_id=payload.supplier_id)
        if sup.status != "ACTIVE":
            raise InvalidPurchasingOperationError("Nhà cung cấp đang ngừng giao dịch.")
    else:
        first_pid = resolved_lines[0][0].id
        pref_term = session.scalar(
            select(SupplierProductTerm)
            .join(Supplier, Supplier.id == SupplierProductTerm.supplier_id)
            .where(
                SupplierProductTerm.source_namespace == ns,
                SupplierProductTerm.product_id == first_pid,
                SupplierProductTerm.is_active.is_(True),
                Supplier.status == "ACTIVE",
            )
            .order_by(SupplierProductTerm.is_preferred.desc(), SupplierProductTerm.id.asc())
            .limit(1)
        )
        if pref_term is not None:
            sup = session.get(Supplier, pref_term.supplier_id)
        if sup is None:
            sup = session.scalar(
                select(Supplier)
                .where(Supplier.source_namespace == ns, Supplier.status == "ACTIVE")
                .order_by(Supplier.id.asc())
                .limit(1)
            )
        if sup is None:
            raise InvalidPurchasingOperationError(
                "Hệ thống chưa có nhà cung cấp nào đang hoạt động. Vui lòng tạo nhà cung cấp trước."
            )

    total_cost_amount = _q2(sum((item[4] for item in resolved_lines), _ZERO))

    # Validate partial payment upfront BEFORE any mutation
    if payload.settlement_mode == "PAY_PARTIAL":
        if payload.upfront_paid_vnd is None or payload.upfront_paid_vnd <= _ZERO:
            raise InvalidPurchasingOperationError(
                "Khi chọn trả trước một phần, vui lòng nhập số tiền trả trước lớn hơn 0 ₫."
            )
        if _q2(payload.upfront_paid_vnd) >= total_cost_amount:
            raise InvalidPurchasingOperationError(
                f"Số tiền trả trước ({_vnd_label(_q2(payload.upfront_paid_vnd))}) phải nhỏ hơn tổng giá trị phiếu nhập "
                f"({_vnd_label(total_cost_amount)}). Chọn 'Thanh toán đủ ngay' nếu trả 100%."
            )

    now = _utc_now()
    today_vn = vietnam_date(now)

    from app.modules.commerce.scheduled_pickup import SupplyDoc, goods_arrived_in_tx, lock_waiting_orders

    waiting_orders = lock_waiting_orders(
        session,
        source_namespace=ns,
        location_id=int(loc.id),
        product_ids=[item[0].id for item in resolved_lines],
    )
    pairs = [(loc.id, item[0].id) for item in resolved_lines]
    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=ns, pairs=pairs, now=now
    )

    po = PurchaseOrder(
        public_id=_gen_id("po"),
        source_namespace=ns,
        po_code=_gen_code("DMH", now),
        supplier_id=sup.id,
        destination_location_id=loc.id,
        status="RECEIVED",
        order_date=today_vn,
        expected_delivery_date=today_vn,
        currency="VND",
        over_receipt_policy="STRICT_NO_OVER_RECEIPT",
        payment_settlement_status="UNPAID",
        payment_terms_days_snapshot=int(sup.payment_terms_days or 0),
        total_ordered_amount=total_cost_amount,
        total_received_actual_amount=total_cost_amount,
        note=payload.note or f"Nhập hàng nhanh 1 bước về {loc.location_name}",
        create_idempotency_key=payload.idempotency_key,
        create_payload_hash=req_hash,
        created_by_user_id=current_user.id,
        submitted_by_user_id=current_user.id,
        approved_by_user_id=current_user.id,
        submitted_at=now,
        approved_at=now,
        completed_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(po)
    session.flush()

    grn = GoodsReceipt(
        public_id=_gen_id("grn"),
        source_namespace=ns,
        receipt_code=_gen_code("PNM", now),
        purchase_order_id=po.id,
        supplier_id=sup.id,
        destination_location_id=loc.id,
        status="POSTED",
        supplier_delivery_ref=payload.supplier_delivery_ref,
        total_accepted_base_qty=sum(item[1] for item in resolved_lines),
        total_damaged_base_qty=0,
        total_shortage_base_qty=0,
        total_actual_cost_amount=total_cost_amount,
        payment_settlement_status="UNPAID",
        paid_amount_vnd=_ZERO,
        returned_credit_amount_vnd=_ZERO,
        payment_due_date=payload.payment_due_date,
        idempotency_key=payload.idempotency_key,
        payload_hash=req_hash,
        note=payload.note,
        received_by_user_id=current_user.id,
        received_at=now,
        created_at=now,
    )
    session.add(grn)
    session.flush()

    changed_pids: list[int] = []
    for (
        prod,
        qty,
        unit_cost,
        landed,
        line_total,
        actual_unit_cost_base,
        new_sell,
        lots_in,
        line_note,
    ) in resolved_lines:
        base_unit = (prod.unit or "đơn vị").strip() or "đơn vị"
        term = session.scalar(
            select(SupplierProductTerm).where(
                SupplierProductTerm.source_namespace == ns,
                SupplierProductTerm.supplier_id == sup.id,
                SupplierProductTerm.product_id == prod.id,
                SupplierProductTerm.is_active.is_(True),
            )
        )

        po_line = PurchaseOrderLine(
            purchase_order_id=po.id,
            product_id=prod.id,
            supplier_term_id=term.id if term is not None else None,
            purchase_unit=base_unit,
            base_stock_unit=base_unit,
            unit_conversion_factor=1,
            ordered_purchase_qty=qty,
            ordered_base_qty=qty,
            po_unit_price_purchase=unit_cost,
            po_unit_cost_base=actual_unit_cost_base,
            line_ordered_amount=line_total,
            lead_time_days_snapshot=0,
            moq_purchase_units_snapshot=1,
            received_accepted_base_qty=qty,
            damaged_at_receipt_base_qty=0,
            shortage_at_receipt_base_qty=0,
            closed_unfulfilled_base_qty=0,
            remaining_base_qty=0,
            returned_to_vendor_base_qty=0,
            line_note=line_note,
        )
        session.add(po_line)
        session.flush()

        bal = locked_bals[(loc.id, prod.id)]
        changed_pids.append(prod.id)
        entry = _append_ledger_and_apply_balance(
            session,
            balance=bal,
            movement_type="PURCHASE_RECEIPT",
            quantity_delta=qty,
            reference_doc_type="GOODS_RECEIPT",
            reference_doc_id=grn.public_id,
            reference_code=grn.receipt_code,
            reason=f"[{loc.location_name}] Nhập hàng nhanh từ '{sup.supplier_name}' ({grn.receipt_code})"[:500],
            actor_user_id=current_user.id,
            occurred_at=now,
            idempotency_key=f"grn:{grn.public_id}:{prod.id}"[:64],
            valuation=value_receipt(qty, actual_unit_cost_base, value=line_total),
        )
        add_lots_in_tx(
            session,
            balance=bal,
            entry=entry,
            shares=[
                LotShare(lot.lot_code, lot.quantity, lot.manufactured_date, lot.expiry_date, lot.expiry_date_type)
                for lot in lots_in
            ],
            movement_type="LOT_RECEIPT",
            source_type="PURCHASE_RECEIPT",
            place=loc.location_name,
            actor_user_id=current_user.id,
            now=now,
        )

        avg_after = (
            (bal.verified_cost_pool_amount / Decimal(bal.verified_costed_quantity)).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
            if bal.verified_costed_quantity > 0
            else None
        )
        session.add(
            PurchaseCostSnapshot(
                public_id=_gen_id("pcs"),
                source_namespace=ns,
                location_id=loc.id,
                product_id=prod.id,
                supplier_id=sup.id,
                purchase_order_id=po.id,
                goods_receipt_id=grn.id,
                event_type="RECEIPT_COSTED",
                source_doc_code=grn.receipt_code,
                quantity_delta_base=qty,
                unit_cost_base=actual_unit_cost_base,
                line_total_cost_delta=line_total,
                weighted_avg_verified_cost_after=avg_after,
                verified_costed_qty_after=int(bal.verified_costed_quantity),
                verified_cost_pool_after=bal.verified_cost_pool_amount,
                cost_basis_status="VERIFIED_RECEIPT_COST",
                occurred_at=now,
                created_at=now,
            )
        )
        session.add(
            GoodsReceiptLine(
                goods_receipt_id=grn.id,
                purchase_order_line_id=po_line.id,
                product_id=prod.id,
                purchase_unit=base_unit,
                base_stock_unit=base_unit,
                unit_conversion_factor=1,
                accepted_base_qty=qty,
                damaged_base_qty=0,
                shortage_base_qty=0,
                close_discrepancy_qty=0,
                returned_base_qty=0,
                po_unit_cost_base_snapshot=actual_unit_cost_base,
                actual_unit_price_purchase=unit_cost,
                landed_extra_cost_amount=landed,
                actual_unit_cost_base=actual_unit_cost_base,
                actual_line_total_cost=line_total,
                discrepancy_note=None,
                ledger_entry_public_id=entry.public_id,
            )
        )

        # Synchronize Product.cost_price to updated weighted average cost (and optional new selling price)
        session.flush()
        new_wac_cost = _recompute_product_chain_wac(
            session,
            source_namespace=ns,
            product_id=prod.id,
            fallback_unit_cost=actual_unit_cost_base,
        )
        if prod.cost_price != new_wac_cost:
            session.add(
                ProductPriceAudit(
                    public_id=_gen_id("paud"),
                    source_namespace=ns,
                    product_id=prod.id,
                    price_field="BASE_COST_PRICE",
                    old_price=prod.cost_price,
                    new_price=new_wac_cost,
                    currency=prod.currency or "VND",
                    reason=f"Cập nhật giá vốn bình quân sau phiếu nhập {grn.receipt_code}",
                    changed_by_user_id=current_user.id,
                    created_at=now,
                )
            )
            prod.cost_price = new_wac_cost
            prod.updated_by_user_id = current_user.id
            prod.updated_at = now

        if new_sell is not None and prod.selling_price != new_sell:
            session.add(
                ProductPriceAudit(
                    public_id=_gen_id("paud"),
                    source_namespace=ns,
                    product_id=prod.id,
                    price_field="BASE_SELLING_PRICE",
                    old_price=prod.selling_price,
                    new_price=new_sell,
                    currency=prod.currency or "VND",
                    reason=f"Điều chỉnh giá bán khi nhập hàng theo phiếu {grn.receipt_code}",
                    changed_by_user_id=current_user.id,
                    created_at=now,
                )
            )
            prod.selling_price = new_sell
            prod.updated_by_user_id = current_user.id
            prod.updated_at = now

    session.add(
        PurchaseOrderEvent(
            public_id=_gen_id("poev"),
            purchase_order_id=po.id,
            event_type="RECEIPT_POSTED",
            from_status="APPROVED",
            to_status="RECEIVED",
            reference_code=grn.receipt_code,
            note=(
                f"Nhập hàng nhanh 1 bước ({grn.receipt_code}): +{grn.total_accepted_base_qty} đơn vị "
                f"từ '{sup.supplier_name}' về '{loc.location_name}'."
            )[:500],
            actor_user_id=current_user.id,
            created_at=now,
        )
    )

    disb = apply_receipt_settlement_in_tx(
        session,
        grn=grn,
        po=po,
        settlement_mode=payload.settlement_mode,
        payment_method=payload.payment_method,
        upfront_paid_vnd=payload.upfront_paid_vnd,
        payment_due_date=payload.payment_due_date,
        reference_note=payload.note,
        actor_user_id=current_user.id,
        now=now,
        idempotency_key=(
            f"quick:{payload.idempotency_key}"[:64] if payload.idempotency_key else None
        ),
    )

    if changed_pids:
        goods_arrived_in_tx(
            session,
            orders=waiting_orders,
            location_id=int(loc.id),
            balances=locked_bals,
            supply=SupplyDoc("GOODS_RECEIPT", grn.receipt_code),
            now=now,
        )
        _sync_legacy_projections_for_products_in_tx(
            session,
            source_namespace=ns,
            product_ids=changed_pids,
            actor_user_id=current_user.id,
            now=now,
        )

    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="PURCHASE_QUICK_RECEIPT_POSTED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=loc.id,
        target_type="GOODS_RECEIPT",
        target_id=grn.receipt_code,
        summary_vi=(
            f"Nhập nhanh {grn.receipt_code} (+{grn.total_accepted_base_qty} ĐV về {loc.location_name}), "
            f"trạng thái thanh toán: {grn.payment_settlement_status}."
        ),
        details={
            "receipt_code": grn.receipt_code,
            "po_code": po.po_code,
            "settlement_mode": payload.settlement_mode,
            "payment_method": payload.payment_method,
            "disbursement_code": disb.disbursement_code if disb else None,
        },
        now=now,
    )

    session.commit()
    invalidate_catalog_cache(ns)
    from app.modules.analytics.live_today import notify_live_sale_recorded

    notify_live_sale_recorded(ns)

    return QuickReceiptResponse(
        purchase_order_id=po.public_id,
        po_code=po.po_code,
        receipt=get_goods_receipt_detail(
            session,
            settings=settings,
            current_user=current_user,
            receipt_id=grn.public_id,
        ),
        disbursement=_serialize_disbursements(session, [disb])[0] if disb is not None else None,
        idempotent_replay=False,
    )


def record_receipt_payment(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    receipt_id: str,
    payload: CreateReceiptPaymentRequest,
) -> ReceiptPaymentResponse:
    """Record a cash/bank disbursement paying down supplier payable on an existing GoodsReceipt."""
    from app.modules.purchasing.service import (
        _gen_code,
        _gen_id,
        _utc_now,
        get_goods_receipt_detail,
    )

    _require_cost_permission(current_user)
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    grn = session.scalar(
        select(GoodsReceipt)
        .where(
            GoodsReceipt.source_namespace == ns,
            GoodsReceipt.public_id == receipt_id.strip(),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if grn is None:
        raise PurchasingNotFoundError("Không tìm thấy phiếu nhập hàng.")

    loc = session.get(OrgLocation, grn.destination_location_id)
    if loc is not None and scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    if payload.idempotency_key:
        existing_disb = session.scalar(
            select(SupplierPaymentDisbursement).where(
                SupplierPaymentDisbursement.source_namespace == ns,
                SupplierPaymentDisbursement.idempotency_key == payload.idempotency_key,
            )
        )
        if existing_disb is not None:
            if existing_disb.goods_receipt_id != grn.id or _q2(existing_disb.amount_vnd) != _q2(payload.amount_vnd):
                raise PurchasingConflictError(
                    "Khóa chống trùng lặp phiếu chi đã dùng cho giao dịch khác.",
                    error_code="IDEMPOTENCY_KEY_CONFLICT",
                )
            session.rollback()
            return ReceiptPaymentResponse(
                disbursement=_serialize_disbursements(session, [existing_disb])[0],
                receipt=get_goods_receipt_detail(
                    session,
                    settings=settings,
                    current_user=current_user,
                    receipt_id=grn.public_id,
                ),
                idempotent_replay=True,
            )

    net_payable = max(
        _ZERO,
        _q2(grn.total_actual_cost_amount) - _q2(grn.returned_credit_amount_vnd or _ZERO),
    )
    already_paid = _q2(grn.paid_amount_vnd or _ZERO)
    remaining = max(_ZERO, net_payable - already_paid)

    if remaining <= _ZERO:
        raise PurchasingConflictError(
            f"Phiếu nhập {grn.receipt_code} đã được thanh toán đủ, không còn công nợ.",
            error_code="RECEIPT_ALREADY_FULLY_PAID",
        )

    pay_amount = _q2(payload.amount_vnd)
    if pay_amount > remaining:
        raise PurchasingConflictError(
            f"Số tiền chi ({_vnd_label(pay_amount)}) vượt quá công nợ còn phải trả ({_vnd_label(remaining)}) "
            f"của phiếu nhập {grn.receipt_code}.",
            error_code="PAYMENT_EXCEEDS_REMAINING_PAYABLE",
        )

    now = _utc_now()
    paid_at = payload.paid_at or now
    po = session.scalar(
        select(PurchaseOrder)
        .where(PurchaseOrder.id == grn.purchase_order_id)
        .with_for_update()
    )

    disb = SupplierPaymentDisbursement(
        public_id=_gen_id("spay"),
        source_namespace=ns,
        disbursement_code=_gen_code("PC", now),
        supplier_id=grn.supplier_id,
        goods_receipt_id=grn.id,
        purchase_order_id=grn.purchase_order_id,
        location_id=grn.destination_location_id,
        entry_type="DISBURSEMENT",
        payment_method=payload.payment_method,
        amount_vnd=pay_amount,
        reference_note=(
            payload.reference_note or f"Chi trả công nợ phiếu nhập {grn.receipt_code}"
        )[:300],
        paid_at=paid_at,
        recorded_by_user_id=current_user.id,
        idempotency_key=payload.idempotency_key,
        created_at=now,
    )
    session.add(disb)

    new_paid = _q2(already_paid + pay_amount)
    grn.paid_amount_vnd = new_paid
    grn.payment_settlement_status = "PAID" if new_paid >= net_payable else "PARTIALLY_PAID"
    session.flush()

    if po is not None:
        sync_po_settlement_status_in_tx(session, po)

    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="SUPPLIER_PAYMENT_DISBURSED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=grn.destination_location_id,
        target_type="GOODS_RECEIPT",
        target_id=grn.receipt_code,
        summary_vi=(
            f"Lập phiếu chi {disb.disbursement_code} thanh toán cho phiếu nhập {grn.receipt_code} "
            f"({grn.payment_settlement_status})."
        ),
        details={
            "disbursement_code": disb.disbursement_code,
            "payment_method": disb.payment_method,
            "settlement_status_after": grn.payment_settlement_status,
        },
        now=now,
    )

    session.commit()
    from app.modules.analytics.live_today import notify_live_sale_recorded

    notify_live_sale_recorded(ns)

    return ReceiptPaymentResponse(
        disbursement=_serialize_disbursements(session, [disb])[0],
        receipt=get_goods_receipt_detail(
            session,
            settings=settings,
            current_user=current_user,
            receipt_id=grn.public_id,
        ),
        idempotent_replay=False,
    )


def _resolve_cashflow_window(
    *,
    start_date: date | None,
    end_date: date | None,
    preset: CashflowPeriodPreset | None,
) -> tuple[date, date, CashflowPeriodPreset]:
    today = vietnam_date(datetime.now(timezone.utc))
    if start_date is not None or end_date is not None:
        s = start_date or end_date or today
        e = end_date or start_date or today
        if s > e:
            raise InvalidPurchasingOperationError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")
        return s, e, preset or "custom"

    eff_preset: CashflowPeriodPreset = preset or "30d"
    if eff_preset == "today":
        return today, today, "today"
    if eff_preset == "7d":
        return today - timedelta(days=6), today, "7d"
    if eff_preset == "mtd":
        return today.replace(day=1), today, "mtd"
    if eff_preset == "all":
        return date(2020, 1, 1), today, "all"
    return today - timedelta(days=29), today, "30d"


def _vn_window_utc(start_day: date, end_day: date) -> tuple[datetime, datetime]:
    start_vn = datetime.combine(start_day, time.min, tzinfo=VIETNAM_TZ)
    end_excl_vn = datetime.combine(end_day + timedelta(days=1), time.min, tzinfo=VIETNAM_TZ)
    return start_vn.astimezone(timezone.utc), end_excl_vn.astimezone(timezone.utc)


def list_supplier_disbursements(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    location_id: str | None = None,
    supplier_id: str | None = None,
    payment_method: str | None = None,
    limit: int = 100,
) -> SupplierDisbursementListResponse:
    """List supplier payment cash-outflow vouchers strictly scoped by RBAC & finance:view_cost."""
    from app.modules.purchasing.service import _resolve_supplier

    _require_cost_permission(current_user)
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    conds = [SupplierPaymentDisbursement.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        conds.append(SupplierPaymentDisbursement.location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise PurchasingNotFoundError("Không tìm thấy cơ sở / kho.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        conds.append(SupplierPaymentDisbursement.location_id == loc.id)
    if supplier_id and supplier_id.strip():
        sup = _resolve_supplier(session, source_namespace=ns, supplier_id=supplier_id)
        conds.append(SupplierPaymentDisbursement.supplier_id == sup.id)
    if payment_method and payment_method in ("BANK_TRANSFER", "CASH"):
        conds.append(SupplierPaymentDisbursement.payment_method == payment_method)
    if start_date is not None:
        start_utc, _ = _vn_window_utc(start_date, start_date)
        conds.append(SupplierPaymentDisbursement.paid_at >= start_utc)
    if end_date is not None:
        _, end_excl_utc = _vn_window_utc(end_date, end_date)
        conds.append(SupplierPaymentDisbursement.paid_at < end_excl_utc)

    safe_limit = max(1, min(int(limit), 300))
    rows = list(
        session.scalars(
            select(SupplierPaymentDisbursement)
            .where(*conds)
            .order_by(SupplierPaymentDisbursement.paid_at.desc(), SupplierPaymentDisbursement.id.desc())
            .limit(safe_limit)
        ).all()
    )

    totals_row = session.execute(
        select(
            func.coalesce(
                func.sum(
                    case(
                        (SupplierPaymentDisbursement.entry_type == "DISBURSEMENT", SupplierPaymentDisbursement.amount_vnd),
                        else_=0,
                    )
                ),
                0,
            ),
            func.coalesce(
                func.sum(
                    case(
                        (SupplierPaymentDisbursement.entry_type == "VENDOR_REFUND", SupplierPaymentDisbursement.amount_vnd),
                        else_=0,
                    )
                ),
                0,
            ),
            func.count(SupplierPaymentDisbursement.id),
        ).where(*conds)
    ).one()

    tot_disb = _q2(totals_row[0] or 0)
    tot_ref = _q2(totals_row[1] or 0)
    net_disb = _q2(tot_disb - tot_ref)

    return SupplierDisbursementListResponse(
        items=_serialize_disbursements(session, rows),
        total=int(totals_row[2] or 0),
        total_disbursed_vnd=format_decimal_amount(tot_disb) or "0",
        total_refunded_vnd=format_decimal_amount(tot_ref) or "0",
        net_disbursed_vnd=format_signed_decimal_amount(net_disb) or "0",
    )


def get_purchasing_cashflow_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    preset: CashflowPeriodPreset | None = None,
    location_id: str | None = None,
) -> PurchasingCashflowSummaryResponse:
    """Operating Cashflow & Purchasing Capital Summary strictly separated from Gross Profit."""
    _require_cost_permission(current_user)
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    s_day, e_day, resolved_preset = _resolve_cashflow_window(
        start_date=start_date, end_date=end_date, preset=preset
    )
    start_utc, end_excl_utc = _vn_window_utc(s_day, e_day)

    all_active_locs = list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == ns,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
            )
            .order_by(OrgLocation.location_type.asc(), OrgLocation.location_code.asc(), OrgLocation.id.asc())
        ).all()
    )
    permitted_locs = [
        loc
        for loc in all_active_locs
        if not scope.enforced or scope.has_all_access or loc.id in scope.allowed_location_ids
    ]

    selected_loc: OrgLocation | None = None
    if location_id and location_id.strip():
        selected_loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if selected_loc is None:
            raise PurchasingNotFoundError("Không tìm thấy chi nhánh / kho.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, selected_loc.public_id)
        target_locs = [selected_loc]
    elif not scope.has_all_access and len(permitted_locs) == 1:
        selected_loc = permitted_locs[0]
        target_locs = [selected_loc]
    else:
        target_locs = permitted_locs

    target_loc_ids = [loc.id for loc in target_locs]
    loc_by_id = {loc.id: loc for loc in target_locs}

    sales_in_by_loc: dict[int, Decimal] = {lid: _ZERO for lid in target_loc_ids}
    cash_out_by_loc: dict[int, Decimal] = {lid: _ZERO for lid in target_loc_ids}
    goods_val_by_loc: dict[int, Decimal] = {lid: _ZERO for lid in target_loc_ids}
    payable_by_loc: dict[int, Decimal] = {lid: _ZERO for lid in target_loc_ids}
    inv_cap_by_loc: dict[int, Decimal] = {lid: _ZERO for lid in target_loc_ids}

    unpaid_receipts_count = 0
    disbursements_count = 0
    recent_disb_rows: list[SupplierPaymentDisbursement] = []

    if target_loc_ids:
        # 1a. Counter sales paid upfront at POS
        for lid, amt in session.execute(
            select(
                OperationalSaleOrder.location_id,
                func.coalesce(func.sum(OperationalSaleOrder.grand_total_amount), 0),
            )
            .where(
                OperationalSaleOrder.source_namespace == ns,
                OperationalSaleOrder.status == "CONFIRMED",
                OperationalSaleOrder.payment_status == "PAID_MANUAL",
                OperationalSaleOrder.sale_date >= s_day,
                OperationalSaleOrder.sale_date <= e_day,
                OperationalSaleOrder.location_id.in_(target_loc_ids),
            )
            .group_by(OperationalSaleOrder.location_id)
        ).all():
            sales_in_by_loc[int(lid)] += _q2(amt or 0)

        # 1b. Counter sales debt collections received in period
        for lid, amt in session.execute(
            select(
                OperationalSaleCollection.location_id,
                func.coalesce(func.sum(OperationalSaleCollection.amount), 0),
            )
            .where(
                OperationalSaleCollection.source_namespace == ns,
                OperationalSaleCollection.collected_on >= s_day,
                OperationalSaleCollection.collected_on <= e_day,
                OperationalSaleCollection.location_id.in_(target_loc_ids),
            )
            .group_by(OperationalSaleCollection.location_id)
        ).all():
            sales_in_by_loc[int(lid)] += _q2(amt or 0)

        # 1c. Online storefront paid orders net of refunds in period
        for lid, amt in session.execute(
            select(
                CommerceOrder.fulfilling_location_id,
                func.coalesce(
                    func.sum(
                        func.greatest(0, CommerceOrder.paid_amount_vnd - CommerceOrder.refunded_amount_vnd)
                    ),
                    0,
                ),
            )
            .where(
                CommerceOrder.source_namespace == ns,
                CommerceOrder.paid_amount_vnd > 0,
                CommerceOrder.created_at >= start_utc,
                CommerceOrder.created_at < end_excl_utc,
                CommerceOrder.fulfilling_location_id.in_(target_loc_ids),
            )
            .group_by(CommerceOrder.fulfilling_location_id)
        ).all():
            sales_in_by_loc[int(lid)] += _q2(amt or 0)

        # 1d. Counter customer return cash refunds paid out in period
        for lid, amt in session.execute(
            select(
                SalesCustomerReturn.location_id,
                func.coalesce(func.sum(SalesCustomerReturn.refund_amount), 0),
            )
            .where(
                SalesCustomerReturn.source_namespace == ns,
                SalesCustomerReturn.operational_sale_id.is_not(None),
                SalesCustomerReturn.refund_status == "REFUNDED_MANUAL",
                SalesCustomerReturn.return_date >= s_day,
                SalesCustomerReturn.return_date <= e_day,
                SalesCustomerReturn.location_id.in_(target_loc_ids),
            )
            .group_by(SalesCustomerReturn.location_id)
        ).all():
            sales_in_by_loc[int(lid)] -= _q2(amt or 0)

        # 1e. Unlinked standalone SalesOrder rows (e.g. historical CSV imports not already in op_sales or commerce_orders)
        linked_op_subq = select(OperationalSaleOrder.linked_sales_order_id).where(
            OperationalSaleOrder.source_namespace == ns,
            OperationalSaleOrder.linked_sales_order_id.is_not(None),
        )
        linked_com_subq = select(CommerceOrder.synced_sales_order_id).where(
            CommerceOrder.source_namespace == ns,
            CommerceOrder.synced_sales_order_id.is_not(None),
        )
        for lid, amt in session.execute(
            select(
                SalesOrder.location_id,
                func.coalesce(func.sum(SalesOrder.total_revenue), 0),
            )
            .where(
                SalesOrder.source_namespace == ns,
                SalesOrder.order_date >= s_day,
                SalesOrder.order_date <= e_day,
                SalesOrder.location_id.in_(target_loc_ids),
                SalesOrder.id.notin_(linked_op_subq),
                SalesOrder.id.notin_(linked_com_subq),
            )
            .group_by(SalesOrder.location_id)
        ).all():
            if lid is not None:
                sales_in_by_loc[int(lid)] += _q2(amt or 0)

        # 2. Purchase cash outflow (DISBURSEMENT - VENDOR_REFUND) in period
        for lid, net_out, cnt in session.execute(
            select(
                SupplierPaymentDisbursement.location_id,
                func.coalesce(
                    func.sum(
                        case(
                            (
                                SupplierPaymentDisbursement.entry_type == "DISBURSEMENT",
                                SupplierPaymentDisbursement.amount_vnd,
                            ),
                            else_=-SupplierPaymentDisbursement.amount_vnd,
                        )
                    ),
                    0,
                ),
                func.count(SupplierPaymentDisbursement.id),
            )
            .where(
                SupplierPaymentDisbursement.source_namespace == ns,
                SupplierPaymentDisbursement.paid_at >= start_utc,
                SupplierPaymentDisbursement.paid_at < end_excl_utc,
                SupplierPaymentDisbursement.location_id.in_(target_loc_ids),
            )
            .group_by(SupplierPaymentDisbursement.location_id)
        ).all():
            cash_out_by_loc[int(lid)] += _q2(net_out or 0)
            disbursements_count += int(cnt or 0)

        # 3. Goods received value in period
        for lid, val in session.execute(
            select(
                GoodsReceipt.destination_location_id,
                func.coalesce(
                    func.sum(
                        func.greatest(
                            0,
                            GoodsReceipt.total_actual_cost_amount - GoodsReceipt.returned_credit_amount_vnd,
                        )
                    ),
                    0,
                ),
            )
            .where(
                GoodsReceipt.source_namespace == ns,
                GoodsReceipt.received_at >= start_utc,
                GoodsReceipt.received_at < end_excl_utc,
                GoodsReceipt.destination_location_id.in_(target_loc_ids),
            )
            .group_by(GoodsReceipt.destination_location_id)
        ).all():
            goods_val_by_loc[int(lid)] += _q2(val or 0)

        # 4. Outstanding supplier payable (point-in-time across open UNPAID/PARTIALLY_PAID receipts)
        for lid, rem_amt, cnt in session.execute(
            select(
                GoodsReceipt.destination_location_id,
                func.coalesce(
                    func.sum(
                        func.greatest(
                            0,
                            GoodsReceipt.total_actual_cost_amount
                            - GoodsReceipt.returned_credit_amount_vnd
                            - GoodsReceipt.paid_amount_vnd,
                        )
                    ),
                    0,
                ),
                func.count(GoodsReceipt.id),
            )
            .where(
                GoodsReceipt.source_namespace == ns,
                GoodsReceipt.payment_settlement_status.in_(("UNPAID", "PARTIALLY_PAID")),
                GoodsReceipt.destination_location_id.in_(target_loc_ids),
            )
            .group_by(GoodsReceipt.destination_location_id)
        ).all():
            payable_by_loc[int(lid)] += _q2(rem_amt or 0)
            unpaid_receipts_count += int(cnt or 0)

        # 5. Inventory capital value (verified pool + uncosted remainder at latest verified or catalog cost)
        bal_rows = session.execute(
            select(
                StockBalance.location_id,
                StockBalance.on_hand_quantity,
                StockBalance.verified_costed_quantity,
                StockBalance.verified_cost_pool_amount,
                StockBalance.latest_verified_unit_cost,
                Product.cost_price,
            )
            .join(Product, Product.id == StockBalance.product_id)
            .where(
                StockBalance.source_namespace == ns,
                StockBalance.on_hand_quantity > 0,
                StockBalance.location_id.in_(target_loc_ids),
            )
        ).all()
        for lid, on_hand, v_qty, v_pool, latest_uc, cat_cost in bal_rows:
            oh = int(on_hand or 0)
            vq = int(v_qty or 0)
            vp = _q2(v_pool or 0)
            if vq >= oh:
                val = vp
            else:
                uncosted = oh - max(0, vq)
                fallback_uc = (
                    Decimal(latest_uc)
                    if latest_uc is not None and Decimal(latest_uc) > _ZERO
                    else (
                        (vp / Decimal(vq))
                        if vq > 0 and vp > _ZERO
                        else (Decimal(cat_cost) if cat_cost is not None and Decimal(cat_cost) > _ZERO else _ZERO)
                    )
                )
                val = _q2(vp + Decimal(uncosted) * fallback_uc)
            inv_cap_by_loc[int(lid)] += val

        # 6. Recent disbursements in period & scope
        recent_disb_rows = list(
            session.scalars(
                select(SupplierPaymentDisbursement)
                .where(
                    SupplierPaymentDisbursement.source_namespace == ns,
                    SupplierPaymentDisbursement.paid_at >= start_utc,
                    SupplierPaymentDisbursement.paid_at < end_excl_utc,
                    SupplierPaymentDisbursement.location_id.in_(target_loc_ids),
                )
                .order_by(
                    SupplierPaymentDisbursement.paid_at.desc(),
                    SupplierPaymentDisbursement.id.desc(),
                )
                .limit(20)
            ).all()
        )

    tot_sales_in = _q2(sum(sales_in_by_loc.values(), _ZERO))
    tot_cash_out = _q2(sum(cash_out_by_loc.values(), _ZERO))
    tot_net_cf = _q2(tot_sales_in - tot_cash_out)
    tot_goods_val = _q2(sum(goods_val_by_loc.values(), _ZERO))
    tot_payable = _q2(sum(payable_by_loc.values(), _ZERO))
    tot_inv_cap = _q2(sum(inv_cap_by_loc.values(), _ZERO))

    by_location = [
        LocationCashflowBreakdown(
            location_id=loc.public_id,
            location_code=loc.location_code,
            location_name=loc.location_name,
            location_type=loc.location_type,
            sales_cash_in_vnd=format_signed_decimal_amount(_q2(sales_in_by_loc[loc.id])) or "0",
            purchase_cash_out_vnd=format_signed_decimal_amount(_q2(cash_out_by_loc[loc.id])) or "0",
            net_operating_cashflow_vnd=format_signed_decimal_amount(
                _q2(sales_in_by_loc[loc.id] - cash_out_by_loc[loc.id])
            )
            or "0",
            purchase_goods_value_vnd=format_decimal_amount(_q2(goods_val_by_loc[loc.id])) or "0",
            outstanding_payable_vnd=format_decimal_amount(_q2(payable_by_loc[loc.id])) or "0",
            inventory_capital_value_vnd=format_decimal_amount(_q2(inv_cap_by_loc[loc.id])) or "0",
        )
        for loc in target_locs
    ]

    return PurchasingCashflowSummaryResponse(
        source_namespace=ns,
        currency="VND",
        start_date=s_day,
        end_date=e_day,
        preset=resolved_preset,
        location_id=selected_loc.public_id if selected_loc else None,
        location_name=selected_loc.location_name if selected_loc else "Toàn hệ thống",
        can_view_all_locations=scope.has_all_access,
        sales_cash_in_vnd=format_signed_decimal_amount(tot_sales_in) or "0",
        purchase_cash_out_vnd=format_signed_decimal_amount(tot_cash_out) or "0",
        net_operating_cashflow_vnd=format_signed_decimal_amount(tot_net_cf) or "0",
        purchase_goods_value_vnd=format_decimal_amount(tot_goods_val) or "0",
        outstanding_payable_vnd=format_decimal_amount(tot_payable) or "0",
        unpaid_receipts_count=unpaid_receipts_count,
        disbursements_count=disbursements_count,
        inventory_capital_value_vnd=format_decimal_amount(tot_inv_cap) or "0",
        by_location=by_location,
        recent_disbursements=_serialize_disbursements(session, recent_disb_rows),
    )
