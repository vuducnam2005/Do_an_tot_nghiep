"""Transactional service for suppliers, terms, purchase orders, goods receipts, vendor returns, and verified cost snapshots."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import secrets
from typing import Iterable, Sequence

from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session, joinedload, object_session, selectinload

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import (
    AppServiceError,
    InsufficientStockError,
    InvalidPurchasingOperationError,
    LocationAccessDeniedError,
    PurchasingConflictError,
    PurchasingNotFoundError,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.inventory.lot_flow import (
    LotShare,
    add_lots_in_tx,
    lot_label,
    lot_stock_map,
    lots_moved_by,
)
from app.modules.inventory.lot_models import InventoryLot, InventoryLotMovement
from app.modules.inventory.lot_schemas import DocumentLotItem, ReturnedLotLine
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.models import StockBalance, StockLedgerEntry
from app.modules.inventory.service import (
    _append_ledger_and_apply_balance,
    _ensure_and_lock_balances,
    _sync_legacy_projections_for_products_in_tx,
    has_applied_cutover,
)
from app.modules.inventory.valuation import cumulative_share, value_receipt, value_supplier_return
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product
from app.modules.products.profitability import format_signed_decimal_amount, hide_cost_without_permission
from app.modules.products.repository import resolve_product_by_identifier
from app.modules.products.schemas import format_decimal_amount
from app.modules.purchasing.models import (
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseCostSnapshot,
    PurchaseOrder,
    PurchaseOrderEvent,
    PurchaseOrderLine,
    PurchaseVendorReturn,
    PurchaseVendorReturnLine,
    Supplier,
    SupplierProductTerm,
)
from app.modules.purchasing.schemas import (
    CreatePurchaseOrderRequest,
    CreateSupplierRequest,
    CreateSupplierTermRequest,
    GoodsReceiptItem,
    GoodsReceiptLineItem,
    GoodsReceiptListResponse,
    PostGoodsReceiptRequest,
    PostVendorReturnRequest,
    PurchaseCostSnapshotItem,
    PurchaseCostSnapshotListResponse,
    PurchaseOrderActionRequest,
    PurchaseOrderEventItem,
    PurchaseOrderItem,
    PurchaseOrderLineItem,
    PurchaseOrderListResponse,
    PurchasingLocationOption,
    PurchasingProductOption,
    PurchasingWorkspaceResponse,
    SupplierItem,
    SupplierListResponse,
    SupplierProductTermItem,
    SupplierTermListResponse,
    UpdateSupplierRequest,
    UpdateSupplierTermRequest,
    VendorReturnItem,
    VendorReturnLineItem,
    VendorReturnListResponse,
)
from app.modules.sales.profiles import resolve_sales_source_profile

PAYMENT_SCOPE_NOTE_VI = (
    "Hệ thống theo dõi chi tiền nhập hàng, công nợ phải trả nhà cung cấp và đối chiếu dòng tiền thực tế "
    "(Tiền thu bán hàng − Tiền chi nhập hàng), tách bạch hoàn toàn với Doanh thu thuần và Lãi gộp bán hàng."
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _gen_code(prefix: str, now: datetime) -> str:
    return f"{prefix}-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"


def _lock_key(session: Session, key_tag: str) -> None:
    digest = hashlib.sha256(key_tag.encode("utf-8")).digest()
    lock_id = int.from_bytes(digest[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock_id})


def _hash_payload(obj: object) -> str:
    encoded = json.dumps(obj, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _fmt_4dp(val: Decimal | None) -> str | None:
    if val is None:
        return None
    q = val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return format_decimal_amount(q)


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


def _require_all_locations_scope(scope: UserLocationScope) -> None:
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Quản lý hồ sơ nhà cung cấp và điều khoản mua hàng yêu cầu quyền toàn bộ chi nhánh."
        )


def _load_locations_map(
    session: Session,
    *,
    source_namespace: str,
) -> dict[int, OrgLocation]:
    rows = session.scalars(
        select(OrgLocation)
        .where(OrgLocation.source_namespace == source_namespace)
        .order_by(OrgLocation.is_system_unknown.asc(), OrgLocation.location_name.asc(), OrgLocation.id.asc())
    ).all()
    return {loc.id: loc for loc in rows}


def _resolve_purchasing_destination(
    session: Session,
    *,
    source_namespace: str,
    location_id: str,
    scope: UserLocationScope,
) -> OrgLocation:
    cleaned = location_id.strip()
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.public_id == cleaned,
        )
    )
    if loc is None:
        raise PurchasingNotFoundError("Không tìm thấy chi nhánh hoặc kho nhận hàng.")
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)
    if loc.status != "ACTIVE" or bool(loc.is_system_unknown):
        raise InvalidPurchasingOperationError(
            "Chỉ được lập đơn mua hàng vào kho hoặc cửa hàng đang hoạt động (không chọn nhóm chưa xác định)."
        )
    return loc


def _resolve_supplier(
    session: Session,
    *,
    source_namespace: str,
    supplier_id: str,
) -> Supplier:
    row = session.scalar(
        select(Supplier).where(
            Supplier.source_namespace == source_namespace,
            Supplier.public_id == supplier_id.strip(),
        )
    )
    if row is None:
        raise PurchasingNotFoundError("Không tìm thấy hồ sơ nhà cung cấp.")
    return row


def _resolve_user_names(
    session: Session,
    user_ids: Iterable[int | None],
) -> dict[int, str]:
    clean_ids = sorted({uid for uid in user_ids if uid is not None})
    if not clean_ids:
        return {}
    rows = session.scalars(select(AuthUser).where(AuthUser.id.in_(clean_ids))).all()
    return {u.id: u.display_name for u in rows}


def _supplier_to_item(
    sup: Supplier,
    *,
    active_terms_count: int = 0,
    open_pos_count: int = 0,
) -> SupplierItem:
    return SupplierItem(
        supplier_id=sup.public_id,
        supplier_code=sup.supplier_code,
        supplier_name=sup.supplier_name,
        contact_name=sup.contact_name,
        phone=sup.phone,
        email=sup.email,
        address=sup.address,
        tax_code=sup.tax_code,
        default_lead_time_days=int(sup.default_lead_time_days),
        payment_terms_days=int(sup.payment_terms_days),
        payment_terms_note=sup.payment_terms_note,
        currency=sup.currency,
        status=sup.status,  # type: ignore[arg-type]
        notes=sup.notes,
        active_terms_count=active_terms_count,
        open_pos_count=open_pos_count,
        created_at=sup.created_at,
        updated_at=sup.updated_at,
    )


def _term_to_item(
    term: SupplierProductTerm,
    *,
    sup: Supplier,
    prod: Product,
) -> SupplierProductTermItem:
    base_cost = (Decimal(term.contract_unit_price) / Decimal(term.unit_conversion_factor)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return SupplierProductTermItem(
        term_id=term.public_id,
        supplier_id=sup.public_id,
        supplier_code=sup.supplier_code,
        supplier_name=sup.supplier_name,
        product_id=prod.public_id,
        external_product_id=prod.external_product_id,
        product_code=prod.product_code,
        product_name=prod.product_name,
        category=prod.category.name if prod.category else "Chưa phân loại",
        supplier_product_code=term.supplier_product_code,
        purchase_unit=term.purchase_unit,
        base_stock_unit=term.base_stock_unit,
        unit_conversion_factor=int(term.unit_conversion_factor),
        contract_unit_price=format_decimal_amount(term.contract_unit_price) or "0.00",
        contract_base_unit_cost=format_decimal_amount(base_cost) or "0.00",
        lead_time_days=int(term.lead_time_days),
        moq_purchase_units=int(term.moq_purchase_units),
        moq_base_units=int(term.moq_purchase_units) * int(term.unit_conversion_factor),
        order_multiple_purchase_units=int(term.order_multiple_purchase_units),
        safety_stock_units=int(term.safety_stock_units) if term.safety_stock_units is not None else None,
        is_preferred=bool(term.is_preferred),
        is_active=bool(term.is_active),
        notes=term.notes,
        updated_at=term.updated_at,
    )


def _document_lots(
    session: Session, documents: Iterable[GoodsReceipt | PurchaseVendorReturn]
) -> dict[str, list[DocumentLotItem]]:
    """{ledger row of a document line: its lots}, read back from the lot movements in one query."""
    entry_ids = [ln.ledger_entry_public_id for doc in documents for ln in doc.lines if ln.ledger_entry_public_id]
    if not entry_ids:
        return {}
    today = business_today_vn()
    found: dict[str, list[DocumentLotItem]] = {}
    quantity = func.sum(InventoryLotMovement.quantity_delta)
    for entry_id, lot, moved in session.execute(
        select(StockLedgerEntry.public_id, InventoryLot, quantity)
        .join(InventoryLotMovement, InventoryLotMovement.stock_ledger_entry_id == StockLedgerEntry.id)
        .join(InventoryLot, InventoryLot.id == InventoryLotMovement.lot_id)
        .where(StockLedgerEntry.public_id.in_(entry_ids))
        .group_by(StockLedgerEntry.public_id, InventoryLot.id)
        .order_by(func.min(InventoryLotMovement.id))
    ):
        found.setdefault(entry_id, []).append(
            DocumentLotItem(
                **lot_label(lot, today),
                lot_id=lot.public_id,
                quantity=abs(int(moved)),
                remaining_quantity=int(lot.remaining_quantity),
            )
        )
    return found


def _lots_going_back(
    session: Session,
    *,
    receipt_line: GoodsReceiptLine,
    balance: StockBalance,
    quantity: int,
    chosen: list[ReturnedLotLine] | None,
    product_name: str,
) -> list[tuple[int, int]] | None:
    """Lots of a supplier return: only lots this receipt brought. None when the receipt recorded no lot at all."""
    entry_id = session.scalar(
        select(StockLedgerEntry.id).where(StockLedgerEntry.public_id == receipt_line.ledger_entry_public_id)
    )
    brought = lots_moved_by(session, [entry_id] if entry_id else [], movement_types=("LOT_RECEIPT",)).get(entry_id or 0, [])
    if not brought:
        return None
    lots = {
        lot.id: lot
        for lot in session.scalars(
            select(InventoryLot).where(InventoryLot.id.in_([s.lot_id for s in brought])).with_for_update()
        )
    }
    left = {s.lot_id: int(lots[s.lot_id].remaining_quantity) for s in brought if lots[s.lot_id].remaining_quantity > 0}
    stock = lot_stock_map(
        session,
        source_namespace=balance.source_namespace,
        location_ids=[balance.location_id],
        product_ids=[balance.product_id],
    ).get((balance.location_id, balance.product_id))
    without_lot = min(
        int(receipt_line.accepted_base_qty) - sum(s.quantity for s in brought),
        int(balance.on_hand_quantity) - (stock.tracked if stock else 0),
    )
    if chosen is None:
        kinds = len(left) + (without_lot > 0)
        if kinds == 1:
            chosen_pairs = {next(iter(left), None): quantity}
        elif quantity == sum(left.values()) + max(0, without_lot):
            return list(left.items())
        elif kinds == 0:
            chosen_pairs = {brought[0].lot_id: quantity}  # refused below: nothing of it is left
        else:
            raise AppServiceError(
                422,
                "LOT_SELECTION_REQUIRED",
                f"Phiếu nhận có nhiều lô '{product_name}'. Vui lòng chọn lô xuất trả.",
            )
    else:
        by_public_id = {lots[s.lot_id].public_id: s.lot_id for s in brought}
        if any(c.lot_id is not None and c.lot_id not in by_public_id for c in chosen):
            raise InvalidPurchasingOperationError(f"Lô được chọn của '{product_name}' không thuộc phiếu nhận này.")
        if sum(c.quantity for c in chosen) != quantity or len({c.lot_id for c in chosen}) != len(chosen):
            raise AppServiceError(
                422, "LOT_ALLOCATION_TOTAL_MISMATCH", f"Tổng số lượng các lô của '{product_name}' phải bằng số lượng trả."
            )
        chosen_pairs = {by_public_id[c.lot_id] if c.lot_id else None: c.quantity for c in chosen}
    if chosen_pairs.get(None, 0) > max(0, without_lot):
        raise PurchasingConflictError(
            f"'{product_name}' chỉ còn {max(0, without_lot)} đơn vị chưa ghi lô của phiếu nhận này.",
            error_code="LOT_NOT_AVAILABLE",
        )
    return [(lot_id, n) for lot_id, n in chosen_pairs.items() if lot_id is not None]


def _receipt_to_item(
    grn: GoodsReceipt,
    *,
    lots: dict[str, list[DocumentLotItem]],
    po_map: dict[int, PurchaseOrder],
    sup_map: dict[int, Supplier],
    loc_map: dict[int, OrgLocation],
    prod_map: dict[int, Product],
    actors: dict[int, str],
    idempotent_replay: bool = False,
) -> GoodsReceiptItem:
    po = po_map.get(grn.purchase_order_id)
    sup = sup_map.get(grn.supplier_id)
    loc = loc_map.get(grn.destination_location_id)
    lines: list[GoodsReceiptLineItem] = []
    for gl in grn.lines:
        prod = prod_map.get(gl.product_id)
        returnable_rem = max(0, int(gl.accepted_base_qty) - int(gl.returned_base_qty))
        lines.append(
            GoodsReceiptLineItem(
                product_id=prod.public_id if prod else "",
                external_product_id=prod.external_product_id if prod else str(gl.product_id),
                product_code=prod.product_code if prod else None,
                product_name=prod.product_name if prod else str(gl.product_id),
                purchase_unit=gl.purchase_unit,
                base_stock_unit=gl.base_stock_unit,
                unit_conversion_factor=int(gl.unit_conversion_factor),
                accepted_base_qty=int(gl.accepted_base_qty),
                damaged_base_qty=int(gl.damaged_base_qty),
                shortage_base_qty=int(gl.shortage_base_qty),
                close_discrepancy_qty=int(gl.close_discrepancy_qty),
                returned_base_qty=int(gl.returned_base_qty),
                returnable_remaining_base_qty=returnable_rem,
                po_unit_cost_base_snapshot=_fmt_4dp(gl.po_unit_cost_base_snapshot) or "0.00",
                actual_unit_price_purchase=format_decimal_amount(gl.actual_unit_price_purchase) or "0.00",
                landed_extra_cost_amount=format_decimal_amount(gl.landed_extra_cost_amount) or "0.00",
                actual_unit_cost_base=_fmt_4dp(gl.actual_unit_cost_base) or "0.00",
                actual_line_total_cost=format_decimal_amount(gl.actual_line_total_cost) or "0.00",
                discrepancy_note=gl.discrepancy_note,
                ledger_entry_public_id=gl.ledger_entry_public_id,
                lots=lots.get(gl.ledger_entry_public_id or "", []),
            )
        )
    from app.modules.purchasing.cashflow_service import compute_receipt_remaining_payable

    rem_payable = compute_receipt_remaining_payable(grn)
    return GoodsReceiptItem(
        receipt_id=grn.public_id,
        receipt_code=grn.receipt_code,
        purchase_order_id=po.public_id if po else "",
        po_code=po.po_code if po else str(grn.purchase_order_id),
        supplier_id=sup.public_id if sup else "",
        supplier_name=sup.supplier_name if sup else str(grn.supplier_id),
        destination_location_id=loc.public_id if loc else "",
        destination_location_name=loc.location_name if loc else str(grn.destination_location_id),
        status="POSTED",
        supplier_delivery_ref=grn.supplier_delivery_ref,
        total_accepted_base_qty=int(grn.total_accepted_base_qty),
        total_damaged_base_qty=int(grn.total_damaged_base_qty),
        total_shortage_base_qty=int(grn.total_shortage_base_qty),
        total_actual_cost_amount=format_decimal_amount(grn.total_actual_cost_amount) or "0.00",
        paid_amount_vnd=format_decimal_amount(grn.paid_amount_vnd) or "0.00",
        returned_credit_amount_vnd=format_decimal_amount(grn.returned_credit_amount_vnd) or "0.00",
        remaining_payable_vnd=format_decimal_amount(rem_payable) or "0.00",
        payment_due_date=grn.payment_due_date,
        payment_settlement_status=grn.payment_settlement_status,  # type: ignore[arg-type]
        note=grn.note,
        received_by_display_name=actors.get(grn.received_by_user_id, "Nhân viên kho"),
        received_at=grn.received_at,
        idempotent_replay=idempotent_replay,
        lines=lines,
    )


def _vret_to_item(
    vret: PurchaseVendorReturn,
    *,
    lots: dict[str, list[DocumentLotItem]],
    grn_map: dict[int, GoodsReceipt],
    po_map: dict[int, PurchaseOrder],
    sup_map: dict[int, Supplier],
    loc_map: dict[int, OrgLocation],
    prod_map: dict[int, Product],
    actors: dict[int, str],
    idempotent_replay: bool = False,
) -> VendorReturnItem:
    grn = grn_map.get(vret.goods_receipt_id)
    po = po_map.get(vret.purchase_order_id)
    sup = sup_map.get(vret.supplier_id)
    loc = loc_map.get(vret.location_id)
    lines: list[VendorReturnLineItem] = []
    for vl in vret.lines:
        prod = prod_map.get(vl.product_id)
        lines.append(
            VendorReturnLineItem(
                product_id=prod.public_id if prod else "",
                external_product_id=prod.external_product_id if prod else str(vl.product_id),
                product_code=prod.product_code if prod else None,
                product_name=prod.product_name if prod else str(vl.product_id),
                return_base_qty=int(vl.return_base_qty),
                unit_cost_base=_fmt_4dp(vl.unit_cost_base) or "0.00",
                reversed_cost_amount=format_decimal_amount(vl.reversed_cost_amount) or "0.00",
                inventory_value_amount=format_decimal_amount(vl.inventory_value_amount),
                cost_difference_amount=format_signed_decimal_amount(vl.cost_difference_amount),
                line_reason=vl.line_reason,
                ledger_entry_public_id=vl.ledger_entry_public_id,
                lots=lots.get(vl.ledger_entry_public_id, []),
            )
        )
    # Returns posted before migration 20261231_0064 did not record these two amounts.
    recorded = all(vl.inventory_value_amount is not None for vl in vret.lines)
    return VendorReturnItem(
        return_id=vret.public_id,
        return_code=vret.return_code,
        goods_receipt_id=grn.public_id if grn else "",
        receipt_code=grn.receipt_code if grn else str(vret.goods_receipt_id),
        purchase_order_id=po.public_id if po else "",
        po_code=po.po_code if po else str(vret.purchase_order_id),
        supplier_id=sup.public_id if sup else "",
        supplier_name=sup.supplier_name if sup else str(vret.supplier_id),
        location_id=loc.public_id if loc else "",
        location_name=loc.location_name if loc else str(vret.location_id),
        status="POSTED",
        reason=vret.reason,
        total_returned_base_qty=int(vret.total_returned_base_qty),
        total_reversed_cost_amount=format_decimal_amount(vret.total_reversed_cost_amount) or "0.00",
        total_inventory_value_amount=(
            format_decimal_amount(sum(vl.inventory_value_amount for vl in vret.lines)) if recorded else None
        ),
        total_cost_difference_amount=(
            format_signed_decimal_amount(sum(vl.cost_difference_amount for vl in vret.lines)) if recorded else None
        ),
        payment_settlement_status="UNTRACKED_NO_AP_SCOPE",
        created_by_display_name=actors.get(vret.created_by_user_id, "Quản lý"),
        returned_at=vret.returned_at,
        idempotent_replay=idempotent_replay,
        lines=lines,
    )


def _po_to_item(
    po: PurchaseOrder,
    *,
    sup_map: dict[int, Supplier],
    loc_map: dict[int, OrgLocation],
    prod_map: dict[int, Product],
    actors: dict[int, str],
    vret_by_po: dict[int, list[PurchaseVendorReturn]],
    today_utc: date,
    idempotent_replay: bool = False,
) -> PurchaseOrderItem:
    sup = sup_map.get(po.supplier_id)
    loc = loc_map.get(po.destination_location_id)
    is_open = po.status in ("APPROVED", "PARTIALLY_RECEIVED")
    is_overdue = is_open and po.expected_delivery_date < today_utc
    days_overdue = (today_utc - po.expected_delivery_date).days if is_overdue else 0

    lines: list[PurchaseOrderLineItem] = []
    tot_ord_base = 0
    tot_recv_base = 0
    tot_rem_base = 0
    for ln in po.lines:
        prod = prod_map.get(ln.product_id)
        tot_ord_base += int(ln.ordered_base_qty)
        tot_recv_base += int(ln.received_accepted_base_qty)
        tot_rem_base += int(ln.remaining_base_qty)
        lines.append(
            PurchaseOrderLineItem(
                product_id=prod.public_id if prod else "",
                external_product_id=prod.external_product_id if prod else str(ln.product_id),
                product_code=prod.product_code if prod else None,
                product_name=prod.product_name if prod else str(ln.product_id),
                purchase_unit=ln.purchase_unit,
                base_stock_unit=ln.base_stock_unit,
                unit_conversion_factor=int(ln.unit_conversion_factor),
                ordered_purchase_qty=int(ln.ordered_purchase_qty),
                ordered_base_qty=int(ln.ordered_base_qty),
                po_unit_price_purchase=format_decimal_amount(ln.po_unit_price_purchase) or "0.00",
                po_unit_cost_base=_fmt_4dp(ln.po_unit_cost_base) or "0.00",
                line_ordered_amount=format_decimal_amount(ln.line_ordered_amount) or "0.00",
                lead_time_days_snapshot=int(ln.lead_time_days_snapshot),
                moq_purchase_units_snapshot=int(ln.moq_purchase_units_snapshot),
                received_accepted_base_qty=int(ln.received_accepted_base_qty),
                damaged_at_receipt_base_qty=int(ln.damaged_at_receipt_base_qty),
                shortage_at_receipt_base_qty=int(ln.shortage_at_receipt_base_qty),
                closed_unfulfilled_base_qty=int(ln.closed_unfulfilled_base_qty),
                remaining_base_qty=int(ln.remaining_base_qty),
                returned_to_vendor_base_qty=int(ln.returned_to_vendor_base_qty),
                expiry_required=bool(prod and prod.expiry_required),
                line_note=ln.line_note,
            )
        )

    po_map = {po.id: po}
    grn_map = {g.id: g for g in po.receipts}
    session = object_session(po)
    lots = _document_lots(session, [*po.receipts, *vret_by_po.get(po.id, [])]) if session is not None else {}
    receipt_items = [
        _receipt_to_item(
            grn,
            lots=lots,
            po_map=po_map,
            sup_map=sup_map,
            loc_map=loc_map,
            prod_map=prod_map,
            actors=actors,
        )
        for grn in po.receipts
    ]
    vret_items = [
        _vret_to_item(
            vret,
            lots=lots,
            grn_map=grn_map,
            po_map=po_map,
            sup_map=sup_map,
            loc_map=loc_map,
            prod_map=prod_map,
            actors=actors,
        )
        for vret in vret_by_po.get(po.id, [])
    ]
    event_items = [
        PurchaseOrderEventItem(
            event_id=ev.public_id,
            event_type=ev.event_type,  # type: ignore[arg-type]
            from_status=ev.from_status,
            to_status=ev.to_status,
            reference_code=ev.reference_code,
            note=ev.note,
            actor_display_name=actors.get(ev.actor_user_id, "Hệ thống") if ev.actor_user_id else "Hệ thống",
            created_at=ev.created_at,
        )
        for ev in po.events
    ]

    return PurchaseOrderItem(
        purchase_order_id=po.public_id,
        po_code=po.po_code,
        supplier_id=sup.public_id if sup else "",
        supplier_code=sup.supplier_code if sup else "",
        supplier_name=sup.supplier_name if sup else str(po.supplier_id),
        destination_location_id=loc.public_id if loc else "",
        destination_location_code=loc.location_code if loc else "",
        destination_location_name=loc.location_name if loc else str(po.destination_location_id),
        status=po.status,  # type: ignore[arg-type]
        order_date=po.order_date,
        expected_delivery_date=po.expected_delivery_date,
        is_overdue=is_overdue,
        days_overdue=max(0, days_overdue),
        currency=po.currency,
        over_receipt_policy="STRICT_NO_OVER_RECEIPT",
        payment_settlement_status=po.payment_settlement_status,  # type: ignore[arg-type]
        payment_terms_days_snapshot=int(po.payment_terms_days_snapshot),
        total_ordered_amount=format_decimal_amount(po.total_ordered_amount) or "0.00",
        total_received_actual_amount=format_decimal_amount(po.total_received_actual_amount) or "0.00",
        total_ordered_base_units=tot_ord_base,
        total_received_base_units=tot_recv_base,
        total_remaining_base_units=tot_rem_base,
        note=po.note,
        cancel_or_close_reason=po.cancel_or_close_reason,
        created_by_display_name=actors.get(po.created_by_user_id, "Quản lý"),
        submitted_by_display_name=actors.get(po.submitted_by_user_id) if po.submitted_by_user_id else None,
        approved_by_display_name=actors.get(po.approved_by_user_id) if po.approved_by_user_id else None,
        closed_by_display_name=actors.get(po.closed_by_user_id) if po.closed_by_user_id else None,
        cancelled_by_display_name=actors.get(po.cancelled_by_user_id) if po.cancelled_by_user_id else None,
        submitted_at=po.submitted_at,
        approved_at=po.approved_at,
        completed_at=po.completed_at,
        closed_at=po.closed_at,
        cancelled_at=po.cancelled_at,
        created_at=po.created_at,
        idempotent_replay=idempotent_replay,
        lines=lines,
        receipts=receipt_items,
        vendor_returns=vret_items,
        events=event_items,
    )


def _hydrate_and_serialize_pos(
    session: Session,
    *,
    source_namespace: str,
    pos: Sequence[PurchaseOrder],
    idempotent_replay_id: int | None = None,
) -> list[PurchaseOrderItem]:
    if not pos:
        return []
    loc_map = _load_locations_map(session, source_namespace=source_namespace)
    sup_ids = sorted({po.supplier_id for po in pos})
    sup_map = {
        s.id: s
        for s in session.scalars(select(Supplier).where(Supplier.id.in_(sup_ids))).all()
    }
    po_ids = [po.id for po in pos]
    vrets = (
        session.scalars(
            select(PurchaseVendorReturn)
            .options(selectinload(PurchaseVendorReturn.lines))
            .where(PurchaseVendorReturn.purchase_order_id.in_(po_ids))
            .order_by(PurchaseVendorReturn.returned_at.desc(), PurchaseVendorReturn.id.desc())
        )
        .unique()
        .all()
    )
    vret_by_po: dict[int, list[PurchaseVendorReturn]] = {}
    for vr in vrets:
        vret_by_po.setdefault(vr.purchase_order_id, []).append(vr)

    prod_ids = (
        {ln.product_id for po in pos for ln in po.lines}
        | {gl.product_id for po in pos for g in po.receipts for gl in g.lines}
        | {vl.product_id for vr in vrets for vl in vr.lines}
    )
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    actor_ids: list[int | None] = []
    for po in pos:
        actor_ids.extend(
            [
                po.created_by_user_id,
                po.submitted_by_user_id,
                po.approved_by_user_id,
                po.closed_by_user_id,
                po.cancelled_by_user_id,
            ]
        )
        for ev in po.events:
            actor_ids.append(ev.actor_user_id)
        for grn in po.receipts:
            actor_ids.append(grn.received_by_user_id)
    for vr in vrets:
        actor_ids.append(vr.created_by_user_id)
    actors = _resolve_user_names(session, actor_ids)
    today_utc = vietnam_date(_utc_now())

    return [
        _po_to_item(
            po,
            sup_map=sup_map,
            loc_map=loc_map,
            prod_map=prod_map,
            actors=actors,
            vret_by_po=vret_by_po,
            today_utc=today_utc,
            idempotent_replay=(idempotent_replay_id is not None and po.id == idempotent_replay_id),
        )
        for po in pos
    ]


@hide_cost_without_permission
def get_purchasing_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> PurchasingWorkspaceResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    loc_map = _load_locations_map(session, source_namespace=ns)

    permitted_locs = [
        PurchasingLocationOption(
            location_id=loc.public_id,
            location_code=loc.location_code,
            location_name=loc.location_name,
            location_type=loc.location_type,
        )
        for loc in loc_map.values()
        if loc.status == "ACTIVE"
        and not bool(loc.is_system_unknown)
        and (scope.has_all_access or loc.id in scope.allowed_location_ids)
    ]

    prod_rows = (
        session.scalars(
            select(Product)
            .options(joinedload(Product.category))
            .where(Product.source_namespace == ns, Product.status == "ACTIVE")
            .order_by(Product.product_name.asc(), Product.id.asc())
        )
        .unique()
        .all()
    )
    pref_terms_rows = session.execute(
        select(SupplierProductTerm, Supplier)
        .join(Supplier, Supplier.id == SupplierProductTerm.supplier_id)
        .where(
            SupplierProductTerm.source_namespace == ns,
            SupplierProductTerm.is_active.is_(True),
            Supplier.status == "ACTIVE",
        )
        .order_by(SupplierProductTerm.is_preferred.desc(), SupplierProductTerm.id.asc())
    ).all()
    pref_by_pid: dict[int, tuple[SupplierProductTerm, Supplier]] = {}
    for term_row, sup_row in pref_terms_rows:
        pref_by_pid.setdefault(term_row.product_id, (term_row, sup_row))

    products = []
    for p in prod_rows:
        pref = pref_by_pid.get(p.id)
        pref_base_cost: str | None = None
        if pref is not None:
            t_row = pref[0]
            conv = max(1, int(t_row.unit_conversion_factor))
            pref_base_cost = format_decimal_amount(
                (Decimal(t_row.contract_unit_price) / Decimal(conv)).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            )
        products.append(
            PurchasingProductOption(
                product_id=p.public_id,
                external_product_id=p.external_product_id,
                product_code=p.product_code,
                product_name=p.product_name,
                category=p.category.name if p.category else "Chưa phân loại",
                base_unit=(p.unit or "đơn vị").strip() or "đơn vị",
                default_purchase_unit=p.purchase_unit,
                # Without a purchase unit the factor only describes a pack SKU's content; one received pack is one pack.
                default_conversion_factor=int(p.unit_conversion_factor) if p.purchase_unit and p.unit_conversion_factor else 1,
                selling_price=format_decimal_amount(p.selling_price),
                reference_cost_price=format_decimal_amount(p.cost_price),
                preferred_supplier_id=pref[1].public_id if pref is not None else None,
                preferred_supplier_name=pref[1].supplier_name if pref is not None else None,
                preferred_contract_unit_cost=pref_base_cost,
                expiry_required=bool(p.expiry_required),
                reorder_point=p.reorder_point,
            )
        )

    active_sup_cnt = int(
        session.scalar(
            select(func.count(Supplier.id)).where(
                Supplier.source_namespace == ns, Supplier.status == "ACTIVE"
            )
        )
        or 0
    )
    active_term_cnt = int(
        session.scalar(
            select(func.count(SupplierProductTerm.id)).where(
                SupplierProductTerm.source_namespace == ns,
                SupplierProductTerm.is_active.is_(True),
            )
        )
        or 0
    )
    replenish_ready_cnt = int(
        session.scalar(
            select(func.count(func.distinct(SupplierProductTerm.product_id))).where(
                SupplierProductTerm.source_namespace == ns,
                SupplierProductTerm.is_active.is_(True),
            )
        )
        or 0
    )

    po_filters = [PurchaseOrder.source_namespace == ns]
    grn_filters = [GoodsReceipt.source_namespace == ns]
    vret_filters = [PurchaseVendorReturn.source_namespace == ns]
    bal_filters = [StockBalance.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        po_filters.append(PurchaseOrder.destination_location_id.in_(scope.allowed_location_ids))
        grn_filters.append(GoodsReceipt.destination_location_id.in_(scope.allowed_location_ids))
        vret_filters.append(PurchaseVendorReturn.location_id.in_(scope.allowed_location_ids))
        bal_filters.append(StockBalance.location_id.in_(scope.allowed_location_ids))

    today_utc = vietnam_date(_utc_now())
    po_rows = session.scalars(select(PurchaseOrder).where(*po_filters)).all()
    draft_sub_cnt = sum(1 for p in po_rows if p.status in ("DRAFT", "SUBMITTED"))
    app_part_cnt = sum(1 for p in po_rows if p.status in ("APPROVED", "PARTIALLY_RECEIVED"))
    overdue_cnt = sum(
        1
        for p in po_rows
        if p.status in ("APPROVED", "PARTIALLY_RECEIVED") and p.expected_delivery_date < today_utc
    )

    tot_grn = int(session.scalar(select(func.count(GoodsReceipt.id)).where(*grn_filters)) or 0)
    tot_vret = int(
        session.scalar(select(func.count(PurchaseVendorReturn.id)).where(*vret_filters)) or 0
    )
    bal_stats = session.execute(
        select(
            func.coalesce(func.sum(StockBalance.pending_po_inbound_quantity), 0),
            func.count(StockBalance.id).filter(StockBalance.verified_costed_quantity > 0),
        ).where(*bal_filters)
    ).one()

    return PurchasingWorkspaceResponse(
        source_namespace=ns,
        ledger_active=has_applied_cutover(session, source_namespace=ns),
        payment_settlement_status="UNTRACKED_NO_AP_SCOPE",
        payment_scope_note_vi=PAYMENT_SCOPE_NOTE_VI,
        locations=permitted_locs,
        products=products,
        active_suppliers_count=active_sup_cnt,
        active_terms_count=active_term_cnt,
        draft_or_submitted_pos_count=draft_sub_cnt,
        approved_or_partial_pos_count=app_part_cnt,
        overdue_pos_count=overdue_cnt,
        pending_po_inbound_units=int(bal_stats[0] or 0),
        total_receipts_count=tot_grn,
        total_vendor_returns_count=tot_vret,
        replenishment_ready_products_count=replenish_ready_cnt,
        verified_cost_pairs_count=int(bal_stats[1] or 0),
    )


def list_suppliers(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    q: str | None = None,
    status_filter: str | None = None,
) -> SupplierListResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    _resolve_scope(session, current_user=current_user, source_namespace=ns)

    conds = [Supplier.source_namespace == ns]
    if status_filter and status_filter in ("ACTIVE", "INACTIVE"):
        conds.append(Supplier.status == status_filter)
    if q and q.strip():
        pat = f"%{q.strip()}%"
        conds.append(
            or_(
                Supplier.supplier_code.ilike(pat),
                Supplier.supplier_name.ilike(pat),
                Supplier.contact_name.ilike(pat),
            )
        )
    rows = session.scalars(
        select(Supplier).where(*conds).order_by(Supplier.status.asc(), Supplier.supplier_name.asc())
    ).all()
    sup_ids = [s.id for s in rows]
    terms_cnt: dict[int, int] = {}
    pos_cnt: dict[int, int] = {}
    if sup_ids:
        for sid, cnt in session.execute(
            select(SupplierProductTerm.supplier_id, func.count(SupplierProductTerm.id))
            .where(SupplierProductTerm.supplier_id.in_(sup_ids), SupplierProductTerm.is_active.is_(True))
            .group_by(SupplierProductTerm.supplier_id)
        ).all():
            terms_cnt[int(sid)] = int(cnt or 0)
        for sid, cnt in session.execute(
            select(PurchaseOrder.supplier_id, func.count(PurchaseOrder.id))
            .where(
                PurchaseOrder.supplier_id.in_(sup_ids),
                PurchaseOrder.status.in_(("DRAFT", "SUBMITTED", "APPROVED", "PARTIALLY_RECEIVED")),
            )
            .group_by(PurchaseOrder.supplier_id)
        ).all():
            pos_cnt[int(sid)] = int(cnt or 0)

    items = [
        _supplier_to_item(
            s,
            active_terms_count=terms_cnt.get(s.id, 0),
            open_pos_count=pos_cnt.get(s.id, 0),
        )
        for s in rows
    ]
    return SupplierListResponse(items=items, total=len(items))


def get_supplier_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    supplier_id: str,
) -> SupplierItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    _resolve_scope(session, current_user=current_user, source_namespace=ns)
    sup = _resolve_supplier(session, source_namespace=ns, supplier_id=supplier_id)
    terms_cnt = int(
        session.scalar(
            select(func.count(SupplierProductTerm.id)).where(
                SupplierProductTerm.supplier_id == sup.id,
                SupplierProductTerm.is_active.is_(True),
            )
        )
        or 0
    )
    open_pos_cnt = int(
        session.scalar(
            select(func.count(PurchaseOrder.id)).where(
                PurchaseOrder.supplier_id == sup.id,
                PurchaseOrder.status.in_(("DRAFT", "SUBMITTED", "APPROVED", "PARTIALLY_RECEIVED")),
            )
        )
        or 0
    )
    return _supplier_to_item(sup, active_terms_count=terms_cnt, open_pos_count=open_pos_cnt)


def create_supplier(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateSupplierRequest,
) -> SupplierItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    _require_all_locations_scope(scope)

    existing = session.scalar(
        select(Supplier).where(
            Supplier.source_namespace == ns,
            Supplier.supplier_code == payload.supplier_code,
        )
    )
    if existing is not None:
        raise PurchasingConflictError(
            f"Mã nhà cung cấp '{payload.supplier_code}' đã tồn tại.",
            error_code="SUPPLIER_CODE_EXISTS",
        )

    now = _utc_now()
    sup = Supplier(
        public_id=_gen_id("sup"),
        source_namespace=ns,
        supplier_code=payload.supplier_code,
        supplier_name=payload.supplier_name,
        contact_name=payload.contact_name,
        phone=payload.phone,
        email=payload.email,
        address=payload.address,
        tax_code=payload.tax_code,
        default_lead_time_days=payload.default_lead_time_days,
        payment_terms_days=payload.payment_terms_days,
        payment_terms_note=payload.payment_terms_note,
        currency="VND",
        status="ACTIVE",
        notes=payload.notes,
        created_by_user_id=current_user.id,
        updated_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(sup)
    session.commit()
    session.refresh(sup)
    return _supplier_to_item(sup)


def update_supplier(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    supplier_id: str,
    payload: UpdateSupplierRequest,
) -> SupplierItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    _require_all_locations_scope(scope)

    sup = session.scalar(
        select(Supplier)
        .where(Supplier.source_namespace == ns, Supplier.public_id == supplier_id.strip())
        .with_for_update()
    )
    if sup is None:
        raise PurchasingNotFoundError("Không tìm thấy hồ sơ nhà cung cấp.")

    if payload.supplier_name is not None:
        sup.supplier_name = payload.supplier_name
    if payload.contact_name is not None:
        sup.contact_name = payload.contact_name
    if payload.phone is not None:
        sup.phone = payload.phone
    if payload.email is not None:
        sup.email = payload.email
    if payload.address is not None:
        sup.address = payload.address
    if payload.tax_code is not None:
        sup.tax_code = payload.tax_code
    if payload.default_lead_time_days is not None:
        sup.default_lead_time_days = payload.default_lead_time_days
    if payload.payment_terms_days is not None:
        sup.payment_terms_days = payload.payment_terms_days
    if payload.payment_terms_note is not None:
        sup.payment_terms_note = payload.payment_terms_note
    if payload.status is not None:
        sup.status = payload.status
    if payload.notes is not None:
        sup.notes = payload.notes
    sup.updated_by_user_id = current_user.id
    sup.updated_at = _utc_now()
    session.commit()
    return get_supplier_detail(
        session, settings=settings, current_user=current_user, supplier_id=sup.public_id
    )


@hide_cost_without_permission
def list_supplier_terms(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    supplier_id: str | None = None,
    product_id: str | None = None,
    active_only: bool = False,
) -> SupplierTermListResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    _resolve_scope(session, current_user=current_user, source_namespace=ns)

    conds = [SupplierProductTerm.source_namespace == ns]
    if active_only:
        conds.append(SupplierProductTerm.is_active.is_(True))
    if supplier_id and supplier_id.strip():
        sup = _resolve_supplier(session, source_namespace=ns, supplier_id=supplier_id)
        conds.append(SupplierProductTerm.supplier_id == sup.id)
    if product_id and product_id.strip():
        prod = resolve_product_by_identifier(
            session, source_namespace=ns, product_ref=product_id.strip()
        )
        conds.append(SupplierProductTerm.product_id == prod.id)

    rows = (
        session.execute(
            select(SupplierProductTerm, Supplier, Product)
            .join(Supplier, Supplier.id == SupplierProductTerm.supplier_id)
            .join(Product, Product.id == SupplierProductTerm.product_id)
            .options(joinedload(Product.category))
            .where(*conds)
            .order_by(
                SupplierProductTerm.is_active.desc(),
                SupplierProductTerm.is_preferred.desc(),
                Supplier.supplier_name.asc(),
                Product.product_name.asc(),
            )
        )
        .unique()
        .all()
    )
    items = [_term_to_item(t, sup=s, prod=p) for t, s, p in rows]
    return SupplierTermListResponse(items=items, total=len(items))


def _clear_other_preferred_terms(
    session: Session,
    *,
    source_namespace: str,
    product_id: int,
    exclude_term_id: int | None,
) -> None:
    _lock_key(session, f"spt_pref:{source_namespace}:{product_id}")
    conds = [
        SupplierProductTerm.source_namespace == source_namespace,
        SupplierProductTerm.product_id == product_id,
        SupplierProductTerm.is_preferred.is_(True),
    ]
    if exclude_term_id is not None:
        conds.append(SupplierProductTerm.id != exclude_term_id)
    prev_rows = session.scalars(select(SupplierProductTerm).where(*conds)).all()
    for prev in prev_rows:
        prev.is_preferred = False
    if prev_rows:
        session.flush()


def create_supplier_term(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateSupplierTermRequest,
) -> SupplierProductTermItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    _require_all_locations_scope(scope)

    sup = _resolve_supplier(session, source_namespace=ns, supplier_id=payload.supplier_id)
    if sup.status != "ACTIVE":
        raise InvalidPurchasingOperationError("Nhà cung cấp đang ngừng giao dịch nên chưa thể gán điều khoản.")

    prod = resolve_product_by_identifier(
        session, source_namespace=ns, product_ref=payload.product_id.strip()
    )
    if prod.status != "ACTIVE":
        raise InvalidPurchasingOperationError("Chỉ cấu hình điều khoản cung ứng cho sản phẩm đang hoạt động.")

    dup = session.scalar(
        select(SupplierProductTerm).where(
            SupplierProductTerm.source_namespace == ns,
            SupplierProductTerm.supplier_id == sup.id,
            SupplierProductTerm.product_id == prod.id,
        )
    )
    if dup is not None:
        raise PurchasingConflictError(
            "Đã có điều khoản cung ứng giữa nhà cung cấp và sản phẩm này; vui lòng cập nhật điều khoản hiện có.",
            error_code="SUPPLIER_TERM_EXISTS",
        )

    if payload.is_preferred and payload.is_active:
        _clear_other_preferred_terms(
            session, source_namespace=ns, product_id=prod.id, exclude_term_id=None
        )

    now = _utc_now()
    base_unit = payload.base_stock_unit or (prod.unit or "đơn vị").strip() or "đơn vị"
    term = SupplierProductTerm(
        public_id=_gen_id("spt"),
        source_namespace=ns,
        supplier_id=sup.id,
        product_id=prod.id,
        supplier_product_code=payload.supplier_product_code,
        purchase_unit=payload.purchase_unit,
        base_stock_unit=base_unit,
        unit_conversion_factor=payload.unit_conversion_factor,
        contract_unit_price=payload.contract_unit_price,
        lead_time_days=payload.lead_time_days,
        moq_purchase_units=payload.moq_purchase_units,
        order_multiple_purchase_units=payload.order_multiple_purchase_units,
        safety_stock_units=payload.safety_stock_units,
        is_preferred=payload.is_preferred,
        is_active=payload.is_active,
        notes=payload.notes,
        created_by_user_id=current_user.id,
        updated_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(term)
    session.commit()
    session.refresh(term)
    return _term_to_item(term, sup=sup, prod=prod)


def update_supplier_term(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    term_id: str,
    payload: UpdateSupplierTermRequest,
) -> SupplierProductTermItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    _require_all_locations_scope(scope)

    term = session.scalar(
        select(SupplierProductTerm)
        .where(
            SupplierProductTerm.source_namespace == ns,
            SupplierProductTerm.public_id == term_id.strip(),
        )
        .with_for_update()
    )
    if term is None:
        raise PurchasingNotFoundError("Không tìm thấy điều khoản cung ứng sản phẩm.")

    next_pref = term.is_preferred if payload.is_preferred is None else payload.is_preferred
    next_active = term.is_active if payload.is_active is None else payload.is_active
    if next_pref and next_active:
        _clear_other_preferred_terms(
            session, source_namespace=ns, product_id=term.product_id, exclude_term_id=term.id
        )

    if payload.supplier_product_code is not None:
        term.supplier_product_code = payload.supplier_product_code
    if payload.purchase_unit is not None:
        term.purchase_unit = payload.purchase_unit
    if payload.base_stock_unit is not None:
        term.base_stock_unit = payload.base_stock_unit
    if payload.unit_conversion_factor is not None:
        term.unit_conversion_factor = payload.unit_conversion_factor
    if payload.contract_unit_price is not None:
        term.contract_unit_price = payload.contract_unit_price
    if payload.lead_time_days is not None:
        term.lead_time_days = payload.lead_time_days
    if payload.moq_purchase_units is not None:
        term.moq_purchase_units = payload.moq_purchase_units
    if payload.order_multiple_purchase_units is not None:
        term.order_multiple_purchase_units = payload.order_multiple_purchase_units
    if payload.clear_safety_stock:
        term.safety_stock_units = None
    elif payload.safety_stock_units is not None:
        term.safety_stock_units = payload.safety_stock_units
    if payload.is_preferred is not None:
        term.is_preferred = payload.is_preferred
    if payload.is_active is not None:
        term.is_active = payload.is_active
    if payload.notes is not None:
        term.notes = payload.notes
    term.updated_by_user_id = current_user.id
    term.updated_at = _utc_now()
    session.commit()

    sup = session.scalar(select(Supplier).where(Supplier.id == term.supplier_id))
    prod = (
        session.scalars(
            select(Product).options(joinedload(Product.category)).where(Product.id == term.product_id)
        )
        .unique()
        .one()
    )
    assert sup is not None
    return _term_to_item(term, sup=sup, prod=prod)


@hide_cost_without_permission
def list_purchase_orders(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    status_filter: str | None = None,
    location_id: str | None = None,
    supplier_id: str | None = None,
) -> PurchaseOrderListResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    conds = [PurchaseOrder.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        conds.append(PurchaseOrder.destination_location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise PurchasingNotFoundError("Không tìm thấy đơn vị kho.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        conds.append(PurchaseOrder.destination_location_id == loc.id)
    if supplier_id and supplier_id.strip():
        sup = _resolve_supplier(session, source_namespace=ns, supplier_id=supplier_id)
        conds.append(PurchaseOrder.supplier_id == sup.id)
    if status_filter and status_filter in (
        "DRAFT",
        "SUBMITTED",
        "APPROVED",
        "PARTIALLY_RECEIVED",
        "RECEIVED",
        "CLOSED",
        "CANCELLED",
    ):
        conds.append(PurchaseOrder.status == status_filter)

    pos = (
        session.scalars(
            select(PurchaseOrder)
            .options(
                selectinload(PurchaseOrder.lines),
                selectinload(PurchaseOrder.events),
                selectinload(PurchaseOrder.receipts).selectinload(GoodsReceipt.lines),
            )
            .where(*conds)
            .order_by(PurchaseOrder.created_at.desc(), PurchaseOrder.id.desc())
            .limit(80)
        )
        .unique()
        .all()
    )
    items = _hydrate_and_serialize_pos(session, source_namespace=ns, pos=pos)
    return PurchaseOrderListResponse(items=items, total=len(items))


@hide_cost_without_permission
def get_purchase_order_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    po_id: str,
) -> PurchaseOrderItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    po = (
        session.scalars(
            select(PurchaseOrder)
            .options(
                selectinload(PurchaseOrder.lines),
                selectinload(PurchaseOrder.events),
                selectinload(PurchaseOrder.receipts).selectinload(GoodsReceipt.lines),
            )
            .where(PurchaseOrder.source_namespace == ns, PurchaseOrder.public_id == po_id.strip())
        )
        .unique()
        .first()
    )
    if po is None:
        raise PurchasingNotFoundError("Không tìm thấy đơn mua hàng.")
    loc = session.scalar(select(OrgLocation).where(OrgLocation.id == po.destination_location_id))
    if loc is not None and scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    return _hydrate_and_serialize_pos(session, source_namespace=ns, pos=[po])[0]


def create_purchase_order(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreatePurchaseOrderRequest,
) -> PurchaseOrderItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    sup = _resolve_supplier(session, source_namespace=ns, supplier_id=payload.supplier_id)
    if sup.status != "ACTIVE":
        raise InvalidPurchasingOperationError("Nhà cung cấp đã ngừng hoạt động, không thể lập đơn mua mới.")

    loc = _resolve_purchasing_destination(
        session, source_namespace=ns, location_id=payload.destination_location_id, scope=scope
    )

    now = _utc_now()
    order_dt = payload.order_date or vietnam_date(now)
    if payload.expected_delivery_date is not None and payload.expected_delivery_date < order_dt:
        raise InvalidPurchasingOperationError("Ngày dự kiến giao hàng không được nhỏ hơn ngày lập đơn.")

    req_hash = _hash_payload(
        {
            "supplier_id": sup.public_id,
            "destination_location_id": loc.public_id,
            "order_date": order_dt.isoformat(),
            "expected_delivery_date": payload.expected_delivery_date.isoformat() if payload.expected_delivery_date else None,
            "note": payload.note,
            "lines": [
                {
                    "product_id": l.product_id.strip(),
                    "qty": l.ordered_purchase_qty,
                    "price": str(l.po_unit_price_purchase) if l.po_unit_price_purchase is not None else None,
                }
                for l in payload.lines
            ],
        }
    )

    if payload.idempotency_key:
        _lock_key(session, f"po_create:{ns}:{payload.idempotency_key}")
        existing_po = (
            session.scalars(
                select(PurchaseOrder)
                .options(
                    selectinload(PurchaseOrder.lines),
                    selectinload(PurchaseOrder.events),
                    selectinload(PurchaseOrder.receipts).selectinload(GoodsReceipt.lines),
                )
                .where(
                    PurchaseOrder.source_namespace == ns,
                    PurchaseOrder.create_idempotency_key == payload.idempotency_key,
                )
            )
            .unique()
            .first()
        )
        if existing_po is not None:
            if existing_po.create_payload_hash and existing_po.create_payload_hash != req_hash:
                raise PurchasingConflictError(
                    "Khóa chống trùng lặp đơn mua hàng đã dùng cho nội dung đơn khác.",
                    error_code="IDEMPOTENCY_KEY_CONFLICT",
                )
            return _hydrate_and_serialize_pos(
                session,
                source_namespace=ns,
                pos=[existing_po],
                idempotent_replay_id=existing_po.id,
            )[0]

    resolved_prods: list[tuple[Product, SupplierProductTerm, int, Decimal, str | None]] = []
    seen_pids: set[int] = set()
    max_lead_time = int(sup.default_lead_time_days)
    total_ordered_amt = Decimal("0.00")

    for line_in in payload.lines:
        prod = resolve_product_by_identifier(
            session, source_namespace=ns, product_ref=line_in.product_id.strip()
        )
        if prod.id in seen_pids:
            raise InvalidPurchasingOperationError("Không được chọn trùng sản phẩm trong cùng đơn mua hàng.")
        seen_pids.add(prod.id)
        if prod.status != "ACTIVE":
            raise InvalidPurchasingOperationError(
                f"Sản phẩm '{prod.product_name}' đang ngừng kinh doanh."
            )

        term = session.scalar(
            select(SupplierProductTerm).where(
                SupplierProductTerm.source_namespace == ns,
                SupplierProductTerm.supplier_id == sup.id,
                SupplierProductTerm.product_id == prod.id,
                SupplierProductTerm.is_active.is_(True),
            )
        )
        if term is None:
            raise InvalidPurchasingOperationError(
                f"Sản phẩm '{prod.product_name}' chưa có điều khoản cung ứng hoạt động với '{sup.supplier_name}'.",
                error_code="SUPPLIER_TERM_NOT_CONFIGURED",
            )

        qty_purch = int(line_in.ordered_purchase_qty)
        if qty_purch < int(term.moq_purchase_units):
            raise InvalidPurchasingOperationError(
                f"Sản phẩm '{prod.product_name}' yêu cầu đặt tối thiểu {term.moq_purchase_units} {term.purchase_unit} (MOQ).",
                error_code="PO_MOQ_VIOLATION",
            )
        if qty_purch % int(term.order_multiple_purchase_units) != 0:
            raise InvalidPurchasingOperationError(
                f"Số lượng đặt mua '{prod.product_name}' phải là bội số của {term.order_multiple_purchase_units} {term.purchase_unit}.",
                error_code="PO_ORDER_MULTIPLE_VIOLATION",
            )

        unit_price_purch = (
            line_in.po_unit_price_purchase
            if line_in.po_unit_price_purchase is not None
            else Decimal(term.contract_unit_price)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        line_amt = (unit_price_purch * Decimal(qty_purch)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        total_ordered_amt += line_amt
        max_lead_time = max(max_lead_time, int(term.lead_time_days))
        resolved_prods.append((prod, term, qty_purch, unit_price_purch, line_in.line_note))

    expected_dt = payload.expected_delivery_date or (order_dt + timedelta(days=max_lead_time))

    po = PurchaseOrder(
        public_id=_gen_id("po"),
        source_namespace=ns,
        po_code=_gen_code("DMH", now),
        supplier_id=sup.id,
        destination_location_id=loc.id,
        status="DRAFT",
        order_date=order_dt,
        expected_delivery_date=expected_dt,
        currency="VND",
        over_receipt_policy="STRICT_NO_OVER_RECEIPT",
        payment_settlement_status="UNTRACKED_NO_AP_SCOPE",
        payment_terms_days_snapshot=int(sup.payment_terms_days),
        total_ordered_amount=total_ordered_amt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
        total_received_actual_amount=Decimal("0.00"),
        note=payload.note,
        create_idempotency_key=payload.idempotency_key,
        create_payload_hash=req_hash,
        created_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(po)
    session.flush()

    for prod, term, qty_purch, unit_price_purch, line_note in resolved_prods:
        conv = int(term.unit_conversion_factor)
        ord_base = qty_purch * conv
        po_cost_base = (unit_price_purch / Decimal(conv)).quantize(
            Decimal("0.0001"), rounding=ROUND_HALF_UP
        )
        line_amt = (unit_price_purch * Decimal(qty_purch)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        session.add(
            PurchaseOrderLine(
                purchase_order_id=po.id,
                product_id=prod.id,
                supplier_term_id=term.id,
                purchase_unit=term.purchase_unit,
                base_stock_unit=term.base_stock_unit,
                unit_conversion_factor=conv,
                ordered_purchase_qty=qty_purch,
                ordered_base_qty=ord_base,
                po_unit_price_purchase=unit_price_purch,
                po_unit_cost_base=po_cost_base,
                line_ordered_amount=line_amt,
                lead_time_days_snapshot=int(term.lead_time_days),
                moq_purchase_units_snapshot=int(term.moq_purchase_units),
                received_accepted_base_qty=0,
                damaged_at_receipt_base_qty=0,
                shortage_at_receipt_base_qty=0,
                closed_unfulfilled_base_qty=0,
                remaining_base_qty=ord_base,
                returned_to_vendor_base_qty=0,
                line_note=line_note,
            )
        )

    session.add(
        PurchaseOrderEvent(
            public_id=_gen_id("poev"),
            purchase_order_id=po.id,
            event_type="CREATED_DRAFT",
            from_status=None,
            to_status="DRAFT",
            reference_code=po.po_code,
            note=f"Tạo nháp đơn mua {po.po_code} từ '{sup.supplier_name}' về '{loc.location_name}'."[:500],
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    return get_purchase_order_detail(
        session, settings=settings, current_user=current_user, po_id=po.public_id
    )


def _load_locked_po_for_scope(
    session: Session,
    *,
    source_namespace: str,
    po_id: str,
    scope: UserLocationScope,
) -> PurchaseOrder:
    po = (
        session.scalars(
            select(PurchaseOrder)
            .options(
                selectinload(PurchaseOrder.lines),
                selectinload(PurchaseOrder.events),
                selectinload(PurchaseOrder.receipts),
            )
            .where(
                PurchaseOrder.source_namespace == source_namespace,
                PurchaseOrder.public_id == po_id.strip(),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        .unique()
        .first()
    )
    if po is None:
        raise PurchasingNotFoundError("Không tìm thấy đơn mua hàng.")
    loc = session.scalar(select(OrgLocation).where(OrgLocation.id == po.destination_location_id))
    if loc is not None and scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)
    return po


def submit_purchase_order(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    po_id: str,
    payload: PurchaseOrderActionRequest,
) -> PurchaseOrderItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    po = _load_locked_po_for_scope(session, source_namespace=ns, po_id=po_id, scope=scope)
    if po.status != "DRAFT":
        raise PurchasingConflictError(
            "Chỉ đơn mua hàng ở trạng thái nháp mới gửi duyệt được.",
            error_code="PO_INVALID_STATUS_TRANSITION",
        )
    now = _utc_now()
    po.status = "SUBMITTED"
    po.submitted_by_user_id = current_user.id
    po.submitted_at = now
    po.updated_at = now
    session.add(
        PurchaseOrderEvent(
            public_id=_gen_id("poev"),
            purchase_order_id=po.id,
            event_type="SUBMITTED",
            from_status="DRAFT",
            to_status="SUBMITTED",
            reference_code=po.po_code,
            note=payload.reason or f"Gửi duyệt đơn mua hàng {po.po_code}.",
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    return get_purchase_order_detail(
        session, settings=settings, current_user=current_user, po_id=po.public_id
    )


def approve_purchase_order(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    po_id: str,
    payload: PurchaseOrderActionRequest,
) -> PurchaseOrderItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    po = _load_locked_po_for_scope(session, source_namespace=ns, po_id=po_id, scope=scope)

    if (
        payload.idempotency_key
        and po.approve_idempotency_key == payload.idempotency_key
        and po.status in ("APPROVED", "PARTIALLY_RECEIVED", "RECEIVED", "CLOSED")
    ):
        session.commit()
        reloaded = (
            session.scalars(
                select(PurchaseOrder)
                .options(
                    selectinload(PurchaseOrder.lines),
                    selectinload(PurchaseOrder.events),
                    selectinload(PurchaseOrder.receipts).selectinload(GoodsReceipt.lines),
                )
                .where(PurchaseOrder.id == po.id)
            )
            .unique()
            .one()
        )
        return _hydrate_and_serialize_pos(
            session,
            source_namespace=ns,
            pos=[reloaded],
            idempotent_replay_id=reloaded.id,
        )[0]

    if po.status != "SUBMITTED":
        raise PurchasingConflictError(
            "Chỉ đơn mua hàng đang chờ duyệt mới phê duyệt được.",
            error_code="PO_INVALID_STATUS_TRANSITION",
        )

    now = _utc_now()
    pairs = [(po.destination_location_id, ln.product_id) for ln in po.lines]
    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=ns, pairs=pairs, now=now
    )
    # Approval registers pending inbound expectation WITHOUT changing on_hand_quantity or StockLedgerEntry!
    for ln in po.lines:
        bal = locked_bals[(po.destination_location_id, ln.product_id)]
        bal.pending_po_inbound_quantity = int(bal.pending_po_inbound_quantity) + int(ln.remaining_base_qty)
        bal.updated_at = now

    po.status = "APPROVED"
    po.approved_by_user_id = current_user.id
    po.approved_at = now
    po.approve_idempotency_key = payload.idempotency_key
    po.updated_at = now
    session.add(
        PurchaseOrderEvent(
            public_id=_gen_id("poev"),
            purchase_order_id=po.id,
            event_type="APPROVED",
            from_status="SUBMITTED",
            to_status="APPROVED",
            reference_code=po.po_code,
            note=payload.reason or f"Phê duyệt đơn mua {po.po_code} (chưa ghi tăng tồn thực tế cho tới khi nhận hàng).",
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    return get_purchase_order_detail(
        session, settings=settings, current_user=current_user, po_id=po.public_id
    )


def close_purchase_order_remaining(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    po_id: str,
    payload: PurchaseOrderActionRequest,
) -> PurchaseOrderItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    po = _load_locked_po_for_scope(session, source_namespace=ns, po_id=po_id, scope=scope)

    if po.status != "PARTIALLY_RECEIVED":
        raise PurchasingConflictError(
            "Chỉ đóng phần còn lại cho đơn mua đang nhận dở; đơn chưa nhận hàng hãy dùng hủy đơn.",
            error_code="PO_INVALID_STATUS_TRANSITION",
        )

    now = _utc_now()
    pairs = [(po.destination_location_id, ln.product_id) for ln in po.lines if ln.remaining_base_qty > 0]
    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=ns, pairs=pairs, now=now
    )
    closed_units = 0
    for ln in po.lines:
        rem = int(ln.remaining_base_qty)
        if rem > 0:
            bal = locked_bals[(po.destination_location_id, ln.product_id)]
            bal.pending_po_inbound_quantity = max(0, int(bal.pending_po_inbound_quantity) - rem)
            bal.updated_at = now
            ln.closed_unfulfilled_base_qty = int(ln.closed_unfulfilled_base_qty) + rem
            ln.remaining_base_qty = 0
            closed_units += rem

    reason_text = payload.reason or "Đóng phần số lượng chưa giao còn lại (giữ nguyên các phiếu đã nhận)."
    po.status = "CLOSED"
    po.cancel_or_close_reason = reason_text[:500]
    po.closed_by_user_id = current_user.id
    po.closed_at = now
    po.completed_at = now
    po.updated_at = now
    session.add(
        PurchaseOrderEvent(
            public_id=_gen_id("poev"),
            purchase_order_id=po.id,
            event_type="REMAINING_CLOSED",
            from_status="PARTIALLY_RECEIVED",
            to_status="CLOSED",
            reference_code=po.po_code,
            note=f"Đóng phần còn lại ({closed_units} đơn vị cơ bản chưa giao): {reason_text}"[:500],
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    return get_purchase_order_detail(
        session, settings=settings, current_user=current_user, po_id=po.public_id
    )


def cancel_purchase_order(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    po_id: str,
    payload: PurchaseOrderActionRequest,
) -> PurchaseOrderItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    po = _load_locked_po_for_scope(session, source_namespace=ns, po_id=po_id, scope=scope)

    if po.status == "PARTIALLY_RECEIVED" or len(po.receipts) > 0 or any(
        int(ln.received_accepted_base_qty) > 0 for ln in po.lines
    ):
        raise PurchasingConflictError(
            "Đơn mua đã có phiếu nhận hàng không thể hủy toàn bộ; hãy dùng thao tác đóng phần còn lại để bảo toàn lịch sử nhập kho.",
            error_code="PO_HAS_POSTED_RECEIPTS_USE_CLOSE",
        )
    if po.status not in ("DRAFT", "SUBMITTED", "APPROVED"):
        raise PurchasingConflictError(
            "Trạng thái đơn mua hiện tại không cho phép hủy.",
            error_code="PO_INVALID_STATUS_TRANSITION",
        )

    prev_status = po.status
    now = _utc_now()
    if prev_status == "APPROVED":
        pairs = [(po.destination_location_id, ln.product_id) for ln in po.lines]
        locked_bals = _ensure_and_lock_balances(
            session, source_namespace=ns, pairs=pairs, now=now
        )
        for ln in po.lines:
            rem = int(ln.remaining_base_qty)
            if rem > 0:
                bal = locked_bals[(po.destination_location_id, ln.product_id)]
                bal.pending_po_inbound_quantity = max(0, int(bal.pending_po_inbound_quantity) - rem)
                bal.updated_at = now

    for ln in po.lines:
        ln.closed_unfulfilled_base_qty = int(ln.ordered_base_qty)
        ln.remaining_base_qty = 0

    reason_text = payload.reason or "Hủy đơn mua hàng chưa phát sinh nhập kho."
    po.status = "CANCELLED"
    po.cancel_or_close_reason = reason_text[:500]
    po.cancelled_by_user_id = current_user.id
    po.cancelled_at = now
    po.updated_at = now
    session.add(
        PurchaseOrderEvent(
            public_id=_gen_id("poev"),
            purchase_order_id=po.id,
            event_type="CANCELLED",
            from_status=prev_status,
            to_status="CANCELLED",
            reference_code=po.po_code,
            note=f"Hủy đơn mua {po.po_code}: {reason_text}"[:500],
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    return get_purchase_order_detail(
        session, settings=settings, current_user=current_user, po_id=po.public_id
    )


@hide_cost_without_permission
def list_goods_receipts(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    po_id: str | None = None,
    location_id: str | None = None,
) -> GoodsReceiptListResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    conds = [GoodsReceipt.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        conds.append(GoodsReceipt.destination_location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns, OrgLocation.public_id == location_id.strip()
            )
        )
        if loc is None:
            raise PurchasingNotFoundError("Không tìm thấy kho nhận hàng.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        conds.append(GoodsReceipt.destination_location_id == loc.id)
    if po_id and po_id.strip():
        po = session.scalar(
            select(PurchaseOrder).where(
                PurchaseOrder.source_namespace == ns, PurchaseOrder.public_id == po_id.strip()
            )
        )
        if po is None:
            raise PurchasingNotFoundError("Không tìm thấy đơn mua hàng.")
        conds.append(GoodsReceipt.purchase_order_id == po.id)

    rows = (
        session.scalars(
            select(GoodsReceipt)
            .options(selectinload(GoodsReceipt.lines))
            .where(*conds)
            .order_by(GoodsReceipt.received_at.desc(), GoodsReceipt.id.desc())
            .limit(80)
        )
        .unique()
        .all()
    )
    loc_map = _load_locations_map(session, source_namespace=ns)
    po_ids = {r.purchase_order_id for r in rows}
    sup_ids = {r.supplier_id for r in rows}
    prod_ids = {gl.product_id for r in rows for gl in r.lines}
    po_map = (
        {p.id: p for p in session.scalars(select(PurchaseOrder).where(PurchaseOrder.id.in_(po_ids))).all()}
        if po_ids
        else {}
    )
    sup_map = (
        {s.id: s for s in session.scalars(select(Supplier).where(Supplier.id.in_(sup_ids))).all()}
        if sup_ids
        else {}
    )
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    actors = _resolve_user_names(session, [r.received_by_user_id for r in rows])

    lots = _document_lots(session, rows)
    items = [
        _receipt_to_item(
            r,
            lots=lots,
            po_map=po_map,
            sup_map=sup_map,
            loc_map=loc_map,
            prod_map=prod_map,
            actors=actors,
        )
        for r in rows
    ]
    return GoodsReceiptListResponse(items=items, total=len(items))


@hide_cost_without_permission
def get_goods_receipt_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    receipt_id: str,
    idempotent_replay: bool = False,
) -> GoodsReceiptItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    grn = (
        session.scalars(
            select(GoodsReceipt)
            .options(selectinload(GoodsReceipt.lines))
            .where(GoodsReceipt.source_namespace == ns, GoodsReceipt.public_id == receipt_id.strip())
        )
        .unique()
        .first()
    )
    if grn is None:
        raise PurchasingNotFoundError("Không tìm thấy phiếu nhận hàng.")
    loc_map = _load_locations_map(session, source_namespace=ns)
    loc = loc_map.get(grn.destination_location_id)
    if loc is not None and scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    po = session.scalar(select(PurchaseOrder).where(PurchaseOrder.id == grn.purchase_order_id))
    sup = session.scalar(select(Supplier).where(Supplier.id == grn.supplier_id))
    prod_ids = {gl.product_id for gl in grn.lines}
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    actors = _resolve_user_names(session, [grn.received_by_user_id])
    return _receipt_to_item(
        grn,
        lots=_document_lots(session, [grn]),
        po_map={po.id: po} if po else {},
        sup_map={sup.id: sup} if sup else {},
        loc_map=loc_map,
        prod_map=prod_map,
        actors=actors,
        idempotent_replay=idempotent_replay,
    )


def post_goods_receipt(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    po_id: str,
    payload: PostGoodsReceiptRequest,
) -> GoodsReceiptItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    if not has_applied_cutover(session, source_namespace=ns):
        raise PurchasingConflictError(
            "Vui lòng hoàn tất mở sổ tồn kho đầu kỳ tại màn hình Sổ kho trước khi nhập hàng từ nhà cung cấp.",
            error_code="CUTOVER_REQUIRED",
        )

    po = _load_locked_po_for_scope(session, source_namespace=ns, po_id=po_id, scope=scope)
    if po.status not in ("APPROVED", "PARTIALLY_RECEIVED"):
        raise PurchasingConflictError(
            "Chỉ đơn mua hàng đã duyệt hoặc đang nhận dở mới được ghi nhận phiếu nhận kho.",
            error_code="PO_NOT_RECEIVABLE",
        )

    prod_ids_on_po = [ln.product_id for ln in po.lines]
    prod_rows = session.scalars(select(Product).where(Product.id.in_(prod_ids_on_po))).all()
    prod_by_id = {p.id: p for p in prod_rows}
    po_line_by_ref: dict[str, PurchaseOrderLine] = {}
    for ln in po.lines:
        prod = prod_by_id.get(ln.product_id)
        if prod is not None:
            po_line_by_ref[prod.public_id] = ln
            po_line_by_ref[prod.external_product_id] = ln

    canonical_lines = []
    for l_in in payload.lines:
        matched = po_line_by_ref.get(l_in.product_id.strip())
        if matched is None:
            raise InvalidPurchasingOperationError(
                f"Sản phẩm '{l_in.product_id}' không thuộc đơn mua hàng {po.po_code}."
            )
        canonical_lines.append((l_in, matched, prod_by_id[matched.product_id]))

    req_hash = _hash_payload(
        {
            "po_id": po.public_id,
            "ref": payload.supplier_delivery_ref,
            "note": payload.note,
            "lines": sorted(
                [
                    {
                        "product_id": p.public_id,
                        "acc": li.accepted_base_qty,
                        "dmg": li.damaged_base_qty,
                        "shrt": li.shortage_base_qty,
                        "close_disc": li.close_discrepancy_qty,
                        "price": str(li.actual_unit_price_purchase) if li.actual_unit_price_purchase is not None else None,
                        "landed": str(li.landed_extra_cost_amount),
                        **({"lots": [lot.model_dump(mode="json") for lot in li.lots]} if li.lots else {}),
                    }
                    for li, _, p in canonical_lines
                ],
                key=lambda x: str(x["product_id"]),
            ),
        }
    )

    if payload.idempotency_key:
        existing_grn = (
            session.scalars(
                select(GoodsReceipt)
                .options(selectinload(GoodsReceipt.lines))
                .where(
                    GoodsReceipt.purchase_order_id == po.id,
                    GoodsReceipt.idempotency_key == payload.idempotency_key,
                )
            )
            .unique()
            .first()
        )
        if existing_grn is not None:
            if existing_grn.payload_hash and existing_grn.payload_hash != req_hash:
                raise PurchasingConflictError(
                    "Khóa chống trùng lặp phiếu nhận hàng đã sử dụng cho nội dung khác.",
                    error_code="IDEMPOTENCY_KEY_CONFLICT",
                )
            session.commit()
            return get_goods_receipt_detail(
                session,
                settings=settings,
                current_user=current_user,
                receipt_id=existing_grn.public_id,
                idempotent_replay=True,
            )

    # Validate strict no-over-receipt policy on all lines BEFORE any write
    for l_in, po_line, prod in canonical_lines:
        consume_rem = int(l_in.accepted_base_qty) + int(l_in.close_discrepancy_qty)
        if consume_rem > int(po_line.remaining_base_qty):
            raise PurchasingConflictError(
                f"Sản phẩm '{prod.product_name}' nhận ({l_in.accepted_base_qty}) và đóng thiếu/hỏng ({l_in.close_discrepancy_qty}) vượt quá phần còn lại ({po_line.remaining_base_qty} {po_line.base_stock_unit}).",
                error_code="PO_OVER_RECEIPT_BLOCKED",
            )
        dated = sum(lot.quantity for lot in l_in.lots if lot.expiry_date is not None)
        if prod.expiry_required and dated != int(l_in.accepted_base_qty):
            raise AppServiceError(
                422,
                "LOT_EXPIRY_REQUIRED",
                f"'{prod.product_name}' bắt buộc có mã lô và hạn dùng: đã nhập {dated}/{l_in.accepted_base_qty} "
                f"{po_line.base_stock_unit}. Chưa có mặt hàng nào được ghi sổ.",
            )

    now = _utc_now()
    from app.modules.commerce.scheduled_pickup import SupplyDoc, goods_arrived_in_tx, lock_waiting_orders

    waiting_orders = lock_waiting_orders(
        session,
        source_namespace=ns,
        location_id=int(po.destination_location_id),
        product_ids=[po_line.product_id for _, po_line, _ in canonical_lines],
    )
    pairs = [(po.destination_location_id, po_line.product_id) for _, po_line, _ in canonical_lines]
    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=ns, pairs=pairs, now=now
    )
    sup = session.scalar(select(Supplier).where(Supplier.id == po.supplier_id))
    assert sup is not None
    loc = session.scalar(select(OrgLocation).where(OrgLocation.id == po.destination_location_id))
    assert loc is not None

    grn = GoodsReceipt(
        public_id=_gen_id("grn"),
        source_namespace=ns,
        receipt_code=_gen_code("PNM", now),
        purchase_order_id=po.id,
        supplier_id=po.supplier_id,
        destination_location_id=po.destination_location_id,
        status="POSTED",
        supplier_delivery_ref=payload.supplier_delivery_ref,
        total_accepted_base_qty=sum(int(li.accepted_base_qty) for li, _, _ in canonical_lines),
        total_damaged_base_qty=sum(int(li.damaged_base_qty) for li, _, _ in canonical_lines),
        total_shortage_base_qty=sum(int(li.shortage_base_qty) for li, _, _ in canonical_lines),
        total_actual_cost_amount=Decimal("0.00"),
        payment_settlement_status="UNTRACKED_NO_AP_SCOPE",
        idempotency_key=payload.idempotency_key,
        payload_hash=req_hash,
        note=payload.note,
        received_by_user_id=current_user.id,
        received_at=now,
        created_at=now,
    )
    session.add(grn)
    session.flush()

    total_actual_cost = Decimal("0.00")
    changed_pids: list[int] = []

    for l_in, po_line, prod in canonical_lines:
        conv = int(po_line.unit_conversion_factor)
        actual_price_purch = (
            l_in.actual_unit_price_purchase
            if l_in.actual_unit_price_purchase is not None
            else Decimal(po_line.po_unit_price_purchase)
        ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        landed = Decimal(l_in.landed_extra_cost_amount).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
        acc_qty = int(l_in.accepted_base_qty)
        dmg_qty = int(l_in.damaged_base_qty)
        shrt_qty = int(l_in.shortage_base_qty)
        close_disc = int(l_in.close_discrepancy_qty)

        if acc_qty > 0:
            gross_cost = (actual_price_purch * Decimal(acc_qty)) / Decimal(conv)
            actual_line_total = (gross_cost + landed).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            actual_unit_cost_base = (actual_line_total / Decimal(acc_qty)).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )
        else:
            actual_line_total = Decimal("0.00")
            actual_unit_cost_base = (actual_price_purch / Decimal(conv)).quantize(
                Decimal("0.0001"), rounding=ROUND_HALF_UP
            )

        total_actual_cost += actual_line_total

        po_line.received_accepted_base_qty = int(po_line.received_accepted_base_qty) + acc_qty
        po_line.damaged_at_receipt_base_qty = int(po_line.damaged_at_receipt_base_qty) + dmg_qty
        po_line.shortage_at_receipt_base_qty = int(po_line.shortage_at_receipt_base_qty) + shrt_qty
        po_line.closed_unfulfilled_base_qty = int(po_line.closed_unfulfilled_base_qty) + close_disc
        po_line.remaining_base_qty = int(po_line.remaining_base_qty) - (acc_qty + close_disc)

        bal = locked_bals[(po.destination_location_id, po_line.product_id)]
        bal.pending_po_inbound_quantity = max(
            0, int(bal.pending_po_inbound_quantity) - (acc_qty + close_disc)
        )

        ledger_pub_id: str | None = None
        if acc_qty > 0:
            changed_pids.append(po_line.product_id)
            entry = _append_ledger_and_apply_balance(
                session,
                balance=bal,
                movement_type="PURCHASE_RECEIPT",
                quantity_delta=acc_qty,
                reference_doc_type="GOODS_RECEIPT",
                reference_doc_id=grn.public_id,
                reference_code=grn.receipt_code,
                reason=f"[{loc.location_name}] Nhập mua từ '{sup.supplier_name}' theo đơn {po.po_code}"[:500],
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=f"grn:{grn.public_id}:{po_line.product_id}"[:64],
                valuation=value_receipt(acc_qty, actual_unit_cost_base, value=actual_line_total),
            )
            ledger_pub_id = entry.public_id
            add_lots_in_tx(
                session,
                balance=bal,
                entry=entry,
                shares=[
                    LotShare(lot.lot_code, lot.quantity, lot.manufactured_date, lot.expiry_date, lot.expiry_date_type)
                    for lot in l_in.lots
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
                    location_id=po.destination_location_id,
                    product_id=po_line.product_id,
                    supplier_id=po.supplier_id,
                    purchase_order_id=po.id,
                    goods_receipt_id=grn.id,
                    event_type="RECEIPT_COSTED",
                    source_doc_code=grn.receipt_code,
                    quantity_delta_base=acc_qty,
                    unit_cost_base=actual_unit_cost_base,
                    line_total_cost_delta=actual_line_total,
                    weighted_avg_verified_cost_after=avg_after,
                    verified_costed_qty_after=int(bal.verified_costed_quantity),
                    verified_cost_pool_after=bal.verified_cost_pool_amount,
                    cost_basis_status="VERIFIED_RECEIPT_COST",
                    occurred_at=now,
                    created_at=now,
                )
            )
        else:
            bal.updated_at = now

        session.add(
            GoodsReceiptLine(
                goods_receipt_id=grn.id,
                purchase_order_line_id=po_line.id,
                product_id=po_line.product_id,
                purchase_unit=po_line.purchase_unit,
                base_stock_unit=po_line.base_stock_unit,
                unit_conversion_factor=conv,
                accepted_base_qty=acc_qty,
                damaged_base_qty=dmg_qty,
                shortage_base_qty=shrt_qty,
                close_discrepancy_qty=close_disc,
                returned_base_qty=0,
                po_unit_cost_base_snapshot=po_line.po_unit_cost_base,
                actual_unit_price_purchase=actual_price_purch,
                landed_extra_cost_amount=landed,
                actual_unit_cost_base=actual_unit_cost_base,
                actual_line_total_cost=actual_line_total,
                discrepancy_note=l_in.discrepancy_note,
                ledger_entry_public_id=ledger_pub_id,
            )
        )

    grn.total_actual_cost_amount = total_actual_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    po.total_received_actual_amount = (
        Decimal(po.total_received_actual_amount) + total_actual_cost
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    if payload.settlement_mode is not None:
        from app.modules.purchasing.cashflow_service import (
            _require_cost_permission,
            apply_receipt_settlement_in_tx,
        )

        _require_cost_permission(current_user)
        apply_receipt_settlement_in_tx(
            session,
            grn=grn,
            po=po,
            settlement_mode=payload.settlement_mode,
            payment_method=payload.payment_method,
            upfront_paid_vnd=payload.upfront_paid_vnd,
            payment_due_date=payload.payment_due_date,
            reference_note=payload.payment_note or payload.note,
            actor_user_id=current_user.id,
            now=now,
            idempotency_key=(
                f"grn_settle:{payload.idempotency_key}"[:64] if payload.idempotency_key else None
            ),
        )

    prev_status = po.status
    if all(int(ln.remaining_base_qty) == 0 for ln in po.lines):
        if any(int(ln.closed_unfulfilled_base_qty) > 0 for ln in po.lines):
            po.status = "CLOSED"
            po.closed_by_user_id = current_user.id
            po.closed_at = now
        else:
            po.status = "RECEIVED"
        po.completed_at = now
    elif any(
        int(ln.received_accepted_base_qty) > 0 or int(ln.closed_unfulfilled_base_qty) > 0
        for ln in po.lines
    ):
        po.status = "PARTIALLY_RECEIVED"
    po.updated_at = now

    session.add(
        PurchaseOrderEvent(
            public_id=_gen_id("poev"),
            purchase_order_id=po.id,
            event_type="RECEIPT_POSTED",
            from_status=prev_status,
            to_status=po.status,
            reference_code=grn.receipt_code,
            note=(
                f"Ghi sổ phiếu nhận {grn.receipt_code}: nhập tốt {grn.total_accepted_base_qty} đơn vị"
                + (
                    f", hỏng {grn.total_damaged_base_qty}, thiếu {grn.total_shortage_base_qty}"
                    if (grn.total_damaged_base_qty or grn.total_shortage_base_qty)
                    else ""
                )
            )[:500],
            actor_user_id=current_user.id,
            created_at=now,
        )
    )

    if changed_pids:
        goods_arrived_in_tx(
            session,
            orders=waiting_orders,
            location_id=int(po.destination_location_id),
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

    session.commit()
    invalidate_catalog_cache(ns)
    return get_goods_receipt_detail(
        session,
        settings=settings,
        current_user=current_user,
        receipt_id=grn.public_id,
    )


@hide_cost_without_permission
def list_vendor_returns(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    receipt_id: str | None = None,
) -> VendorReturnListResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    conds = [PurchaseVendorReturn.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        conds.append(PurchaseVendorReturn.location_id.in_(scope.allowed_location_ids))
    if receipt_id and receipt_id.strip():
        grn = session.scalar(
            select(GoodsReceipt).where(
                GoodsReceipt.source_namespace == ns, GoodsReceipt.public_id == receipt_id.strip()
            )
        )
        if grn is None:
            raise PurchasingNotFoundError("Không tìm thấy phiếu nhận hàng.")
        conds.append(PurchaseVendorReturn.goods_receipt_id == grn.id)

    rows = (
        session.scalars(
            select(PurchaseVendorReturn)
            .options(selectinload(PurchaseVendorReturn.lines))
            .where(*conds)
            .order_by(PurchaseVendorReturn.returned_at.desc(), PurchaseVendorReturn.id.desc())
            .limit(80)
        )
        .unique()
        .all()
    )
    loc_map = _load_locations_map(session, source_namespace=ns)
    grn_ids = {r.goods_receipt_id for r in rows}
    po_ids = {r.purchase_order_id for r in rows}
    sup_ids = {r.supplier_id for r in rows}
    prod_ids = {vl.product_id for r in rows for vl in r.lines}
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
    sup_map = (
        {s.id: s for s in session.scalars(select(Supplier).where(Supplier.id.in_(sup_ids))).all()}
        if sup_ids
        else {}
    )
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    actors = _resolve_user_names(session, [r.created_by_user_id for r in rows])

    lots = _document_lots(session, rows)
    items = [
        _vret_to_item(
            r,
            lots=lots,
            grn_map=grn_map,
            po_map=po_map,
            sup_map=sup_map,
            loc_map=loc_map,
            prod_map=prod_map,
            actors=actors,
        )
        for r in rows
    ]
    return VendorReturnListResponse(items=items, total=len(items))


def post_vendor_return(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    receipt_id: str,
    payload: PostVendorReturnRequest,
) -> VendorReturnItem:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    if not has_applied_cutover(session, source_namespace=ns):
        raise PurchasingConflictError(
            "Sổ kho chưa ở trạng thái hoạt động.",
            error_code="CUTOVER_REQUIRED",
        )

    grn = (
        session.scalars(
            select(GoodsReceipt)
            .options(selectinload(GoodsReceipt.lines))
            .where(
                GoodsReceipt.source_namespace == ns,
                GoodsReceipt.public_id == receipt_id.strip(),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        .unique()
        .first()
    )
    if grn is None:
        raise PurchasingNotFoundError("Không tìm thấy phiếu nhận hàng.")
    loc = session.scalar(select(OrgLocation).where(OrgLocation.id == grn.destination_location_id))
    assert loc is not None
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    po = (
        session.scalars(
            select(PurchaseOrder)
            .options(selectinload(PurchaseOrder.lines))
            .where(PurchaseOrder.id == grn.purchase_order_id)
            .with_for_update()
        )
        .unique()
        .one()
    )
    sup = session.scalar(select(Supplier).where(Supplier.id == grn.supplier_id))
    assert sup is not None

    grn_prod_ids = [gl.product_id for gl in grn.lines]
    prod_rows = session.scalars(select(Product).where(Product.id.in_(grn_prod_ids))).all()
    prod_by_id = {p.id: p for p in prod_rows}
    grn_line_by_ref: dict[str, GoodsReceiptLine] = {}
    for gl in grn.lines:
        p = prod_by_id.get(gl.product_id)
        if p is not None:
            grn_line_by_ref[p.public_id] = gl
            grn_line_by_ref[p.external_product_id] = gl

    po_line_by_id = {ln.id: ln for ln in po.lines}
    resolved_lines = []
    for li in payload.lines:
        gl = grn_line_by_ref.get(li.product_id.strip())
        if gl is None:
            raise InvalidPurchasingOperationError(
                f"Sản phẩm '{li.product_id}' không có trong phiếu nhận {grn.receipt_code}."
            )
        resolved_lines.append((li, gl, po_line_by_id[gl.purchase_order_line_id], prod_by_id[gl.product_id]))

    req_hash = _hash_payload(
        {
            "grn_id": grn.public_id,
            "reason": payload.reason,
            "lines": sorted(
                [
                    {
                        "product_id": p.public_id,
                        "qty": li.return_base_qty,
                        **({"lots": [c.model_dump() for c in li.lots]} if li.lots else {}),
                    }
                    for li, _, _, p in resolved_lines
                ],
                key=lambda x: str(x["product_id"]),
            ),
        }
    )

    if payload.idempotency_key:
        existing_vr = (
            session.scalars(
                select(PurchaseVendorReturn)
                .options(selectinload(PurchaseVendorReturn.lines))
                .where(
                    PurchaseVendorReturn.goods_receipt_id == grn.id,
                    PurchaseVendorReturn.idempotency_key == payload.idempotency_key,
                )
            )
            .unique()
            .first()
        )
        if existing_vr is not None:
            if existing_vr.payload_hash and existing_vr.payload_hash != req_hash:
                raise PurchasingConflictError(
                    "Khóa chống trùng lặp phiếu trả hàng đã dùng cho nội dung khác.",
                    error_code="IDEMPOTENCY_KEY_CONFLICT",
                )
            session.commit()
            return _vret_to_item(
                existing_vr,
                lots=_document_lots(session, [existing_vr]),
                grn_map={grn.id: grn},
                po_map={po.id: po},
                sup_map={sup.id: sup},
                loc_map={loc.id: loc},
                prod_map=prod_by_id,
                actors=_resolve_user_names(session, [existing_vr.created_by_user_id]),
                idempotent_replay=True,
            )

    now = _utc_now()
    pairs = [(grn.destination_location_id, gl.product_id) for _, gl, _, _ in resolved_lines]
    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=ns, pairs=pairs, now=now
    )

    # Guard over-return & insufficient sellable stock BEFORE mutation
    for li, gl, _, prod in resolved_lines:
        avail_to_return = int(gl.accepted_base_qty) - int(gl.returned_base_qty)
        if int(li.return_base_qty) > avail_to_return:
            raise PurchasingConflictError(
                f"Sản phẩm '{prod.product_name}' chỉ còn tối đa {avail_to_return} {gl.base_stock_unit} trên phiếu {grn.receipt_code} để trả nhà cung cấp.",
                error_code="VENDOR_RETURN_EXCEEDS_ACCEPTED",
            )
        bal = locked_bals[(grn.destination_location_id, gl.product_id)]
        sellable = int(bal.on_hand_quantity) - int(bal.reserved_quantity)
        if int(li.return_base_qty) > sellable:
            raise InsufficientStockError(
                f"Tồn khả dụng tại '{loc.location_name}' cho '{prod.product_name}' ({sellable}) không đủ để xuất trả {li.return_base_qty}."
            )

    vret = PurchaseVendorReturn(
        public_id=_gen_id("vret"),
        source_namespace=ns,
        return_code=_gen_code("THN", now),
        goods_receipt_id=grn.id,
        purchase_order_id=po.id,
        supplier_id=grn.supplier_id,
        location_id=grn.destination_location_id,
        status="POSTED",
        reason=payload.reason,
        total_returned_base_qty=sum(int(li.return_base_qty) for li, _, _, _ in resolved_lines),
        total_reversed_cost_amount=Decimal("0.00"),
        payment_settlement_status="UNTRACKED_NO_AP_SCOPE",
        idempotency_key=payload.idempotency_key,
        payload_hash=req_hash,
        created_by_user_id=current_user.id,
        returned_at=now,
        created_at=now,
    )
    session.add(vret)
    session.flush()

    total_rev_cost = Decimal("0.00")
    changed_pids: list[int] = []
    for li, gl, po_line, prod in resolved_lines:
        r_qty = int(li.return_base_qty)
        unit_cost = Decimal(gl.actual_unit_cost_base)
        # The supplier credits what this receipt really cost, however many partial returns it takes.
        rev_amt = cumulative_share(
            Decimal(gl.actual_line_total_cost), int(gl.accepted_base_qty), int(gl.returned_base_qty), r_qty, Decimal("0.01")
        )
        total_rev_cost += rev_amt
        changed_pids.append(gl.product_id)

        bal = locked_bals[(grn.destination_location_id, gl.product_id)]
        valuation = value_supplier_return(bal, r_qty, rev_amt)
        entry = _append_ledger_and_apply_balance(
            session,
            balance=bal,
            movement_type="VENDOR_RETURN_OUT",
            quantity_delta=-r_qty,
            reference_doc_type="VENDOR_RETURN",
            reference_doc_id=vret.public_id,
            reference_code=vret.return_code,
            reason=f"[{loc.location_name}] Xuất trả nhà cung cấp '{sup.supplier_name}' theo {grn.receipt_code}: {payload.reason}"[:500],
            actor_user_id=current_user.id,
            occurred_at=now,
            idempotency_key=f"vret:{vret.public_id}:{gl.product_id}"[:64],
            valuation=valuation,
            lots_out=_lots_going_back(
                session, receipt_line=gl, balance=bal, quantity=r_qty, chosen=li.lots, product_name=prod.product_name
            ),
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
                location_id=grn.destination_location_id,
                product_id=gl.product_id,
                supplier_id=grn.supplier_id,
                purchase_order_id=po.id,
                goods_receipt_id=grn.id,
                event_type="VENDOR_RETURN_COST_REVERSAL",
                source_doc_code=vret.return_code,
                quantity_delta_base=-r_qty,
                unit_cost_base=valuation.unit_cost or Decimal("0"),
                line_total_cost_delta=-valuation.value,
                weighted_avg_verified_cost_after=avg_after,
                verified_costed_qty_after=int(bal.verified_costed_quantity),
                verified_cost_pool_after=bal.verified_cost_pool_amount,
                cost_basis_status="VERIFIED_RECEIPT_COST",
                occurred_at=now,
                created_at=now,
            )
        )

        gl.returned_base_qty = int(gl.returned_base_qty) + r_qty
        po_line.returned_to_vendor_base_qty = int(po_line.returned_to_vendor_base_qty) + r_qty
        session.add(
            PurchaseVendorReturnLine(
                vendor_return_id=vret.id,
                goods_receipt_line_id=gl.id,
                product_id=gl.product_id,
                return_base_qty=r_qty,
                unit_cost_base=unit_cost,
                reversed_cost_amount=rev_amt,
                inventory_value_amount=valuation.value,
                cost_difference_amount=valuation.difference,
                line_reason=li.line_reason,
                ledger_entry_public_id=entry.public_id,
            )
        )

    vret.total_reversed_cost_amount = total_rev_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    grn.returned_credit_amount_vnd = (
        Decimal(grn.returned_credit_amount_vnd or 0) + total_rev_cost
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if grn.payment_settlement_status != "UNTRACKED_NO_AP_SCOPE":
        from app.modules.purchasing.cashflow_service import sync_po_settlement_status_in_tx

        net_after = max(
            Decimal("0.00"),
            Decimal(grn.total_actual_cost_amount) - Decimal(grn.returned_credit_amount_vnd),
        )
        paid_now = Decimal(grn.paid_amount_vnd or 0)
        if net_after <= Decimal("0.00") or paid_now >= net_after:
            grn.payment_settlement_status = "PAID"
        elif paid_now > Decimal("0.00"):
            grn.payment_settlement_status = "PARTIALLY_PAID"
        else:
            grn.payment_settlement_status = "UNPAID"
        sync_po_settlement_status_in_tx(session, po)
    po.updated_at = now
    session.add(
        PurchaseOrderEvent(
            public_id=_gen_id("poev"),
            purchase_order_id=po.id,
            event_type="VENDOR_RETURN_POSTED",
            from_status=po.status,
            to_status=po.status,
            reference_code=vret.return_code,
            note=f"Xuất trả nhà cung cấp {vret.total_returned_base_qty} đơn vị từ {grn.receipt_code}: {payload.reason}"[:500],
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=ns,
        product_ids=changed_pids,
        actor_user_id=current_user.id,
        now=now,
    )
    session.commit()
    invalidate_catalog_cache(ns)
    session.expire_all()

    reloaded = (
        session.scalars(
            select(PurchaseVendorReturn)
            .options(selectinload(PurchaseVendorReturn.lines))
            .where(PurchaseVendorReturn.id == vret.id)
        )
        .unique()
        .one()
    )
    return _vret_to_item(
        reloaded,
        lots=_document_lots(session, [reloaded]),
        grn_map={grn.id: grn},
        po_map={po.id: po},
        sup_map={sup.id: sup},
        loc_map={loc.id: loc},
        prod_map=prod_by_id,
        actors=_resolve_user_names(session, [current_user.id]),
    )


@hide_cost_without_permission
def list_cost_snapshots(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    product_id: str | None = None,
) -> PurchaseCostSnapshotListResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    loc_map = _load_locations_map(session, source_namespace=ns)

    conds = [PurchaseCostSnapshot.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        conds.append(PurchaseCostSnapshot.location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns, OrgLocation.public_id == location_id.strip()
            )
        )
        if loc is None:
            raise PurchasingNotFoundError("Không tìm thấy địa điểm.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        conds.append(PurchaseCostSnapshot.location_id == loc.id)
    if product_id and product_id.strip():
        prod = resolve_product_by_identifier(
            session, source_namespace=ns, product_ref=product_id.strip()
        )
        conds.append(PurchaseCostSnapshot.product_id == prod.id)

    rows = session.scalars(
        select(PurchaseCostSnapshot)
        .where(*conds)
        .order_by(PurchaseCostSnapshot.occurred_at.desc(), PurchaseCostSnapshot.id.desc())
        .limit(80)
    ).all()

    prod_ids = {r.product_id for r in rows}
    sup_ids = {r.supplier_id for r in rows}
    po_ids = {r.purchase_order_id for r in rows}
    grn_ids = {r.goods_receipt_id for r in rows}
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    sup_map = (
        {s.id: s for s in session.scalars(select(Supplier).where(Supplier.id.in_(sup_ids))).all()}
        if sup_ids
        else {}
    )
    po_map = (
        {p.id: p for p in session.scalars(select(PurchaseOrder).where(PurchaseOrder.id.in_(po_ids))).all()}
        if po_ids
        else {}
    )
    grn_map = (
        {g.id: g for g in session.scalars(select(GoodsReceipt).where(GoodsReceipt.id.in_(grn_ids))).all()}
        if grn_ids
        else {}
    )

    items: list[PurchaseCostSnapshotItem] = []
    for r in rows:
        loc = loc_map.get(r.location_id)
        prod = prod_map.get(r.product_id)
        sup = sup_map.get(r.supplier_id)
        po = po_map.get(r.purchase_order_id)
        grn = grn_map.get(r.goods_receipt_id)
        items.append(
            PurchaseCostSnapshotItem(
                snapshot_id=r.public_id,
                location_id=loc.public_id if loc else "",
                location_name=loc.location_name if loc else str(r.location_id),
                product_id=prod.public_id if prod else "",
                external_product_id=prod.external_product_id if prod else str(r.product_id),
                product_code=prod.product_code if prod else None,
                product_name=prod.product_name if prod else str(r.product_id),
                supplier_id=sup.public_id if sup else "",
                supplier_name=sup.supplier_name if sup else str(r.supplier_id),
                purchase_order_id=po.public_id if po else "",
                po_code=po.po_code if po else str(r.purchase_order_id),
                goods_receipt_id=grn.public_id if grn else "",
                receipt_code=grn.receipt_code if grn else str(r.goods_receipt_id),
                event_type=r.event_type,  # type: ignore[arg-type]
                source_doc_code=r.source_doc_code,
                quantity_delta_base=int(r.quantity_delta_base),
                unit_cost_base=_fmt_4dp(r.unit_cost_base) or "0.00",
                line_total_cost_delta=format_decimal_amount(r.line_total_cost_delta) or "0.00",
                weighted_avg_verified_cost_after=_fmt_4dp(r.weighted_avg_verified_cost_after),
                verified_costed_qty_after=int(r.verified_costed_qty_after),
                verified_cost_pool_after=format_decimal_amount(r.verified_cost_pool_after) or "0.00",
                cost_basis_status="VERIFIED_RECEIPT_COST",
                occurred_at=r.occurred_at,
            )
        )
    return PurchaseCostSnapshotListResponse(items=items, total=len(items))
