"""Transactional customer returns, historical cost-at-issue reversal, and gross profitability service (FINANCE-31)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import secrets
from typing import Iterable, Sequence

from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import (
    FinanceConflictError,
    FinanceNotFoundError,
    InvalidFinanceOperationError,
    LocationAccessDeniedError,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import CommerceOrder
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.finance.cost_snapshots import add_sale_line_cost_snapshot_in_tx
from app.modules.finance.models import (
    SaleLineCostSnapshot,
    SalesCustomerReturn,
    SalesCustomerReturnLine,
)
from app.modules.finance.schemas import (
    CategoryProfitabilityRow,
    CreateCustomerReturnRequest,
    CustomerRefundMethod,
    CustomerRefundStatus,
    CustomerReturnDetailResponse,
    CustomerReturnLineInput,
    CustomerReturnLineView,
    CustomerReturnQuoteLineItem,
    CustomerReturnQuoteRequest,
    CustomerReturnQuoteResponse,
    CustomerReturnSummaryItem,
    CustomerReturnsListResponse,
    DailyProfitabilityPoint,
    InventoryValuationCoverageResponse,
    LocationProfitabilityRow,
    ProductProfitabilityRow,
    ProfitabilityCostCoverageStatus,
    ProfitabilityReportResponse,
    ReturnItemCondition,
    ReturnableSaleLineItem,
    ReturnableSaleOrderItem,
    ReturnableSalesListResponse,
    StockValuationCoverageRow,
    UpdateCustomerRefundRequest,
)
from app.modules.inventory.models import StockBalance
from app.modules.inventory.schemas import DashboardProfitOverviewBlock
from app.modules.inventory.lot_flow import take_back_in_tx
from app.modules.inventory.service import (
    _append_ledger_and_apply_balance,
    _compute_cost_coverage_status,
    _ensure_and_lock_balances,
    _sync_legacy_projections_for_products_in_tx,
    has_applied_cutover,
)
from app.modules.inventory.valuation import cumulative_share, value_customer_return
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.organization.service import ensure_org_baseline_for_namespace
from app.modules.products.models import Product, ProductCategory
from app.modules.products.profitability import hide_cost_without_permission
from app.modules.products.schemas import format_decimal_amount
from app.modules.sales.models import (
    OperationalSaleEvent,
    OperationalSaleLine,
    OperationalSaleOrder,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.repository import ONLINE_ORDER_CHANNELS
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.publication import queue_return_publication_in_tx
from app.modules.sales.sale_money import read_sale_money, refundable_for_return

ACCOUNTING_SCOPE_NOTE_VI = (
    "Chỉ số trình bày là lợi nhuận gộp vận hành trước chi phí quản lý, bán hàng và tài chính; "
    "không phải lợi nhuận ròng hay báo cáo kế toán chuẩn đã được doanh nghiệp phê duyệt. "
    "Doanh thu thuần sau trả hàng (net_revenue_after_returns_vnd) đã khấu trừ các phiếu trả hàng hoàn tất khỏi tổng doanh thu gộp bán hàng (gross_sales_revenue_vnd). "
    "Các giao dịch thiếu giá vốn nhập xác thực giữ nguyên trạng thái chưa xác định (tuyệt đối không gán giá vốn bằng 0)."
)

OPENING_VALUATION_NOTE_VI = (
    "Số lượng tồn kho từ mốc mở sổ đầu kỳ chưa có chứng từ giá vốn nhập ban đầu nên giá trị tồn mở sổ "
    "được đánh dấu chưa xác định. Hệ thống chỉ cộng giá trị hàng có phiếu nhập hoặc phiếu khai giá vốn theo chứng từ, và không tự dùng giá danh mục hiện hành làm giá vốn lịch sử."
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _gen_return_code(now: datetime) -> str:
    return f"THB-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"


def _round_vnd_int(val: Decimal) -> Decimal:
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def format_decimal_vnd(val: Decimal | int) -> str:
    return str(int(_round_vnd_int(Decimal(val))))


def _resolve_scope(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
) -> UserLocationScope:
    return resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )


def _resolve_user_names(session: Session, user_ids: Iterable[int | None]) -> dict[int, str]:
    ids = sorted({uid for uid in user_ids if uid is not None})
    if not ids:
        return {}
    rows = session.execute(
        select(AuthUser.id, AuthUser.display_name, AuthUser.username).where(AuthUser.id.in_(ids))
    ).all()
    return {int(uid): (dname or uname) for uid, dname, uname in rows}


def _hash_return_payload(payload: CreateCustomerReturnRequest) -> str:
    canonical = {
        "sale_id": payload.sale_id.strip(),
        "return_date": payload.return_date.isoformat() if payload.return_date else None,
        "return_reason_category": payload.return_reason_category,
        "return_reason": payload.return_reason,
        "refund_method": payload.refund_method,
        "refund_status": payload.refund_status,
        "refund_amount": str(payload.refund_amount) if payload.refund_amount is not None else None,
        "manual_refund_ref": payload.manual_refund_ref,
        "note": payload.note,
        "lines": [
            {
                "sale_line_id": l.sale_line_id.strip(),
                "item_condition": l.item_condition,
                "return_quantity_sold": int(l.return_quantity_sold),
                "line_note": l.line_note,
            }
            for l in payload.lines
        ],
    }
    raw = json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def _ensure_sale_line_cost_snapshot_in_tx(
    session: Session,
    *,
    sale: OperationalSaleOrder,
    line: OperationalSaleLine,
    lock_row: bool,
) -> SaleLineCostSnapshot:
    stmt = select(SaleLineCostSnapshot).where(
        SaleLineCostSnapshot.operational_sale_line_id == line.id
    )
    if lock_row:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    snap = session.scalar(stmt)
    if snap is not None:
        return snap

    # Sales posted before cost snapshots existed: rebuild one from the cost stored on the line itself.
    unit_cost = cogs_amt = None
    status_code = line.cost_basis_status_at_issue
    if status_code == "VERIFIED_WEIGHTED_AVG" and line.verified_unit_cost_at_issue is not None:
        unit_cost = Decimal(line.verified_unit_cost_at_issue).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        cogs_amt = _round_vnd_int(unit_cost * Decimal(line.issued_base_qty))
    elif status_code != "PARTIAL_OPENING_UNVERIFIED":
        status_code = "UNVERIFIED_OPENING_ONLY"
    snap = add_sale_line_cost_snapshot_in_tx(
        session,
        source_namespace=sale.source_namespace,
        location_id=sale.location_id,
        product_id=line.product_id,
        quantity_sold=int(line.quantity_sold),
        issued_base_qty=int(line.issued_base_qty),
        cost_status=status_code,
        unit_cost=unit_cost,
        cost_of_goods=cogs_amt,
        ledger_entry_public_id=line.ledger_entry_public_id,
        operational_sale_id=sale.id,
        operational_sale_line_id=line.id,
    )
    session.flush()
    return snap


@dataclass
class _ComputedReturnLine:
    sale_line: OperationalSaleLine
    cost_snapshot: SaleLineCostSnapshot
    item_condition: ReturnItemCondition
    return_quantity_sold: int
    return_base_qty: int
    remaining_qty_sold_after: int
    reversed_net_revenue_amount: Decimal
    reversed_tax_amount: Decimal
    max_refundable_line_amount: Decimal
    original_cost_basis_status: str
    original_unit_cost_base: Decimal | None
    original_line_cost_amount: Decimal | None
    restocked_cogs_reversed_amount: Decimal | None
    damaged_return_cost_amount: Decimal | None
    line_note: str | None


@dataclass
class _ComputedCustomerReturn:
    sale: OperationalSaleOrder
    loc: OrgLocation
    return_date: date
    lines: list[_ComputedReturnLine]
    total_returned_items_count: int
    total_returned_qty_sold: int
    total_returned_base_qty: int
    total_restocked_base_qty: int
    total_damaged_base_qty: int
    reversed_net_revenue_amount: Decimal
    reversed_tax_amount: Decimal
    max_refundable_amount: Decimal
    effective_refund_amount: Decimal
    effective_refund_method: CustomerRefundMethod
    effective_refund_status: CustomerRefundStatus
    debt_reduction_amount: Decimal
    outstanding_after_amount: Decimal
    has_unverified_cost_lines: bool
    verified_restocked_cogs_reversed_amount: Decimal | None
    verified_damaged_cost_amount: Decimal | None


def _compute_customer_return(
    session: Session,
    *,
    source_namespace: str,
    scope: UserLocationScope,
    sale_public_id: str,
    return_date_in: date | None,
    refund_method_in: CustomerRefundMethod | None,
    refund_status_in: CustomerRefundStatus | None,
    refund_amount_in: Decimal | None,
    lines_in: Sequence[CustomerReturnLineInput],
    lock_rows: bool,
) -> _ComputedCustomerReturn:
    sale_stmt = (
        select(OperationalSaleOrder)
        .options(selectinload(OperationalSaleOrder.lines))
        .where(
            OperationalSaleOrder.source_namespace == source_namespace,
            OperationalSaleOrder.public_id == sale_public_id.strip(),
        )
    )
    if lock_rows:
        sale_stmt = sale_stmt.with_for_update().execution_options(populate_existing=True)
    sale = session.scalar(sale_stmt)
    if sale is None:
        raise FinanceNotFoundError("Không tìm thấy đơn bán vận hành gốc.")

    loc = session.get(OrgLocation, sale.location_id)
    if loc is None:
        raise FinanceNotFoundError("Không tìm thấy cửa hàng của đơn bán gốc.")
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    if sale.status != "CONFIRMED":
        raise FinanceConflictError(
            "Chỉ đơn bán vận hành đã xác nhận xuất kho mới được lập phiếu trả hàng.",
            error_code="SALE_NOT_RETURNABLE",
        )

    eff_date = return_date_in or max(sale.sale_date, vietnam_date(_utc_now()))
    if eff_date < sale.sale_date:
        raise InvalidFinanceOperationError(
            f"Ngày khách trả hàng ({eff_date.isoformat()}) không được nhỏ hơn ngày bán hàng gốc ({sale.sale_date.isoformat()})."
        )

    sale_lines_by_pub = {ln.public_id: ln for ln in sale.lines}
    snapshots_by_line_id: dict[int, SaleLineCostSnapshot] = {}
    for ln in sorted(sale.lines, key=lambda x: x.id):
        snapshots_by_line_id[ln.id] = _ensure_sale_line_cost_snapshot_in_tx(
            session, sale=sale, line=ln, lock_row=lock_rows
        )

    # Track running cumulative counters per sale_line_id so multiple items (RESTOCKABLE + DAMAGED)
    # on the same sale_line_id in one request reconcile cleanly to 1 VND without over-return.
    running_state: dict[int, tuple[int, Decimal, Decimal, Decimal | None]] = {}
    for ln_id, snap in snapshots_by_line_id.items():
        prev_cost_total = (
            Decimal(snap.restocked_cogs_reversed_amount or 0)
            + Decimal(snap.damaged_return_cost_amount or 0)
            if snap.cost_basis_status == "VERIFIED_WEIGHTED_AVG" and snap.cogs_amount_at_issue is not None
            else None
        )
        running_state[ln_id] = (
            int(snap.returned_qty_sold),
            Decimal(snap.reversed_net_revenue_amount),
            Decimal(snap.reversed_tax_amount),
            prev_cost_total,
        )

    computed_lines: list[_ComputedReturnLine] = []
    for req_line in lines_in:
        sline = sale_lines_by_pub.get(req_line.sale_line_id.strip())
        if sline is None:
            raise FinanceNotFoundError(
                f"Dòng đơn bán '{req_line.sale_line_id}' không thuộc hóa đơn {sale.sale_code}."
            )
        snap = snapshots_by_line_id[sline.id]
        prev_qty, prev_net, prev_tax, prev_cost = running_state[sline.id]
        q_sold = int(req_line.return_quantity_sold)
        next_qty = prev_qty + q_sold
        sold_total = int(sline.quantity_sold)
        if next_qty > sold_total:
            rem = max(0, sold_total - prev_qty)
            raise FinanceConflictError(
                f"Mặt hàng '{sline.product_name_snapshot}' chỉ còn tối đa {rem} {sline.selling_unit_snapshot} có thể trả (yêu cầu trả {q_sold}).",
                error_code="RETURN_EXCEEDS_SOLD_QUANTITY",
            )

        conv = int(sline.unit_conversion_factor_snapshot)
        ret_base_qty = q_sold * conv
        if next_qty == sold_total:
            cum_net = Decimal(sline.line_net_revenue_amount)
            cum_tax = Decimal(sline.line_tax_amount)
        else:
            cum_net = _round_vnd_int(
                Decimal(sline.line_net_revenue_amount) * Decimal(next_qty) / Decimal(sold_total)
            )
            cum_tax = _round_vnd_int(
                Decimal(sline.line_tax_amount) * Decimal(next_qty) / Decimal(sold_total)
            )

        delta_net = max(Decimal("0"), cum_net - prev_net)
        delta_tax = max(Decimal("0"), cum_tax - prev_tax)
        max_ref_line = delta_net + delta_tax

        if (
            snap.cost_basis_status == "VERIFIED_WEIGHTED_AVG"
            and snap.unit_cost_base_at_issue is not None
            and snap.cogs_amount_at_issue is not None
            and prev_cost is not None
        ):
            orig_cost_amt: Decimal | None = cumulative_share(
                Decimal(snap.cogs_amount_at_issue), sold_total, prev_qty, q_sold
            )
            orig_unit_cost: Decimal | None = Decimal(snap.unit_cost_base_at_issue)
            if req_line.item_condition == "RESTOCKABLE":
                restock_cogs: Decimal | None = orig_cost_amt
                damaged_cost: Decimal | None = Decimal("0")
            else:
                restock_cogs = Decimal("0")
                damaged_cost = orig_cost_amt
            next_cost_state: Decimal | None = prev_cost + orig_cost_amt
        else:
            orig_cost_amt = None
            orig_unit_cost = None
            restock_cogs = None
            damaged_cost = None
            next_cost_state = None

        running_state[sline.id] = (next_qty, cum_net, cum_tax, next_cost_state)
        computed_lines.append(
            _ComputedReturnLine(
                sale_line=sline,
                cost_snapshot=snap,
                item_condition=req_line.item_condition,
                return_quantity_sold=q_sold,
                return_base_qty=ret_base_qty,
                remaining_qty_sold_after=sold_total - next_qty,
                reversed_net_revenue_amount=delta_net,
                reversed_tax_amount=delta_tax,
                max_refundable_line_amount=max_ref_line,
                original_cost_basis_status=snap.cost_basis_status,
                original_unit_cost_base=orig_unit_cost,
                original_line_cost_amount=orig_cost_amt,
                restocked_cogs_reversed_amount=restock_cogs,
                damaged_return_cost_amount=damaged_cost,
                line_note=req_line.line_note,
            )
        )

    tot_rev_net = sum((l.reversed_net_revenue_amount for l in computed_lines), Decimal("0"))
    tot_rev_tax = sum((l.reversed_tax_amount for l in computed_lines), Decimal("0"))
    max_refundable = tot_rev_net + tot_rev_tax

    money = read_sale_money(session, [sale.id])[sale.id]
    allowed_ceiling = refundable_for_return(
        total=Decimal(sale.grand_total_amount),
        collected=money.collected,
        returned=money.returned + max_refundable,
        refunded=money.refunded,
        value=max_refundable,
    )

    if sale.payment_status == "UNPAID_MANUAL" and allowed_ceiling == 0:
        if refund_amount_in is not None and refund_amount_in > Decimal("0"):
            raise FinanceConflictError(
                (
                    "Đơn bán gốc đang ở trạng thái chưa thu tiền nên không thể chi hoàn tiền lớn hơn 0 VND."
                    if money.collected == 0
                    else f"Khách còn nợ {format_decimal_vnd(money.owed)} VND nên giá trị hàng trả được trừ vào khoản nợ, không chi hoàn tiền."
                ),
                error_code="OVER_REFUND_BLOCKED",
            )
        if refund_status_in == "REFUNDED_MANUAL" and money.collected == 0:
            raise FinanceConflictError(
                "Đơn bán gốc chưa thu tiền nên không được đánh dấu đã chi hoàn tiền.",
                error_code="OVER_REFUND_BLOCKED",
            )
        eff_refund_amt = Decimal("0")
        eff_refund_status: CustomerRefundStatus = "NO_REFUND_UNPAID_ORDER"
        eff_refund_method: CustomerRefundMethod = "NONE_UNPAID_ORDER"
    else:
        if refund_amount_in is not None:
            eff_refund_amt = _round_vnd_int(refund_amount_in)
            if eff_refund_amt > allowed_ceiling:
                raise FinanceConflictError(
                    f"Số tiền hoàn ({format_decimal_vnd(eff_refund_amt)} VND) vượt trần hoàn hợp lệ ({format_decimal_vnd(allowed_ceiling)} VND).",
                    error_code="OVER_REFUND_BLOCKED",
                )
        else:
            eff_refund_amt = allowed_ceiling

        if refund_status_in == "NO_REFUND_UNPAID_ORDER":
            raise InvalidFinanceOperationError(
                "Trạng thái không phát sinh hoàn tiền chỉ dùng cho đơn gốc chưa thu tiền."
            )
        eff_refund_status = refund_status_in or "REFUNDED_MANUAL"

        if refund_method_in == "NONE_UNPAID_ORDER":
            raise InvalidFinanceOperationError(
                "Phương thức không hoàn tiền chỉ áp dụng cho đơn gốc chưa thu tiền."
            )
        default_method: CustomerRefundMethod = (
            sale.payment_method  # type: ignore[assignment]
            if sale.payment_method in ("CASH_MANUAL", "BANK_TRANSFER_MANUAL", "CARD_POS_MANUAL", "EWALLET_MANUAL")
            else "CASH_MANUAL"
        )
        eff_refund_method = refund_method_in or default_method

    owed_after = (
        max(
            Decimal("0"),
            Decimal(sale.grand_total_amount)
            - money.returned
            - max_refundable
            - money.collected
            + money.refunded
            + eff_refund_amt,
        )
        if money.owed > 0
        else Decimal("0")
    )

    has_unverified = any(l.original_cost_basis_status != "VERIFIED_WEIGHTED_AVG" for l in computed_lines)
    has_any_verified = any(l.original_cost_basis_status == "VERIFIED_WEIGHTED_AVG" for l in computed_lines)
    ver_restock_sum = (
        sum(
            (l.restocked_cogs_reversed_amount or Decimal("0") for l in computed_lines if l.original_cost_basis_status == "VERIFIED_WEIGHTED_AVG"),
            Decimal("0"),
        )
        if has_any_verified
        else None
    )
    ver_damaged_sum = (
        sum(
            (l.damaged_return_cost_amount or Decimal("0") for l in computed_lines if l.original_cost_basis_status == "VERIFIED_WEIGHTED_AVG"),
            Decimal("0"),
        )
        if has_any_verified
        else None
    )

    return _ComputedCustomerReturn(
        sale=sale,
        loc=loc,
        return_date=eff_date,
        lines=computed_lines,
        total_returned_items_count=len(computed_lines),
        total_returned_qty_sold=sum(l.return_quantity_sold for l in computed_lines),
        total_returned_base_qty=sum(l.return_base_qty for l in computed_lines),
        total_restocked_base_qty=sum(
            l.return_base_qty for l in computed_lines if l.item_condition == "RESTOCKABLE"
        ),
        total_damaged_base_qty=sum(
            l.return_base_qty for l in computed_lines if l.item_condition == "DAMAGED"
        ),
        reversed_net_revenue_amount=tot_rev_net,
        reversed_tax_amount=tot_rev_tax,
        max_refundable_amount=max_refundable,
        effective_refund_amount=eff_refund_amt,
        effective_refund_method=eff_refund_method,
        effective_refund_status=eff_refund_status,
        debt_reduction_amount=money.owed - owed_after,
        outstanding_after_amount=owed_after,
        has_unverified_cost_lines=has_unverified,
        verified_restocked_cogs_reversed_amount=ver_restock_sum,
        verified_damaged_cost_amount=ver_damaged_sum,
    )


@hide_cost_without_permission
def list_returnable_sales(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    q: str | None = None,
    only_with_remaining: bool = False,
) -> ReturnableSalesListResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    conds = [
        OperationalSaleOrder.source_namespace == ns,
        OperationalSaleOrder.status == "CONFIRMED",
    ]
    if scope.enforced and not scope.has_all_access:
        conds.append(OperationalSaleOrder.location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise FinanceNotFoundError("Không tìm thấy cửa hàng đã chọn.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        conds.append(OperationalSaleOrder.location_id == loc.id)

    if q and q.strip():
        cleaned = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pat = f"%{cleaned}%"
        conds.append(
            or_(
                OperationalSaleOrder.sale_code.ilike(pat, escape="\\"),
                OperationalSaleOrder.customer_display_label.ilike(pat, escape="\\"),
            )
        )

    rows = (
        session.execute(
            select(OperationalSaleOrder, OrgLocation)
            .join(OrgLocation, OrgLocation.id == OperationalSaleOrder.location_id)
            .options(selectinload(OperationalSaleOrder.lines))
            .where(*conds)
            .order_by(OperationalSaleOrder.sale_date.desc(), OperationalSaleOrder.id.desc())
            .limit(60)
        )
        .unique()
        .all()
    )

    sale_ids = [s.id for s, _ in rows]
    prod_ids = {l.product_id for s, _ in rows for l in s.lines}
    prod_pub_by_id = (
        {
            p.id: p.public_id
            for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()
        }
        if prod_ids
        else {}
    )
    snaps_by_line_id = (
        {
            sn.operational_sale_line_id: sn
            for sn in session.scalars(
                select(SaleLineCostSnapshot).where(
                    SaleLineCostSnapshot.operational_sale_id.in_(sale_ids)
                )
            ).all()
        }
        if sale_ids
        else {}
    )
    ret_stats_by_sale: dict[int, tuple[int, Decimal]] = {}
    if sale_ids:
        for sid, rcnt, rsum in session.execute(
            select(
                SalesCustomerReturn.operational_sale_id,
                func.count(SalesCustomerReturn.id),
                func.coalesce(func.sum(SalesCustomerReturn.refund_amount), 0),
            )
            .where(SalesCustomerReturn.operational_sale_id.in_(sale_ids))
            .group_by(SalesCustomerReturn.operational_sale_id)
        ).all():
            ret_stats_by_sale[int(sid)] = (int(rcnt or 0), Decimal(rsum or 0))

    money_by_sale = read_sale_money(session, sale_ids)
    out_items: list[ReturnableSaleOrderItem] = []
    for sale, loc in rows:
        rcnt, refunded_amt = ret_stats_by_sale.get(sale.id, (0, Decimal("0")))
        money = money_by_sale[sale.id]
        rem_order_ref = max(Decimal("0"), money.collected - refunded_amt)
        line_views: list[ReturnableSaleLineItem] = []
        any_rem = False
        for ln in sorted(sale.lines, key=lambda x: (x.line_number, x.id)):
            snap = snaps_by_line_id.get(ln.id)
            ret_q = int(snap.returned_qty_sold) if snap is not None else 0
            rem_q = max(0, int(ln.quantity_sold) - ret_q)
            if rem_q > 0:
                any_rem = True
            rev_net_already = Decimal(snap.reversed_net_revenue_amount) if snap is not None else Decimal("0")
            rev_tax_already = Decimal(snap.reversed_tax_amount) if snap is not None else Decimal("0")
            rem_line_ref = max(
                Decimal("0"),
                Decimal(ln.line_grand_total_amount) - (rev_net_already + rev_tax_already),
            )
            if snap is not None:
                c_status = snap.cost_basis_status
                u_cost = format_decimal_amount(snap.unit_cost_base_at_issue)
                c_amt = (
                    format_decimal_vnd(snap.cogs_amount_at_issue)
                    if snap.cogs_amount_at_issue is not None
                    else None
                )
            else:
                c_status = (
                    ln.cost_basis_status_at_issue
                    if ln.cost_basis_status_at_issue in ("VERIFIED_WEIGHTED_AVG", "PARTIAL_OPENING_UNVERIFIED", "UNVERIFIED_OPENING_ONLY")
                    else "UNVERIFIED_OPENING_ONLY"
                )
                u_cost = format_decimal_amount(ln.verified_unit_cost_at_issue)
                c_amt = (
                    format_decimal_vnd(Decimal(ln.verified_unit_cost_at_issue) * Decimal(ln.issued_base_qty))
                    if c_status == "VERIFIED_WEIGHTED_AVG" and ln.verified_unit_cost_at_issue is not None
                    else None
                )
            line_views.append(
                ReturnableSaleLineItem(
                    sale_line_id=ln.public_id,
                    line_number=int(ln.line_number),
                    product_id=prod_pub_by_id.get(ln.product_id, ln.external_product_id_snapshot),
                    external_product_id_snapshot=ln.external_product_id_snapshot,
                    product_name_snapshot=ln.product_name_snapshot,
                    category_name_snapshot=ln.category_name_snapshot,
                    selling_unit_snapshot=ln.selling_unit_snapshot,
                    base_stock_unit_snapshot=ln.base_stock_unit_snapshot,
                    unit_conversion_factor_snapshot=int(ln.unit_conversion_factor_snapshot),
                    unit_price_snapshot=format_decimal_vnd(ln.unit_price_snapshot),
                    quantity_sold=int(ln.quantity_sold),
                    issued_base_qty=int(ln.issued_base_qty),
                    already_returned_qty_sold=ret_q,
                    remaining_returnable_qty_sold=rem_q,
                    line_net_revenue_amount=format_decimal_vnd(ln.line_net_revenue_amount),
                    line_tax_amount=format_decimal_vnd(ln.line_tax_amount),
                    line_grand_total_amount=format_decimal_vnd(ln.line_grand_total_amount),
                    already_reversed_net_revenue_amount=format_decimal_vnd(rev_net_already),
                    already_reversed_tax_amount=format_decimal_vnd(rev_tax_already),
                    remaining_refundable_line_amount=format_decimal_vnd(rem_line_ref),
                    cost_basis_status_at_issue=c_status,  # type: ignore[arg-type]
                    verified_unit_cost_base_at_issue=u_cost,
                    verified_cogs_amount_at_issue=c_amt,
                )
            )

        if only_with_remaining and not any_rem:
            continue

        out_items.append(
            ReturnableSaleOrderItem(
                sale_id=sale.public_id,
                sale_code=sale.sale_code,
                sale_date=sale.sale_date,
                location_id=loc.public_id,
                location_code=loc.location_code,
                location_name=loc.location_name,
                customer_display_label=sale.customer_display_label or "Khách lẻ tại quầy",
                currency=sale.currency,
                payment_method=sale.payment_method,
                payment_status=money.payment_status,  # type: ignore[arg-type]
                net_revenue_amount=format_decimal_vnd(sale.net_revenue_amount),
                tax_amount=format_decimal_vnd(sale.tax_amount),
                grand_total_amount=format_decimal_vnd(sale.grand_total_amount),
                already_refunded_amount=format_decimal_vnd(refunded_amt),
                remaining_order_refundable_amount=format_decimal_vnd(rem_order_ref),
                outstanding_amount=format_decimal_vnd(money.owed),
                returns_count=rcnt,
                has_remaining_returnable_qty=any_rem,
                lines=line_views,
            )
        )

    return ReturnableSalesListResponse(items=out_items, total=len(out_items))


@hide_cost_without_permission
def quote_customer_return(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CustomerReturnQuoteRequest,
) -> CustomerReturnQuoteResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    comp = _compute_customer_return(
        session,
        source_namespace=ns,
        scope=scope,
        sale_public_id=payload.sale_id,
        return_date_in=payload.return_date,
        refund_method_in=payload.refund_method,
        refund_status_in=payload.refund_status,
        refund_amount_in=payload.refund_amount,
        lines_in=payload.lines,
        lock_rows=False,
    )
    # Rollback any lazy snapshot flush during read-only quote so quote stays strictly side-effect free
    session.rollback()
    return CustomerReturnQuoteResponse(
        sale_id=comp.sale.public_id,
        sale_code=comp.sale.sale_code,
        location_id=comp.loc.public_id,
        location_name=comp.loc.location_name,
        return_date=comp.return_date,
        currency=comp.sale.currency,
        total_returned_items_count=comp.total_returned_items_count,
        total_returned_qty_sold=comp.total_returned_qty_sold,
        total_returned_base_qty=comp.total_returned_base_qty,
        total_restocked_base_qty=comp.total_restocked_base_qty,
        total_damaged_base_qty=comp.total_damaged_base_qty,
        reversed_net_revenue_amount=format_decimal_vnd(comp.reversed_net_revenue_amount),
        reversed_tax_amount=format_decimal_vnd(comp.reversed_tax_amount),
        max_refundable_amount=format_decimal_vnd(comp.max_refundable_amount),
        effective_refund_amount=format_decimal_vnd(comp.effective_refund_amount),
        effective_refund_method=comp.effective_refund_method,
        effective_refund_status=comp.effective_refund_status,
        debt_reduction_amount=format_decimal_vnd(comp.debt_reduction_amount),
        outstanding_after_amount=format_decimal_vnd(comp.outstanding_after_amount),
        refund_execution_mode="MANUAL_RECORD_ONLY_NO_LIVE_BANK",
        has_unverified_cost_lines=comp.has_unverified_cost_lines,
        verified_restocked_cogs_reversed_amount=(
            format_decimal_vnd(comp.verified_restocked_cogs_reversed_amount)
            if comp.verified_restocked_cogs_reversed_amount is not None
            else None
        ),
        verified_damaged_cost_amount=(
            format_decimal_vnd(comp.verified_damaged_cost_amount)
            if comp.verified_damaged_cost_amount is not None
            else None
        ),
        lines=[
            CustomerReturnQuoteLineItem(
                sale_line_id=l.sale_line.public_id,
                external_product_id_snapshot=l.sale_line.external_product_id_snapshot,
                product_name_snapshot=l.sale_line.product_name_snapshot,
                selling_unit_snapshot=l.sale_line.selling_unit_snapshot,
                base_stock_unit_snapshot=l.sale_line.base_stock_unit_snapshot,
                item_condition=l.item_condition,
                return_quantity_sold=l.return_quantity_sold,
                return_base_qty=l.return_base_qty,
                remaining_qty_sold_after=l.remaining_qty_sold_after,
                reversed_net_revenue_amount=format_decimal_vnd(l.reversed_net_revenue_amount),
                reversed_tax_amount=format_decimal_vnd(l.reversed_tax_amount),
                max_refundable_line_amount=format_decimal_vnd(l.max_refundable_line_amount),
                original_cost_basis_status=l.original_cost_basis_status,  # type: ignore[arg-type]
                original_unit_cost_base=format_decimal_amount(l.original_unit_cost_base),
                original_line_cost_amount=(
                    format_decimal_vnd(l.original_line_cost_amount)
                    if l.original_line_cost_amount is not None
                    else None
                ),
                restocked_cogs_reversed_amount=(
                    format_decimal_vnd(l.restocked_cogs_reversed_amount)
                    if l.restocked_cogs_reversed_amount is not None
                    else None
                ),
                damaged_return_cost_amount=(
                    format_decimal_vnd(l.damaged_return_cost_amount)
                    if l.damaged_return_cost_amount is not None
                    else None
                ),
            )
            for l in comp.lines
        ],
    )


def _online_sales_of(session: Session, returns: Iterable[SalesCustomerReturn]) -> dict[int, tuple[CommerceOrder, date]]:
    """Online order and its sale date for each return that belongs to one, keyed by online order id."""
    ids = {r.commerce_order_id for r in returns if r.commerce_order_id is not None}
    if not ids:
        return {}
    return {
        int(order.id): (order, sold_on)
        for order, sold_on in session.execute(
            select(CommerceOrder, SalesOrder.order_date)
            .join(SalesOrder, SalesOrder.id == CommerceOrder.synced_sales_order_id)
            .where(CommerceOrder.id.in_(ids))
        )
    }


def _return_origin(
    ret: SalesCustomerReturn, counter_sale: OperationalSaleOrder | None, online: dict[int, tuple[CommerceOrder, date]]
) -> dict[str, object]:
    if counter_sale is not None:
        return {
            "sale_id": counter_sale.public_id,
            "sale_code": counter_sale.sale_code,
            "sale_date": counter_sale.sale_date,
            "customer_display_label": counter_sale.customer_display_label or "Khách lẻ tại quầy",
        }
    order, sold_on = online[int(ret.commerce_order_id or 0)]
    return {
        "sale_origin": "ONLINE",
        "online_order_id": order.public_id,
        "sale_code": order.order_code,
        "sale_date": sold_on,
        "customer_display_label": "Khách mua trực tuyến",
    }


def _load_return_detail(
    session: Session,
    *,
    source_namespace: str,
    return_public_id: str,
    scope: UserLocationScope,
    idempotent_replay: bool = False,
) -> CustomerReturnDetailResponse:
    ret = (
        session.scalars(
            select(SalesCustomerReturn)
            .options(selectinload(SalesCustomerReturn.lines))
            .where(
                SalesCustomerReturn.source_namespace == source_namespace,
                SalesCustomerReturn.public_id == return_public_id.strip(),
            )
        )
        .unique()
        .first()
    )
    if ret is None:
        raise FinanceNotFoundError("Không tìm thấy phiếu trả hàng khách.")

    loc = session.get(OrgLocation, ret.location_id)
    if loc is None:
        raise FinanceNotFoundError("Không tìm thấy cửa hàng của phiếu trả hàng.")
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    sale = session.get(OperationalSaleOrder, ret.operational_sale_id) if ret.operational_sale_id else None

    sale_line_ids = {l.operational_sale_line_id for l in ret.lines if l.operational_sale_line_id is not None}
    sline_pub_by_id = (
        {
            sl.id: sl.public_id
            for sl in session.scalars(
                select(OperationalSaleLine).where(OperationalSaleLine.id.in_(sale_line_ids))
            ).all()
        }
        if sale_line_ids
        else {}
    )
    prod_ids = {l.product_id for l in ret.lines}
    prod_pub_by_id = (
        {
            p.id: p.public_id
            for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()
        }
        if prod_ids
        else {}
    )
    actors = _resolve_user_names(session, [ret.created_by_user_id, ret.refunded_by_user_id])

    return CustomerReturnDetailResponse(
        return_id=ret.public_id,
        return_code=ret.return_code,
        status="POSTED",
        **_return_origin(ret, sale, _online_sales_of(session, [ret])),  # type: ignore[arg-type]
        return_date=ret.return_date,
        location_id=loc.public_id,
        location_code=loc.location_code,
        location_name=loc.location_name,
        currency=ret.currency,
        return_reason_category=ret.return_reason_category,  # type: ignore[arg-type]
        return_reason=ret.return_reason,
        total_returned_items_count=int(ret.total_returned_items_count),
        total_returned_qty_sold=int(ret.total_returned_qty_sold),
        total_returned_base_qty=int(ret.total_returned_base_qty),
        total_restocked_base_qty=int(ret.total_restocked_base_qty),
        total_damaged_base_qty=int(ret.total_damaged_base_qty),
        total_not_returned_base_qty=int(ret.total_not_returned_base_qty),
        reversed_net_revenue_amount=format_decimal_vnd(ret.reversed_net_revenue_amount),
        reversed_tax_amount=format_decimal_vnd(ret.reversed_tax_amount),
        max_refundable_amount=format_decimal_vnd(ret.max_refundable_amount),
        refund_amount=format_decimal_vnd(ret.refund_amount),
        refund_method=ret.refund_method,  # type: ignore[arg-type]
        refund_status=ret.refund_status,  # type: ignore[arg-type]
        refund_execution_mode="MANUAL_RECORD_ONLY_NO_LIVE_BANK",
        manual_refund_ref=ret.manual_refund_ref,
        has_unverified_cost_lines=bool(ret.has_unverified_cost_lines),
        verified_restocked_cogs_reversed_amount=(
            format_decimal_vnd(ret.verified_restocked_cogs_reversed_amount)
            if ret.verified_restocked_cogs_reversed_amount is not None
            else None
        ),
        verified_damaged_cost_amount=(
            format_decimal_vnd(ret.verified_damaged_cost_amount)
            if ret.verified_damaged_cost_amount is not None
            else None
        ),
        created_by_display_name=actors.get(ret.created_by_user_id, "Nhân viên"),
        refunded_by_display_name=(
            actors.get(ret.refunded_by_user_id) if ret.refunded_by_user_id else None
        ),
        refunded_at=ret.refunded_at,
        created_at=ret.created_at,
        note=ret.note,
        idempotent_replay=idempotent_replay,
        lines=[
            CustomerReturnLineView(
                return_line_id=l.public_id,
                sale_line_id=sline_pub_by_id.get(l.operational_sale_line_id),
                product_id=prod_pub_by_id.get(l.product_id, l.external_product_id_snapshot),
                external_product_id_snapshot=l.external_product_id_snapshot,
                product_name_snapshot=l.product_name_snapshot,
                category_name_snapshot=l.category_name_snapshot,
                selling_unit_snapshot=l.selling_unit_snapshot,
                base_stock_unit_snapshot=l.base_stock_unit_snapshot,
                unit_conversion_factor_snapshot=int(l.unit_conversion_factor_snapshot),
                item_condition=l.item_condition,  # type: ignore[arg-type]
                return_quantity_sold=int(l.return_quantity_sold),
                return_base_qty=int(l.return_base_qty),
                reversed_net_revenue_amount=format_decimal_vnd(l.reversed_net_revenue_amount),
                reversed_tax_amount=format_decimal_vnd(l.reversed_tax_amount),
                max_refundable_line_amount=format_decimal_vnd(l.max_refundable_line_amount),
                original_cost_basis_status=l.original_cost_basis_status,  # type: ignore[arg-type]
                original_unit_cost_base=format_decimal_amount(l.original_unit_cost_base),
                original_line_cost_amount=(
                    format_decimal_vnd(l.original_line_cost_amount)
                    if l.original_line_cost_amount is not None
                    else None
                ),
                restocked_cogs_reversed_amount=(
                    format_decimal_vnd(l.restocked_cogs_reversed_amount)
                    if l.restocked_cogs_reversed_amount is not None
                    else None
                ),
                damaged_return_cost_amount=(
                    format_decimal_vnd(l.damaged_return_cost_amount)
                    if l.damaged_return_cost_amount is not None
                    else None
                ),
                restock_ledger_entry_public_id=l.restock_ledger_entry_public_id,
                damage_writeoff_ledger_entry_public_id=l.damage_writeoff_ledger_entry_public_id,
                line_note=l.line_note,
            )
            for l in ret.lines
        ],
    )


@hide_cost_without_permission
def create_customer_return(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateCustomerReturnRequest,
) -> tuple[CustomerReturnDetailResponse, bool]:
    """Post a partial/full customer return atomically under row locks. Returns (detail, is_idempotent_replay)."""
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    req_hash = _hash_return_payload(payload)
    if payload.idempotency_key:
        existing = session.scalar(
            select(SalesCustomerReturn).where(
                SalesCustomerReturn.source_namespace == ns,
                SalesCustomerReturn.idempotency_key == payload.idempotency_key,
            )
        )
        if existing is not None:
            if existing.payload_hash and existing.payload_hash != req_hash:
                raise FinanceConflictError(
                    "Khóa chống gửi lặp phiếu trả hàng đã được dùng cho nội dung khác.",
                    error_code="IDEMPOTENCY_KEY_CONFLICT",
                )
            return (
                _load_return_detail(
                    session,
                    source_namespace=ns,
                    return_public_id=existing.public_id,
                    scope=scope,
                    idempotent_replay=True,
                ),
                True,
            )

    if not has_applied_cutover(session, source_namespace=ns):
        raise FinanceConflictError(
            "Sổ kho chưa áp dụng Mở sổ đầu kỳ nên chưa thể ghi nhận nhập trả hàng.",
            error_code="STOCK_LEDGER_NOT_ACTIVE",
        )

    comp = _compute_customer_return(
        session,
        source_namespace=ns,
        scope=scope,
        sale_public_id=payload.sale_id,
        return_date_in=payload.return_date,
        refund_method_in=payload.refund_method,
        refund_status_in=payload.refund_status,
        refund_amount_in=payload.refund_amount,
        lines_in=payload.lines,
        lock_rows=True,
    )

    now = _utc_now()
    pairs = sorted({(comp.loc.id, l.sale_line.product_id) for l in comp.lines})
    locked_bals = _ensure_and_lock_balances(
        session,
        source_namespace=ns,
        pairs=pairs,
        now=now,
    )

    ret = SalesCustomerReturn(
        public_id=_gen_id("cret"),
        source_namespace=ns,
        return_code=_gen_return_code(now),
        operational_sale_id=comp.sale.id,
        location_id=comp.loc.id,
        status="POSTED",
        return_date=comp.return_date,
        currency=comp.sale.currency,
        return_reason_category=payload.return_reason_category,
        return_reason=payload.return_reason,
        total_returned_items_count=comp.total_returned_items_count,
        total_returned_qty_sold=comp.total_returned_qty_sold,
        total_returned_base_qty=comp.total_returned_base_qty,
        total_restocked_base_qty=comp.total_restocked_base_qty,
        total_damaged_base_qty=comp.total_damaged_base_qty,
        reversed_net_revenue_amount=comp.reversed_net_revenue_amount,
        reversed_tax_amount=comp.reversed_tax_amount,
        max_refundable_amount=comp.max_refundable_amount,
        refund_amount=comp.effective_refund_amount,
        refund_method=comp.effective_refund_method,
        refund_status=comp.effective_refund_status,
        refund_execution_mode="MANUAL_RECORD_ONLY_NO_LIVE_BANK",
        manual_refund_ref=payload.manual_refund_ref,
        refunded_at=now if comp.effective_refund_status == "REFUNDED_MANUAL" else None,
        refunded_by_user_id=(
            current_user.id if comp.effective_refund_status == "REFUNDED_MANUAL" else None
        ),
        has_unverified_cost_lines=comp.has_unverified_cost_lines,
        verified_restocked_cogs_reversed_amount=comp.verified_restocked_cogs_reversed_amount,
        verified_damaged_cost_amount=comp.verified_damaged_cost_amount,
        idempotency_key=payload.idempotency_key,
        payload_hash=req_hash if payload.idempotency_key else None,
        note=payload.note,
        created_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(ret)
    session.flush()

    restocked_pids: set[int] = set()
    for idx, cl in enumerate(comp.lines):
        bal = locked_bals[(comp.loc.id, cl.sale_line.product_id)]
        snap = cl.cost_snapshot
        snap.returned_qty_sold = int(snap.returned_qty_sold) + cl.return_quantity_sold
        snap.returned_base_qty = int(snap.returned_base_qty) + cl.return_base_qty
        snap.reversed_net_revenue_amount = (
            Decimal(snap.reversed_net_revenue_amount) + cl.reversed_net_revenue_amount
        )
        snap.reversed_tax_amount = Decimal(snap.reversed_tax_amount) + cl.reversed_tax_amount
        snap.updated_at = now

        is_ver = (
            cl.original_cost_basis_status == "VERIFIED_WEIGHTED_AVG"
            and cl.original_unit_cost_base is not None
        )
        ledger_cost_status = "VERIFIED_RECEIPT_COST" if is_ver else "UNVERIFIED_OPENING_COST"
        ledger_unit_cost = (
            cl.original_unit_cost_base.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if is_ver and cl.original_unit_cost_base is not None
            else None
        )

        restock_pub_id: str | None = None
        dmg_out_pub_id: str | None = None

        if cl.item_condition == "RESTOCKABLE":
            snap.restocked_base_qty = int(snap.restocked_base_qty) + cl.return_base_qty
            if is_ver and cl.restocked_cogs_reversed_amount is not None:
                snap.restocked_cogs_reversed_amount = (
                    Decimal(snap.restocked_cogs_reversed_amount or 0)
                    + cl.restocked_cogs_reversed_amount
                )
            restock_entry = _append_ledger_and_apply_balance(
                session,
                balance=bal,
                movement_type="CUSTOMER_RETURN_RESTOCK",
                quantity_delta=cl.return_base_qty,
                reference_doc_type="CUSTOMER_RETURN",
                reference_doc_id=ret.public_id,
                reference_code=ret.return_code,
                reason=(
                    f"Nhập lại kho hàng khách trả còn nguyên vẹn theo phiếu {ret.return_code} "
                    f"(từ {comp.sale.sale_code})"
                )[:500],
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=f"cret_rst:{ret.public_id}:{idx}"[:64],
                valuation=value_customer_return(
                    cl.return_base_qty, cl.original_unit_cost_base, cl.restocked_cogs_reversed_amount
                ),
            )
            take_back_in_tx(
                session,
                balance=bal,
                entry=restock_entry,
                sale_id=comp.sale.public_id,
                damaged=False,
                actor_user_id=current_user.id,
                now=now,
            )
            restock_pub_id = restock_entry.public_id
            restocked_pids.add(cl.sale_line.product_id)
        else:
            snap.damaged_base_qty = int(snap.damaged_base_qty) + cl.return_base_qty
            if is_ver and cl.damaged_return_cost_amount is not None:
                snap.damaged_return_cost_amount = (
                    Decimal(snap.damaged_return_cost_amount or 0)
                    + cl.damaged_return_cost_amount
                )

            dmg_in = _append_ledger_and_apply_balance(
                session,
                balance=bal,
                movement_type="CUSTOMER_RETURN_DAMAGED_IN",
                quantity_delta=cl.return_base_qty,
                reference_doc_type="CUSTOMER_RETURN",
                reference_doc_id=ret.public_id,
                reference_code=ret.return_code,
                reason=(
                    f"Tiếp nhận hàng khách trả hư hỏng tại quầy theo phiếu {ret.return_code} "
                    f"(từ {comp.sale.sale_code})"
                )[:500],
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=f"cret_dmgin:{ret.public_id}:{idx}"[:64],
                unit_cost=ledger_unit_cost,
                cost_basis_status=ledger_cost_status,
            )
            dmg_out = _append_ledger_and_apply_balance(
                session,
                balance=bal,
                movement_type="CUSTOMER_RETURN_DAMAGE_WRITEOFF",
                quantity_delta=-cl.return_base_qty,
                reference_doc_type="CUSTOMER_RETURN",
                reference_doc_id=ret.public_id,
                reference_code=ret.return_code,
                reason=(
                    f"Xuất hủy hàng khách trả lỗi không nhập lại tồn khả dụng ({ret.return_code})"
                )[:500],
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=f"cret_dmgout:{ret.public_id}:{idx}"[:64],
                lots_out=[],  # the same units that just came in; no lot on the shelf changes
                unit_cost=ledger_unit_cost,
                cost_basis_status=ledger_cost_status,
            )
            restock_pub_id = dmg_in.public_id
            dmg_out_pub_id = dmg_out.public_id

        session.add(
            SalesCustomerReturnLine(
                public_id=_gen_id("crel"),
                customer_return_id=ret.id,
                source_namespace=ns,
                operational_sale_line_id=cl.sale_line.id,
                product_id=cl.sale_line.product_id,
                external_product_id_snapshot=cl.sale_line.external_product_id_snapshot,
                product_name_snapshot=cl.sale_line.product_name_snapshot,
                category_name_snapshot=cl.sale_line.category_name_snapshot,
                selling_unit_snapshot=cl.sale_line.selling_unit_snapshot,
                base_stock_unit_snapshot=cl.sale_line.base_stock_unit_snapshot,
                unit_conversion_factor_snapshot=int(cl.sale_line.unit_conversion_factor_snapshot),
                item_condition=cl.item_condition,
                return_quantity_sold=cl.return_quantity_sold,
                return_base_qty=cl.return_base_qty,
                reversed_net_revenue_amount=cl.reversed_net_revenue_amount,
                reversed_tax_amount=cl.reversed_tax_amount,
                max_refundable_line_amount=cl.max_refundable_line_amount,
                original_cost_basis_status=cl.original_cost_basis_status,
                original_unit_cost_base=cl.original_unit_cost_base,
                original_line_cost_amount=cl.original_line_cost_amount,
                restocked_cogs_reversed_amount=cl.restocked_cogs_reversed_amount,
                damaged_return_cost_amount=cl.damaged_return_cost_amount,
                restock_ledger_entry_public_id=restock_pub_id,
                damage_writeoff_ledger_entry_public_id=dmg_out_pub_id,
                line_note=cl.line_note,
            )
        )

    if restocked_pids:
        _sync_legacy_projections_for_products_in_tx(
            session,
            source_namespace=ns,
            product_ids=sorted(restocked_pids),
            actor_user_id=current_user.id,
            now=now,
        )

    session.add(
        OperationalSaleEvent(
            public_id=_gen_id("opse"),
            operational_sale_id=comp.sale.id,
            source_namespace=ns,
            event_type="CUSTOMER_RETURN_POSTED",
            from_status="CONFIRMED",
            to_status="CONFIRMED",
            summary_vi=(
                f"Ghi nhận phiếu trả hàng {ret.return_code} ({ret.total_returned_base_qty} đơn vị tồn, "
                f"nhập lại {ret.total_restocked_base_qty}, hỏng {ret.total_damaged_base_qty}; "
                f"hoàn thủ công {format_decimal_vnd(ret.refund_amount)} VND)."
            )[:500],
            actor_user_id=current_user.id,
            created_at=now,
        )
    )

    profile = resolve_sales_source_profile(settings, None)
    queue_return_publication_in_tx(
        session,
        profile=profile,
        customer_return=ret,
        data_classification=profile.data_classification,
        actor_user_id=current_user.id,
        now=now,
    )

    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if payload.idempotency_key:
            raced = session.scalar(
                select(SalesCustomerReturn).where(
                    SalesCustomerReturn.source_namespace == ns,
                    SalesCustomerReturn.idempotency_key == payload.idempotency_key,
                )
            )
            if raced is not None:
                if raced.payload_hash and raced.payload_hash != req_hash:
                    raise FinanceConflictError(
                        "Khóa chống gửi lặp phiếu trả hàng đã được dùng cho nội dung khác.",
                        error_code="IDEMPOTENCY_KEY_CONFLICT",
                    ) from exc
                return (
                    _load_return_detail(
                        session,
                        source_namespace=ns,
                        return_public_id=raced.public_id,
                        scope=scope,
                        idempotent_replay=True,
                    ),
                    True,
                )
        raise FinanceConflictError(
            "Không thể ghi sổ phiếu trả hàng do xung đột đồng thời; vui lòng thử lại."
        ) from exc

    invalidate_catalog_cache(ns)
    from app.modules.analytics.live_today import notify_live_sale_recorded

    notify_live_sale_recorded(ns)
    session.expire_all()
    return (
        _load_return_detail(
            session,
            source_namespace=ns,
            return_public_id=ret.public_id,
            scope=scope,
            idempotent_replay=False,
        ),
        False,
    )


@hide_cost_without_permission
def get_customer_return_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    return_id: str,
) -> CustomerReturnDetailResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    return _load_return_detail(
        session,
        source_namespace=ns,
        return_public_id=return_id,
        scope=scope,
    )


@hide_cost_without_permission
def list_customer_returns(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    refund_status: str | None = None,
    item_condition: str | None = None,
    q: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 20,
) -> CustomerReturnsListResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    conds = [SalesCustomerReturn.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        conds.append(SalesCustomerReturn.location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise FinanceNotFoundError("Không tìm thấy cửa hàng đã chọn.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        conds.append(SalesCustomerReturn.location_id == loc.id)

    if refund_status and refund_status.strip():
        conds.append(SalesCustomerReturn.refund_status == refund_status.strip().upper())
    if item_condition and item_condition.strip() in ("RESTOCKABLE", "DAMAGED", "NOT_RETURNED"):
        cond_ex = (
            select(SalesCustomerReturnLine.id)
            .where(
                SalesCustomerReturnLine.customer_return_id == SalesCustomerReturn.id,
                SalesCustomerReturnLine.item_condition == item_condition.strip(),
            )
            .correlate(SalesCustomerReturn)
            .exists()
        )
        conds.append(cond_ex)
    if date_from is not None:
        conds.append(SalesCustomerReturn.return_date >= date_from)
    if date_to is not None:
        conds.append(SalesCustomerReturn.return_date <= date_to)
    if q and q.strip():
        cleaned = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pat = f"%{cleaned}%"
        line_ex = (
            select(SalesCustomerReturnLine.id)
            .where(
                SalesCustomerReturnLine.customer_return_id == SalesCustomerReturn.id,
                or_(
                    SalesCustomerReturnLine.external_product_id_snapshot.ilike(pat, escape="\\"),
                    SalesCustomerReturnLine.product_name_snapshot.ilike(pat, escape="\\"),
                ),
            )
            .correlate(SalesCustomerReturn)
            .exists()
        )
        conds.append(
            or_(
                SalesCustomerReturn.return_code.ilike(pat, escape="\\"),
                OperationalSaleOrder.sale_code.ilike(pat, escape="\\"),
                CommerceOrder.order_code.ilike(pat, escape="\\"),
                line_ex,
            )
        )

    total = int(
        session.scalar(
            select(func.count(SalesCustomerReturn.id))
            .select_from(SalesCustomerReturn)
            .outerjoin(OperationalSaleOrder, OperationalSaleOrder.id == SalesCustomerReturn.operational_sale_id)
            .outerjoin(CommerceOrder, CommerceOrder.id == SalesCustomerReturn.commerce_order_id)
            .where(*conds)
        )
        or 0
    )
    offset = (page - 1) * page_size
    rows = session.execute(
        select(SalesCustomerReturn, OperationalSaleOrder, OrgLocation)
        .outerjoin(OperationalSaleOrder, OperationalSaleOrder.id == SalesCustomerReturn.operational_sale_id)
        .outerjoin(CommerceOrder, CommerceOrder.id == SalesCustomerReturn.commerce_order_id)
        .join(OrgLocation, OrgLocation.id == SalesCustomerReturn.location_id)
        .where(*conds)
        .order_by(SalesCustomerReturn.return_date.desc(), SalesCustomerReturn.id.desc())
        .offset(offset)
        .limit(page_size)
    ).all()

    actors = _resolve_user_names(
        session,
        [uid for r, _, _ in rows for uid in (r.created_by_user_id, r.refunded_by_user_id)],
    )
    online = _online_sales_of(session, [r for r, _, _ in rows])
    items = [
        CustomerReturnSummaryItem(
            return_id=r.public_id,
            return_code=r.return_code,
            status="POSTED",
            **_return_origin(r, s, online),  # type: ignore[arg-type]
            return_date=r.return_date,
            location_id=loc.public_id,
            location_code=loc.location_code,
            location_name=loc.location_name,
            currency=r.currency,
            return_reason_category=r.return_reason_category,  # type: ignore[arg-type]
            return_reason=r.return_reason,
            total_returned_items_count=int(r.total_returned_items_count),
            total_returned_qty_sold=int(r.total_returned_qty_sold),
            total_returned_base_qty=int(r.total_returned_base_qty),
            total_restocked_base_qty=int(r.total_restocked_base_qty),
            total_damaged_base_qty=int(r.total_damaged_base_qty),
            total_not_returned_base_qty=int(r.total_not_returned_base_qty),
            reversed_net_revenue_amount=format_decimal_vnd(r.reversed_net_revenue_amount),
            reversed_tax_amount=format_decimal_vnd(r.reversed_tax_amount),
            max_refundable_amount=format_decimal_vnd(r.max_refundable_amount),
            refund_amount=format_decimal_vnd(r.refund_amount),
            refund_method=r.refund_method,  # type: ignore[arg-type]
            refund_status=r.refund_status,  # type: ignore[arg-type]
            refund_execution_mode="MANUAL_RECORD_ONLY_NO_LIVE_BANK",
            manual_refund_ref=r.manual_refund_ref,
            has_unverified_cost_lines=bool(r.has_unverified_cost_lines),
            verified_restocked_cogs_reversed_amount=(
                format_decimal_vnd(r.verified_restocked_cogs_reversed_amount)
                if r.verified_restocked_cogs_reversed_amount is not None
                else None
            ),
            verified_damaged_cost_amount=(
                format_decimal_vnd(r.verified_damaged_cost_amount)
                if r.verified_damaged_cost_amount is not None
                else None
            ),
            created_by_display_name=actors.get(r.created_by_user_id, "Nhân viên"),
            refunded_by_display_name=(
                actors.get(r.refunded_by_user_id) if r.refunded_by_user_id else None
            ),
            refunded_at=r.refunded_at,
            created_at=r.created_at,
        )
        for r, s, loc in rows
    ]
    return CustomerReturnsListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@hide_cost_without_permission
def update_customer_return_refund(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    return_id: str,
    payload: UpdateCustomerRefundRequest,
) -> CustomerReturnDetailResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    ret = session.scalar(
        select(SalesCustomerReturn)
        .where(
            SalesCustomerReturn.source_namespace == ns,
            SalesCustomerReturn.public_id == return_id.strip(),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if ret is None:
        raise FinanceNotFoundError("Không tìm thấy phiếu trả hàng khách.")

    loc = session.get(OrgLocation, ret.location_id)
    if loc is None:
        raise FinanceNotFoundError("Không tìm thấy cửa hàng của phiếu trả hàng.")
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    if ret.operational_sale_id is None:
        raise FinanceConflictError(
            "Đây là hàng trả của đơn trực tuyến. Hãy hoàn tiền ngay trên đơn đó để số tiền không bị ghi hai lần.",
            error_code="REFUND_ON_ONLINE_ORDER",
        )
    if ret.refund_status == "NO_REFUND_UNPAID_ORDER":
        raise FinanceConflictError(
            "Phiếu trả hàng của đơn chưa thu tiền không phát sinh giao dịch hoàn tiền.",
            error_code="OVER_REFUND_BLOCKED",
        )

    if ret.refund_status == "REFUNDED_MANUAL":
        if payload.idempotency_key and ret.refund_settlement_idempotency_key == payload.idempotency_key:
            session.rollback()
            return _load_return_detail(
                session,
                source_namespace=ns,
                return_public_id=ret.public_id,
                scope=scope,
                idempotent_replay=True,
            )
        raise FinanceConflictError(
            "Phiếu trả hàng đã hoàn tất hoàn tiền thủ công trước đó; không được chi hoàn lần hai.",
            error_code="REFUND_ALREADY_SETTLED",
        )

    sale = session.get(OperationalSaleOrder, ret.operational_sale_id, with_for_update=True)
    assert sale is not None
    money = read_sale_money(session, [sale.id])[sale.id]
    allowed_ceiling = refundable_for_return(
        total=Decimal(sale.grand_total_amount),
        collected=money.collected,
        returned=money.returned,
        refunded=money.refunded - Decimal(ret.refund_amount),
        value=Decimal(ret.max_refundable_amount),
    )

    next_amt = (
        _round_vnd_int(payload.refund_amount)
        if payload.refund_amount is not None
        else Decimal(ret.refund_amount)
    )
    if next_amt > allowed_ceiling:
        raise FinanceConflictError(
            f"Số tiền hoàn ({format_decimal_vnd(next_amt)} VND) vượt trần hoàn tối đa ({format_decimal_vnd(allowed_ceiling)} VND).",
            error_code="OVER_REFUND_BLOCKED",
        )

    now = _utc_now()
    ret.refund_amount = next_amt
    if payload.refund_method is not None:
        ret.refund_method = payload.refund_method
    if payload.manual_refund_ref is not None:
        ret.manual_refund_ref = payload.manual_refund_ref
    ret.refund_status = payload.refund_status
    if payload.refund_status == "REFUNDED_MANUAL":
        ret.refunded_at = now
        ret.refunded_by_user_id = current_user.id
        ret.refund_settlement_idempotency_key = payload.idempotency_key
    ret.updated_at = now
    session.commit()
    session.expire_all()
    return _load_return_detail(
        session,
        source_namespace=ns,
        return_public_id=ret.public_id,
        scope=scope,
    )


def _derive_coverage_status(
    *,
    has_activity: bool,
    verified_count: int,
    unverified_count: int,
) -> ProfitabilityCostCoverageStatus:
    if not has_activity or (verified_count == 0 and unverified_count == 0):
        return "NO_SALES_ACTIVITY"
    if unverified_count == 0 and verified_count > 0:
        return "FULL_VERIFIED"
    if verified_count > 0 and unverified_count > 0:
        return "PARTIAL_VERIFIED"
    return "NO_VERIFIED_COST"


def _coverage_pct(
    *,
    status: ProfitabilityCostCoverageStatus,
    verified_net_rev: Decimal,
    total_net_rev: Decimal,
) -> float | None:
    if status == "NO_SALES_ACTIVITY":
        return None
    if status == "FULL_VERIFIED":
        return 100.0
    if status == "NO_VERIFIED_COST":
        return 0.0
    if total_net_rev <= 0:
        return None
    return round(float((verified_net_rev / total_net_rev) * Decimal("100")), 2)


def _margin_pct(profit: Decimal | None, net_rev: Decimal) -> float | None:
    if profit is None or net_rev <= 0:
        return None
    return round(float((profit / net_rev) * Decimal("100")), 2)


@hide_cost_without_permission
def get_profitability_report(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    location_id: str | None = None,
    category: str | None = None,
    product_id: str | None = None,
) -> ProfitabilityReportResponse:
    if start_date and end_date and start_date > end_date:
        raise InvalidFinanceOperationError("Ngày bắt đầu không được lớn hơn ngày kết thúc.")

    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    loc_rows = session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    loc_by_id = {int(l.id): l for l in loc_rows}
    loc_by_pub = {l.public_id: l for l in loc_rows}

    filter_loc: OrgLocation | None = None
    if location_id and location_id.strip():
        filter_loc = loc_by_pub.get(location_id.strip())
        if filter_loc is None:
            raise FinanceNotFoundError("Không tìm thấy đơn vị/cửa hàng đã chọn.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, filter_loc.public_id)

    prod_rows = (
        session.scalars(
            select(Product)
            .options(joinedload(Product.category))
            .where(Product.source_namespace == ns)
        )
        .unique()
        .all()
    )
    prod_by_id = {int(p.id): p for p in prod_rows}
    prod_by_ext = {p.external_product_id: p for p in prod_rows}
    prod_by_pub = {p.public_id: p for p in prod_rows}

    filter_prod: Product | None = None
    filter_ext_sku: str | None = None
    if product_id and product_id.strip():
        ref = product_id.strip()
        filter_prod = prod_by_pub.get(ref) or prod_by_ext.get(ref)
        filter_ext_sku = filter_prod.external_product_id if filter_prod is not None else ref

    cat_norm = category.strip().casefold() if category and category.strip() else None

    # Verified channel -> location mapping for attributing historical CSV SalesOrder rows cleanly
    verified_mappings = session.scalars(
        select(OrgChannelLocationMapping).where(
            OrgChannelLocationMapping.source_namespace == ns,
            OrgChannelLocationMapping.mapping_status == "VERIFIED",
        )
    ).all()
    loc_id_by_channel = {
        m.legacy_channel: int(m.location_id)
        for m in verified_mappings
        if m.location_id is not None
    }

    # 1. Operational CONFIRMED sales lines in scope
    op_conds = [
        OperationalSaleOrder.source_namespace == ns,
        OperationalSaleOrder.status == "CONFIRMED",
    ]
    if scope.enforced and not scope.has_all_access:
        op_conds.append(OperationalSaleOrder.location_id.in_(scope.allowed_location_ids))
    if filter_loc is not None:
        op_conds.append(OperationalSaleOrder.location_id == filter_loc.id)
    if start_date is not None:
        op_conds.append(OperationalSaleOrder.sale_date >= start_date)
    if end_date is not None:
        op_conds.append(OperationalSaleOrder.sale_date <= end_date)
    if filter_prod is not None:
        op_conds.append(OperationalSaleLine.product_id == filter_prod.id)
    elif filter_ext_sku is not None:
        op_conds.append(OperationalSaleLine.external_product_id_snapshot == filter_ext_sku)

    op_rows = session.execute(
        select(OperationalSaleOrder, OperationalSaleLine, SaleLineCostSnapshot)
        .join(OperationalSaleLine, OperationalSaleLine.operational_sale_id == OperationalSaleOrder.id)
        .outerjoin(
            SaleLineCostSnapshot,
            SaleLineCostSnapshot.operational_sale_line_id == OperationalSaleLine.id,
        )
        .where(*op_conds)
    ).all()

    # 2. Customer returns in scope
    ret_conds = [SalesCustomerReturn.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        ret_conds.append(SalesCustomerReturn.location_id.in_(scope.allowed_location_ids))
    if filter_loc is not None:
        ret_conds.append(SalesCustomerReturn.location_id == filter_loc.id)
    if start_date is not None:
        ret_conds.append(SalesCustomerReturn.return_date >= start_date)
    if end_date is not None:
        ret_conds.append(SalesCustomerReturn.return_date <= end_date)
    if filter_prod is not None:
        ret_conds.append(SalesCustomerReturnLine.product_id == filter_prod.id)
    elif filter_ext_sku is not None:
        ret_conds.append(SalesCustomerReturnLine.external_product_id_snapshot == filter_ext_sku)

    ret_rows = session.execute(
        select(SalesCustomerReturn, SalesCustomerReturnLine)
        .join(
            SalesCustomerReturnLine,
            SalesCustomerReturnLine.customer_return_id == SalesCustomerReturn.id,
        )
        .where(*ret_conds)
    ).all()

    # 3. Historical CSV/XLSX SalesOrderItem rows (excluding operational-linked SalesOrder rows)
    hist_not_op = ~select(OperationalSaleOrder.id).where(
        OperationalSaleOrder.linked_sales_order_id == SalesOrder.id
    ).correlate(SalesOrder).exists()

    hist_conds = [SalesOrder.source_namespace == ns, hist_not_op]
    if start_date is not None:
        hist_conds.append(SalesOrder.order_date >= start_date)
    if end_date is not None:
        hist_conds.append(SalesOrder.order_date <= end_date)
    if filter_ext_sku is not None:
        hist_conds.append(SalesOrderItem.product_id == filter_ext_sku)

    # Online orders carry their own branch and, when the ledger knew it, their own cost; imported rows only a channel.
    is_online = SalesOrder.channel.in_(ONLINE_ORDER_CHANNELS)
    wanted_locations: set[int] | None = None
    if filter_loc is not None:
        wanted_locations = {int(filter_loc.id)}
    elif scope.enforced and not scope.has_all_access:
        wanted_locations = set(scope.allowed_location_ids)
    if wanted_locations is not None:
        matching_chans = [ch for ch, lid in loc_id_by_channel.items() if lid in wanted_locations]
        hist_conds.append(
            or_(
                and_(is_online, SalesOrder.location_id.in_(wanted_locations)),
                and_(~is_online, SalesOrder.channel.in_(matching_chans)),
            )
        )

    # Aggregate historical CSV rows in SQL for speed (even across 41,136 orders in <20ms!)
    hist_by_key: list[tuple[date, str, int | None, Decimal | None, str, str, str, int, Decimal, int]] = []
    hist_distinct_orders = 0
    if wanted_locations is None or wanted_locations:
        # One row never mixes lines with a recorded cost and lines without one.
        cost_known = and_(
            is_online, SalesOrderItem.cost_basis_source == "VERIFIED_LEDGER_WAC", SalesOrderItem.line_cogs.is_not(None)
        )
        own_location = case((is_online, SalesOrder.location_id), else_=None)
        cat_sql_conds = list(hist_conds)
        if cat_norm is not None:
            cat_sql_conds.append(func.lower(SalesOrderItem.category) == category.strip().lower())  # type: ignore[union-attr]

        hist_distinct_orders = int(
            session.scalar(
                select(func.count(func.distinct(SalesOrder.id)))
                .select_from(SalesOrder)
                .join(SalesOrderItem, SalesOrderItem.order_id == SalesOrder.id)
                .where(*cat_sql_conds)
            )
            or 0
        )
        for odate, chan, lid, known, cogs_sum, ext_pid, pname, cname, qty_sum, rev_sum, line_cnt in session.execute(
            select(
                SalesOrder.order_date,
                SalesOrder.channel,
                own_location.label("own_location"),
                cost_known.label("cost_known"),
                func.sum(SalesOrderItem.line_cogs),
                SalesOrderItem.product_id,
                func.max(SalesOrderItem.product_name),
                SalesOrderItem.category,
                func.coalesce(func.sum(SalesOrderItem.quantity), 0),
                func.coalesce(func.sum(SalesOrderItem.line_revenue), 0),
                func.count(SalesOrderItem.id),
            )
            .join(SalesOrderItem, SalesOrderItem.order_id == SalesOrder.id)
            .where(*cat_sql_conds)
            .group_by(
                SalesOrder.order_date,
                SalesOrder.channel,
                text("own_location"),
                text("cost_known"),
                SalesOrderItem.product_id,
                SalesOrderItem.category,
            )
        ).all():
            hist_by_key.append(
                (
                    odate,
                    str(chan),
                    int(lid) if lid is not None else None,
                    Decimal(cogs_sum) if known else None,
                    str(ext_pid),
                    str(pname or ext_pid),
                    str(cname or "Chưa phân loại"),
                    int(qty_sum or 0),
                    Decimal(rev_sum or 0),
                    int(line_cnt or 0),
                )
            )

    # Accumulators
    op_order_ids: set[int] = set()
    ret_doc_ids: set[int] = set()

    op_gross_rev = Decimal("0")
    hist_rev = Decimal("0")
    ret_rev = Decimal("0")

    sold_units_total = 0
    op_sold_units_total = 0
    ret_units_total = 0
    restock_units_total = 0
    damaged_units_total = 0

    verified_lines_cnt = 0
    unverified_lines_cnt = 0

    ver_gross_rev = Decimal("0")
    ver_ret_rev = Decimal("0")
    ver_gross_cogs = Decimal("0")
    ver_restock_cogs_rev = Decimal("0")
    ver_damaged_cost = Decimal("0")

    unver_op_rev = Decimal("0")
    online_gross_rev = Decimal("0")
    unver_online_rev = Decimal("0")
    returnable_units_total = 0

    # Per-product, per-category, per-location, per-day buckets
    prod_acc: dict[str, dict[str, object]] = {}
    cat_acc: dict[str, dict[str, object]] = {}
    loc_acc: dict[int, dict[str, object]] = {}
    day_acc: dict[date, dict[str, object]] = {}

    def _get_prod_bucket(ext_sku: str, pname: str, cname: str) -> dict[str, object]:
        b = prod_acc.get(ext_sku)
        if b is None:
            p_obj = prod_by_ext.get(ext_sku)
            b = {
                "product_id": p_obj.public_id if p_obj else ext_sku,
                "external_product_id": ext_sku,
                "product_name": p_obj.product_name if p_obj else pname,
                "category": cname,
                "sold": 0,
                "op_sold": 0,
                "returnable": 0,
                "ret_u": 0,
                "rst_u": 0,
                "dmg_u": 0,
                "gross_rev": Decimal("0"),
                "ret_rev": Decimal("0"),
                "ver_net_rev": Decimal("0"),
                "unver_net_rev": Decimal("0"),
                "ver_cogs_issued": Decimal("0"),
                "ver_rst_cogs": Decimal("0"),
                "ver_dmg_cost": Decimal("0"),
                "ver_cnt": 0,
                "unver_cnt": 0,
            }
            prod_acc[ext_sku] = b
        return b

    def _get_cat_bucket(cname: str) -> dict[str, object]:
        b = cat_acc.get(cname)
        if b is None:
            b = {
                "category": cname,
                "sold": 0,
                "ret_u": 0,
                "net_rev": Decimal("0"),
                "ver_net_rev": Decimal("0"),
                "unver_net_rev": Decimal("0"),
                "ver_cogs_issued": Decimal("0"),
                "ver_rst_cogs": Decimal("0"),
                "ver_cnt": 0,
                "unver_cnt": 0,
            }
            cat_acc[cname] = b
        return b

    def _get_loc_bucket(lid: int) -> dict[str, object]:
        b = loc_acc.get(lid)
        if b is None:
            loc_obj = loc_by_id.get(lid)
            b = {
                "location_id": loc_obj.public_id if loc_obj else str(lid),
                "location_code": loc_obj.location_code if loc_obj else "UNMAPPED",
                "location_name": loc_obj.location_name if loc_obj else "Chưa ánh xạ cửa hàng",
                "sold": 0,
                "op_sold": 0,
                "returnable": 0,
                "ret_u": 0,
                "gross_rev": Decimal("0"),
                "ret_rev": Decimal("0"),
                "ver_net_rev": Decimal("0"),
                "unver_net_rev": Decimal("0"),
                "ver_cogs_issued": Decimal("0"),
                "ver_rst_cogs": Decimal("0"),
                "ver_cnt": 0,
                "unver_cnt": 0,
            }
            loc_acc[lid] = b
        return b

    def _get_day_bucket(dt: date) -> dict[str, object]:
        b = day_acc.get(dt)
        if b is None:
            b = {
                "gross_rev": Decimal("0"),
                "ret_rev": Decimal("0"),
                "ver_net_rev": Decimal("0"),
                "ver_cogs_issued": Decimal("0"),
                "ver_rst_cogs": Decimal("0"),
                "ver_cnt": 0,
                "unver_cnt": 0,
            }
            day_acc[dt] = b
        return b

    unknown_loc_id = next((int(l.id) for l in loc_rows if bool(l.is_system_unknown)), -1)

    # Process Operational Sales
    for sale, line, snap in op_rows:
        if cat_norm is not None and line.category_name_snapshot.strip().casefold() != cat_norm:
            continue
        op_order_ids.add(int(sale.id))
        l_rev = Decimal(line.line_net_revenue_amount)
        l_qty = int(line.issued_base_qty)
        op_gross_rev += l_rev
        sold_units_total += l_qty
        op_sold_units_total += l_qty
        returnable_units_total += l_qty

        if snap is not None:
            is_ver = snap.cost_basis_status == "VERIFIED_WEIGHTED_AVG" and snap.cogs_amount_at_issue is not None
            l_cogs = Decimal(snap.cogs_amount_at_issue) if is_ver and snap.cogs_amount_at_issue is not None else None
        else:
            is_ver = (
                line.cost_basis_status_at_issue == "VERIFIED_WEIGHTED_AVG"
                and line.verified_unit_cost_at_issue is not None
            )
            l_cogs = (
                _round_vnd_int(Decimal(line.verified_unit_cost_at_issue) * Decimal(l_qty))
                if is_ver and line.verified_unit_cost_at_issue is not None
                else None
            )

        pb = _get_prod_bucket(
            line.external_product_id_snapshot,
            line.product_name_snapshot,
            line.category_name_snapshot,
        )
        cb = _get_cat_bucket(line.category_name_snapshot)
        lb = _get_loc_bucket(int(sale.location_id))
        db = _get_day_bucket(sale.sale_date)

        pb["sold"] = int(pb["sold"]) + l_qty  # type: ignore[arg-type]
        pb["op_sold"] = int(pb["op_sold"]) + l_qty  # type: ignore[arg-type]
        pb["returnable"] = int(pb["returnable"]) + l_qty  # type: ignore[arg-type]
        pb["gross_rev"] = Decimal(pb["gross_rev"]) + l_rev  # type: ignore[arg-type]
        cb["sold"] = int(cb["sold"]) + l_qty  # type: ignore[arg-type]
        cb["net_rev"] = Decimal(cb["net_rev"]) + l_rev  # type: ignore[arg-type]
        lb["sold"] = int(lb["sold"]) + l_qty  # type: ignore[arg-type]
        lb["op_sold"] = int(lb["op_sold"]) + l_qty  # type: ignore[arg-type]
        lb["returnable"] = int(lb["returnable"]) + l_qty  # type: ignore[arg-type]
        lb["gross_rev"] = Decimal(lb["gross_rev"]) + l_rev  # type: ignore[arg-type]
        db["gross_rev"] = Decimal(db["gross_rev"]) + l_rev  # type: ignore[arg-type]

        if is_ver and l_cogs is not None:
            verified_lines_cnt += 1
            ver_gross_rev += l_rev
            ver_gross_cogs += l_cogs
            pb["ver_cnt"] = int(pb["ver_cnt"]) + 1  # type: ignore[arg-type]
            pb["ver_net_rev"] = Decimal(pb["ver_net_rev"]) + l_rev  # type: ignore[arg-type]
            pb["ver_cogs_issued"] = Decimal(pb["ver_cogs_issued"]) + l_cogs  # type: ignore[arg-type]
            cb["ver_cnt"] = int(cb["ver_cnt"]) + 1  # type: ignore[arg-type]
            cb["ver_net_rev"] = Decimal(cb["ver_net_rev"]) + l_rev  # type: ignore[arg-type]
            cb["ver_cogs_issued"] = Decimal(cb["ver_cogs_issued"]) + l_cogs  # type: ignore[arg-type]
            lb["ver_cnt"] = int(lb["ver_cnt"]) + 1  # type: ignore[arg-type]
            lb["ver_net_rev"] = Decimal(lb["ver_net_rev"]) + l_rev  # type: ignore[arg-type]
            lb["ver_cogs_issued"] = Decimal(lb["ver_cogs_issued"]) + l_cogs  # type: ignore[arg-type]
            db["ver_cnt"] = int(db["ver_cnt"]) + 1  # type: ignore[arg-type]
            db["ver_net_rev"] = Decimal(db["ver_net_rev"]) + l_rev  # type: ignore[arg-type]
            db["ver_cogs_issued"] = Decimal(db["ver_cogs_issued"]) + l_cogs  # type: ignore[arg-type]
        else:
            unverified_lines_cnt += 1
            unver_op_rev += l_rev
            pb["unver_cnt"] = int(pb["unver_cnt"]) + 1  # type: ignore[arg-type]
            pb["unver_net_rev"] = Decimal(pb["unver_net_rev"]) + l_rev  # type: ignore[arg-type]
            cb["unver_cnt"] = int(cb["unver_cnt"]) + 1  # type: ignore[arg-type]
            cb["unver_net_rev"] = Decimal(cb["unver_net_rev"]) + l_rev  # type: ignore[arg-type]
            lb["unver_cnt"] = int(lb["unver_cnt"]) + 1  # type: ignore[arg-type]
            lb["unver_net_rev"] = Decimal(lb["unver_net_rev"]) + l_rev  # type: ignore[arg-type]
            db["unver_cnt"] = int(db["unver_cnt"]) + 1  # type: ignore[arg-type]

    # Process Customer Returns
    for ret_doc, rline in ret_rows:
        if cat_norm is not None and rline.category_name_snapshot.strip().casefold() != cat_norm:
            continue
        ret_doc_ids.add(int(ret_doc.id))
        r_rev = Decimal(rline.reversed_net_revenue_amount)
        r_qty = int(rline.return_base_qty)
        ret_rev += r_rev
        ret_units_total += r_qty
        if rline.item_condition == "RESTOCKABLE":
            restock_units_total += r_qty
        elif rline.item_condition == "DAMAGED":
            damaged_units_total += r_qty

        pb = _get_prod_bucket(
            rline.external_product_id_snapshot,
            rline.product_name_snapshot,
            rline.category_name_snapshot,
        )
        cb = _get_cat_bucket(rline.category_name_snapshot)
        lb = _get_loc_bucket(int(ret_doc.location_id))
        db = _get_day_bucket(ret_doc.return_date)

        pb["ret_u"] = int(pb["ret_u"]) + r_qty  # type: ignore[arg-type]
        if rline.item_condition == "RESTOCKABLE":
            pb["rst_u"] = int(pb["rst_u"]) + r_qty  # type: ignore[arg-type]
        elif rline.item_condition == "DAMAGED":
            pb["dmg_u"] = int(pb["dmg_u"]) + r_qty  # type: ignore[arg-type]
        pb["ret_rev"] = Decimal(pb["ret_rev"]) + r_rev  # type: ignore[arg-type]
        cb["ret_u"] = int(cb["ret_u"]) + r_qty  # type: ignore[arg-type]
        cb["net_rev"] = Decimal(cb["net_rev"]) - r_rev  # type: ignore[arg-type]
        lb["ret_u"] = int(lb["ret_u"]) + r_qty  # type: ignore[arg-type]
        lb["ret_rev"] = Decimal(lb["ret_rev"]) + r_rev  # type: ignore[arg-type]
        db["ret_rev"] = Decimal(db["ret_rev"]) + r_rev  # type: ignore[arg-type]

        if rline.original_cost_basis_status == "VERIFIED_WEIGHTED_AVG":
            rst_c = Decimal(rline.restocked_cogs_reversed_amount or 0)
            dmg_c = Decimal(rline.damaged_return_cost_amount or 0)
            ver_ret_rev += r_rev
            ver_restock_cogs_rev += rst_c
            ver_damaged_cost += dmg_c
            pb["ver_net_rev"] = Decimal(pb["ver_net_rev"]) - r_rev  # type: ignore[arg-type]
            pb["ver_rst_cogs"] = Decimal(pb["ver_rst_cogs"]) + rst_c  # type: ignore[arg-type]
            pb["ver_dmg_cost"] = Decimal(pb["ver_dmg_cost"]) + dmg_c  # type: ignore[arg-type]
            cb["ver_net_rev"] = Decimal(cb["ver_net_rev"]) - r_rev  # type: ignore[arg-type]
            cb["ver_rst_cogs"] = Decimal(cb["ver_rst_cogs"]) + rst_c  # type: ignore[arg-type]
            lb["ver_net_rev"] = Decimal(lb["ver_net_rev"]) - r_rev  # type: ignore[arg-type]
            lb["ver_rst_cogs"] = Decimal(lb["ver_rst_cogs"]) + rst_c  # type: ignore[arg-type]
            db["ver_net_rev"] = Decimal(db["ver_net_rev"]) - r_rev  # type: ignore[arg-type]
            db["ver_rst_cogs"] = Decimal(db["ver_rst_cogs"]) + rst_c  # type: ignore[arg-type]
            if int(db["ver_cnt"]) == 0:  # type: ignore[arg-type]
                db["ver_cnt"] = 1
        else:
            if ret_doc.operational_sale_id is None:
                unver_online_rev -= r_rev
            else:
                unver_op_rev -= r_rev
            pb["unver_net_rev"] = Decimal(pb["unver_net_rev"]) - r_rev  # type: ignore[arg-type]
            cb["unver_net_rev"] = Decimal(cb["unver_net_rev"]) - r_rev  # type: ignore[arg-type]
            lb["unver_net_rev"] = Decimal(lb["unver_net_rev"]) - r_rev  # type: ignore[arg-type]
            if int(db["unver_cnt"]) == 0:  # type: ignore[arg-type]
                db["unver_cnt"] = 1

    # Process online orders and historical CSV aggregates
    for odate, chan, own_lid, cogs_sum, ext_pid, pname, cname, qty_sum, rev_sum, line_cnt in hist_by_key:
        sold_units_total += qty_sum
        pb = _get_prod_bucket(ext_pid, pname, cname)
        cb = _get_cat_bucket(cname)
        lb = _get_loc_bucket(own_lid if own_lid is not None else loc_id_by_channel.get(chan, unknown_loc_id))
        db = _get_day_bucket(odate)

        if chan in ONLINE_ORDER_CHANNELS:
            online_gross_rev += rev_sum
            returnable_units_total += qty_sum
            pb["returnable"] = int(pb["returnable"]) + qty_sum  # type: ignore[arg-type]
            lb["returnable"] = int(lb["returnable"]) + qty_sum  # type: ignore[arg-type]
        else:
            hist_rev += rev_sum
        if cogs_sum is not None:
            verified_lines_cnt += line_cnt
            ver_gross_rev += rev_sum
            ver_gross_cogs += cogs_sum
            pb["sold"] = int(pb["sold"]) + qty_sum  # type: ignore[arg-type]
            pb["gross_rev"] = Decimal(pb["gross_rev"]) + rev_sum  # type: ignore[arg-type]
            cb["sold"] = int(cb["sold"]) + qty_sum  # type: ignore[arg-type]
            cb["net_rev"] = Decimal(cb["net_rev"]) + rev_sum  # type: ignore[arg-type]
            lb["sold"] = int(lb["sold"]) + qty_sum  # type: ignore[arg-type]
            lb["gross_rev"] = Decimal(lb["gross_rev"]) + rev_sum  # type: ignore[arg-type]
            db["gross_rev"] = Decimal(db["gross_rev"]) + rev_sum  # type: ignore[arg-type]
            for bucket in (pb, cb, lb, db):
                bucket["ver_cnt"] = int(bucket["ver_cnt"]) + line_cnt  # type: ignore[arg-type]
                bucket["ver_net_rev"] = Decimal(bucket["ver_net_rev"]) + rev_sum  # type: ignore[arg-type]
                bucket["ver_cogs_issued"] = Decimal(bucket["ver_cogs_issued"]) + cogs_sum  # type: ignore[arg-type]
            continue
        unverified_lines_cnt += line_cnt
        if chan in ONLINE_ORDER_CHANNELS:
            unver_online_rev += rev_sum

        pb["sold"] = int(pb["sold"]) + qty_sum  # type: ignore[arg-type]
        pb["gross_rev"] = Decimal(pb["gross_rev"]) + rev_sum  # type: ignore[arg-type]
        pb["unver_net_rev"] = Decimal(pb["unver_net_rev"]) + rev_sum  # type: ignore[arg-type]
        pb["unver_cnt"] = int(pb["unver_cnt"]) + line_cnt  # type: ignore[arg-type]

        cb["sold"] = int(cb["sold"]) + qty_sum  # type: ignore[arg-type]
        cb["net_rev"] = Decimal(cb["net_rev"]) + rev_sum  # type: ignore[arg-type]
        cb["unver_net_rev"] = Decimal(cb["unver_net_rev"]) + rev_sum  # type: ignore[arg-type]
        cb["unver_cnt"] = int(cb["unver_cnt"]) + line_cnt  # type: ignore[arg-type]

        lb["sold"] = int(lb["sold"]) + qty_sum  # type: ignore[arg-type]
        lb["gross_rev"] = Decimal(lb["gross_rev"]) + rev_sum  # type: ignore[arg-type]
        lb["unver_net_rev"] = Decimal(lb["unver_net_rev"]) + rev_sum  # type: ignore[arg-type]
        lb["unver_cnt"] = int(lb["unver_cnt"]) + line_cnt  # type: ignore[arg-type]

        db["gross_rev"] = Decimal(db["gross_rev"]) + rev_sum  # type: ignore[arg-type]
        db["unver_cnt"] = int(db["unver_cnt"]) + line_cnt  # type: ignore[arg-type]

    gross_sales_rev = op_gross_rev + online_gross_rev + hist_rev
    net_rev_after_returns = gross_sales_rev - ret_rev
    ver_net_rev = ver_gross_rev - ver_ret_rev
    unver_net_rev = unver_op_rev + unver_online_rev + hist_rev

    has_any_activity = bool(op_order_ids or ret_doc_ids or hist_distinct_orders > 0)
    cov_status = _derive_coverage_status(
        has_activity=has_any_activity,
        verified_count=verified_lines_cnt,
        unverified_count=unverified_lines_cnt,
    )
    cov_pct = _coverage_pct(
        status=cov_status,
        verified_net_rev=ver_net_rev,
        total_net_rev=net_rev_after_returns,
    )

    has_ver_subset = verified_lines_cnt > 0 or (
        cov_status in ("FULL_VERIFIED", "PARTIAL_VERIFIED")
    )
    ver_net_cogs: Decimal | None = (ver_gross_cogs - ver_restock_cogs_rev) if has_ver_subset else None
    ver_gp: Decimal | None = (ver_net_rev - ver_net_cogs) if ver_net_cogs is not None else None
    ver_gm_pct = _margin_pct(ver_gp, ver_net_rev)

    # Full-scope totals are ONLY non-null when 100% of lines in scope are cost-verified!
    tot_cogs = ver_net_cogs if cov_status == "FULL_VERIFIED" else None
    tot_gp = ver_gp if cov_status == "FULL_VERIFIED" else None
    tot_gm_pct = ver_gm_pct if cov_status == "FULL_VERIFIED" else None

    ret_rate_u = (
        round((ret_units_total / returnable_units_total) * 100.0, 2)
        if returnable_units_total > 0
        else None
    )
    ret_rate_rev = (
        round(float((ret_rev / gross_sales_rev) * Decimal("100")), 2)
        if gross_sales_rev > 0
        else None
    )

    # Build product breakdown
    prod_rows_out: list[ProductProfitabilityRow] = []
    for b in prod_acc.values():
        p_gross = Decimal(b["gross_rev"])  # type: ignore[arg-type]
        p_ret = Decimal(b["ret_rev"])  # type: ignore[arg-type]
        p_net = p_gross - p_ret
        p_ver_rev = Decimal(b["ver_net_rev"])  # type: ignore[arg-type]
        p_unver_rev = Decimal(b["unver_net_rev"])  # type: ignore[arg-type]
        p_vcnt = int(b["ver_cnt"])  # type: ignore[arg-type]
        p_ucnt = int(b["unver_cnt"])  # type: ignore[arg-type]
        p_status = _derive_coverage_status(
            has_activity=True, verified_count=p_vcnt, unverified_count=p_ucnt
        )
        p_cov = _coverage_pct(status=p_status, verified_net_rev=p_ver_rev, total_net_rev=p_net)
        p_vcogs = (
            Decimal(b["ver_cogs_issued"]) - Decimal(b["ver_rst_cogs"])  # type: ignore[arg-type]
            if p_vcnt > 0
            else None
        )
        p_vgp = (p_ver_rev - p_vcogs) if p_vcogs is not None else None
        p_vgm = _margin_pct(p_vgp, p_ver_rev)
        p_opsold = int(b["op_sold"])  # type: ignore[arg-type]
        p_retu = int(b["ret_u"])  # type: ignore[arg-type]
        prod_rows_out.append(
            ProductProfitabilityRow(
                product_id=str(b["product_id"]),
                external_product_id=str(b["external_product_id"]),
                product_code=getattr(prod_by_ext.get(str(b["external_product_id"])), "product_code", None),
                product_name=str(b["product_name"]),
                category=str(b["category"]),
                sold_base_units=int(b["sold"]),  # type: ignore[arg-type]
                operational_sold_base_units=p_opsold,
                returned_base_units=p_retu,
                restocked_base_units=int(b["rst_u"]),  # type: ignore[arg-type]
                damaged_base_units=int(b["dmg_u"]),  # type: ignore[arg-type]
                return_rate_units_pct=(
                    round((p_retu / int(b["returnable"])) * 100.0, 2) if int(b["returnable"]) > 0 else None  # type: ignore[arg-type]
                ),
                gross_sales_revenue_vnd=format_decimal_vnd(p_gross),
                customer_returns_revenue_vnd=format_decimal_vnd(p_ret),
                net_revenue_after_returns_vnd=format_decimal_vnd(p_net),
                cost_coverage_status=p_status,
                cost_coverage_revenue_pct=p_cov,
                verified_scope_net_revenue_vnd=format_decimal_vnd(p_ver_rev),
                unverified_scope_net_revenue_vnd=format_decimal_vnd(p_unver_rev),
                verified_net_cogs_vnd=(
                    format_decimal_vnd(p_vcogs) if p_vcogs is not None else None
                ),
                verified_damaged_return_cost_vnd=(
                    format_decimal_vnd(Decimal(b["ver_dmg_cost"]))  # type: ignore[arg-type]
                    if p_vcnt > 0
                    else None
                ),
                verified_gross_profit_vnd=(
                    format_decimal_vnd(p_vgp) if p_vgp is not None else None
                ),
                verified_gross_margin_pct=p_vgm,
                total_net_cogs_vnd=(
                    format_decimal_vnd(p_vcogs)
                    if p_status == "FULL_VERIFIED" and p_vcogs is not None
                    else None
                ),
                total_gross_profit_vnd=(
                    format_decimal_vnd(p_vgp)
                    if p_status == "FULL_VERIFIED" and p_vgp is not None
                    else None
                ),
                total_gross_margin_pct=p_vgm if p_status == "FULL_VERIFIED" else None,
            )
        )
    prod_rows_out.sort(
        key=lambda r: (Decimal(r.net_revenue_after_returns_vnd), r.product_name),
        reverse=True,
    )

    cat_rows_out: list[CategoryProfitabilityRow] = []
    for b in cat_acc.values():
        c_net = Decimal(b["net_rev"])  # type: ignore[arg-type]
        c_ver = Decimal(b["ver_net_rev"])  # type: ignore[arg-type]
        c_unver = Decimal(b["unver_net_rev"])  # type: ignore[arg-type]
        c_vcnt = int(b["ver_cnt"])  # type: ignore[arg-type]
        c_ucnt = int(b["unver_cnt"])  # type: ignore[arg-type]
        c_st = _derive_coverage_status(
            has_activity=True, verified_count=c_vcnt, unverified_count=c_ucnt
        )
        c_cov = _coverage_pct(status=c_st, verified_net_rev=c_ver, total_net_rev=c_net)
        c_vcogs = (
            Decimal(b["ver_cogs_issued"]) - Decimal(b["ver_rst_cogs"])  # type: ignore[arg-type]
            if c_vcnt > 0
            else None
        )
        c_vgp = (c_ver - c_vcogs) if c_vcogs is not None else None
        cat_rows_out.append(
            CategoryProfitabilityRow(
                category=str(b["category"]),
                sold_base_units=int(b["sold"]),  # type: ignore[arg-type]
                returned_base_units=int(b["ret_u"]),  # type: ignore[arg-type]
                net_revenue_after_returns_vnd=format_decimal_vnd(c_net),
                cost_coverage_status=c_st,
                cost_coverage_revenue_pct=c_cov,
                verified_scope_net_revenue_vnd=format_decimal_vnd(c_ver),
                unverified_scope_net_revenue_vnd=format_decimal_vnd(c_unver),
                verified_net_cogs_vnd=format_decimal_vnd(c_vcogs) if c_vcogs is not None else None,
                verified_gross_profit_vnd=format_decimal_vnd(c_vgp) if c_vgp is not None else None,
                verified_gross_margin_pct=_margin_pct(c_vgp, c_ver),
                total_gross_profit_vnd=(
                    format_decimal_vnd(c_vgp)
                    if c_st == "FULL_VERIFIED" and c_vgp is not None
                    else None
                ),
            )
        )
    cat_rows_out.sort(key=lambda r: Decimal(r.net_revenue_after_returns_vnd), reverse=True)

    loc_rows_out: list[LocationProfitabilityRow] = []
    for b in loc_acc.values():
        l_gross = Decimal(b["gross_rev"])  # type: ignore[arg-type]
        l_ret = Decimal(b["ret_rev"])  # type: ignore[arg-type]
        l_net = l_gross - l_ret
        l_ver = Decimal(b["ver_net_rev"])  # type: ignore[arg-type]
        l_unver = Decimal(b["unver_net_rev"])  # type: ignore[arg-type]
        l_vcnt = int(b["ver_cnt"])  # type: ignore[arg-type]
        l_ucnt = int(b["unver_cnt"])  # type: ignore[arg-type]
        l_st = _derive_coverage_status(
            has_activity=True, verified_count=l_vcnt, unverified_count=l_ucnt
        )
        l_cov = _coverage_pct(status=l_st, verified_net_rev=l_ver, total_net_rev=l_net)
        l_vcogs = (
            Decimal(b["ver_cogs_issued"]) - Decimal(b["ver_rst_cogs"])  # type: ignore[arg-type]
            if l_vcnt > 0
            else None
        )
        l_vgp = (l_ver - l_vcogs) if l_vcogs is not None else None
        l_retu = int(b["ret_u"])  # type: ignore[arg-type]
        loc_rows_out.append(
            LocationProfitabilityRow(
                location_id=str(b["location_id"]),
                location_code=str(b["location_code"]),
                location_name=str(b["location_name"]),
                sold_base_units=int(b["sold"]),  # type: ignore[arg-type]
                returned_base_units=l_retu,
                return_rate_units_pct=(
                    round((l_retu / int(b["returnable"])) * 100.0, 2) if int(b["returnable"]) > 0 else None  # type: ignore[arg-type]
                ),
                gross_sales_revenue_vnd=format_decimal_vnd(l_gross),
                customer_returns_revenue_vnd=format_decimal_vnd(l_ret),
                net_revenue_after_returns_vnd=format_decimal_vnd(l_net),
                cost_coverage_status=l_st,
                cost_coverage_revenue_pct=l_cov,
                verified_scope_net_revenue_vnd=format_decimal_vnd(l_ver),
                unverified_scope_net_revenue_vnd=format_decimal_vnd(l_unver),
                verified_net_cogs_vnd=format_decimal_vnd(l_vcogs) if l_vcogs is not None else None,
                verified_gross_profit_vnd=format_decimal_vnd(l_vgp) if l_vgp is not None else None,
                verified_gross_margin_pct=_margin_pct(l_vgp, l_ver),
                total_gross_profit_vnd=(
                    format_decimal_vnd(l_vgp)
                    if l_st == "FULL_VERIFIED" and l_vgp is not None
                    else None
                ),
            )
        )
    loc_rows_out.sort(key=lambda r: Decimal(r.net_revenue_after_returns_vnd), reverse=True)

    daily_out: list[DailyProfitabilityPoint] = []
    for dt in sorted(day_acc.keys()):
        b = day_acc[dt]
        d_gross = Decimal(b["gross_rev"])  # type: ignore[arg-type]
        d_ret = Decimal(b["ret_rev"])  # type: ignore[arg-type]
        d_net = d_gross - d_ret
        d_ver = Decimal(b["ver_net_rev"])  # type: ignore[arg-type]
        d_vcnt = int(b["ver_cnt"])  # type: ignore[arg-type]
        d_ucnt = int(b["unver_cnt"])  # type: ignore[arg-type]
        d_st = _derive_coverage_status(
            has_activity=True, verified_count=d_vcnt, unverified_count=d_ucnt
        )
        d_vcogs = (
            Decimal(b["ver_cogs_issued"]) - Decimal(b["ver_rst_cogs"])  # type: ignore[arg-type]
            if d_vcnt > 0
            else None
        )
        d_vgp = (d_ver - d_vcogs) if d_vcogs is not None else None
        daily_out.append(
            DailyProfitabilityPoint(
                date=dt,
                gross_sales_revenue_vnd=format_decimal_vnd(d_gross),
                customer_returns_revenue_vnd=format_decimal_vnd(d_ret),
                net_revenue_after_returns_vnd=format_decimal_vnd(d_net),
                cost_coverage_status=d_st,
                verified_scope_net_revenue_vnd=format_decimal_vnd(d_ver),
                verified_net_cogs_vnd=format_decimal_vnd(d_vcogs) if d_vcogs is not None else None,
                verified_gross_profit_vnd=format_decimal_vnd(d_vgp) if d_vgp is not None else None,
                total_gross_profit_vnd=(
                    format_decimal_vnd(d_vgp)
                    if d_st == "FULL_VERIFIED" and d_vgp is not None
                    else None
                ),
            )
        )

    return ProfitabilityReportResponse(
        source_namespace=ns,
        currency=profile.currency,
        data_classification=profile.data_classification,
        is_demo=(profile.data_classification != "REAL_DATA"),
        start_date=start_date,
        end_date=end_date,
        applied_location_id=filter_loc.public_id if filter_loc else None,
        applied_category=category.strip() if category and category.strip() else None,
        applied_product_id=(
            filter_prod.public_id if filter_prod else (filter_ext_sku if filter_ext_sku else None)
        ),
        profit_metric_basis="GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED",
        is_net_profit=False,
        is_enterprise_approved_accounting_standard=False,
        valuation_method="WEIGHTED_AVERAGE_AT_ISSUE",
        opening_valuation_status="UNVERIFIED_OPENING_COST_UNKNOWN",
        accounting_scope_note_vi=ACCOUNTING_SCOPE_NOTE_VI,
        total_orders_count=len(op_order_ids) + hist_distinct_orders,
        confirmed_operational_orders_count=len(op_order_ids),
        customer_returns_count=len(ret_doc_ids),
        sold_base_units=sold_units_total,
        operational_sold_base_units=op_sold_units_total,
        returned_base_units=ret_units_total,
        restocked_return_base_units=restock_units_total,
        damaged_return_base_units=damaged_units_total,
        return_rate_units_pct=ret_rate_u,
        overall_return_rate_revenue_pct=ret_rate_rev,
        gross_sales_revenue_vnd=format_decimal_vnd(gross_sales_rev),
        operational_gross_sales_revenue_vnd=format_decimal_vnd(op_gross_rev),
        online_gross_sales_revenue_vnd=format_decimal_vnd(online_gross_rev),
        historical_import_revenue_vnd=format_decimal_vnd(hist_rev),
        customer_returns_revenue_vnd=format_decimal_vnd(ret_rev),
        net_revenue_after_returns_vnd=format_decimal_vnd(net_rev_after_returns),
        cost_coverage_status=cov_status,
        cost_coverage_revenue_pct=cov_pct,
        verified_lines_count=verified_lines_cnt,
        unverified_lines_count=unverified_lines_cnt,
        total_net_cogs_vnd=format_decimal_vnd(tot_cogs) if tot_cogs is not None else None,
        total_gross_profit_vnd=format_decimal_vnd(tot_gp) if tot_gp is not None else None,
        total_gross_margin_pct=tot_gm_pct,
        verified_scope_gross_revenue_vnd=format_decimal_vnd(ver_gross_rev),
        verified_scope_returns_revenue_vnd=format_decimal_vnd(ver_ret_rev),
        verified_scope_net_revenue_vnd=format_decimal_vnd(ver_net_rev),
        verified_gross_cogs_issued_vnd=(
            format_decimal_vnd(ver_gross_cogs) if has_ver_subset else None
        ),
        verified_restock_cogs_reversed_vnd=(
            format_decimal_vnd(ver_restock_cogs_rev) if has_ver_subset else None
        ),
        verified_damaged_return_cost_vnd=(
            format_decimal_vnd(ver_damaged_cost) if has_ver_subset else None
        ),
        verified_net_cogs_vnd=(
            format_decimal_vnd(ver_net_cogs) if ver_net_cogs is not None else None
        ),
        verified_gross_profit_vnd=(
            format_decimal_vnd(ver_gp) if ver_gp is not None else None
        ),
        verified_gross_margin_pct=ver_gm_pct,
        unverified_scope_net_revenue_vnd=format_decimal_vnd(unver_net_rev),
        unverified_operational_opening_revenue_vnd=format_decimal_vnd(unver_op_rev),
        by_product=prod_rows_out[:60],
        by_category=cat_rows_out,
        by_location=loc_rows_out,
        daily_series=daily_out,
    )


def compute_dashboard_profit_overview(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    start_date: date | None = None,
    end_date: date | None = None,
    location_id: str | None = None,
    category: str | None = None,
) -> DashboardProfitOverviewBlock:
    rep = get_profitability_report(
        session,
        settings=settings,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        location_id=location_id,
        category=category,
    )
    return DashboardProfitOverviewBlock(
        profit_metric_basis="GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED",
        is_net_profit=False,
        is_enterprise_approved_accounting_standard=False,
        cost_coverage_status=rep.cost_coverage_status,
        cost_coverage_revenue_pct=rep.cost_coverage_revenue_pct,
        gross_sales_revenue_vnd=rep.gross_sales_revenue_vnd,
        net_revenue_after_returns_vnd=rep.net_revenue_after_returns_vnd,
        customer_returns_revenue_vnd=rep.customer_returns_revenue_vnd,
        customer_returns_count=rep.customer_returns_count,
        return_rate_units_pct=rep.return_rate_units_pct,
        verified_scope_net_revenue_vnd=rep.verified_scope_net_revenue_vnd,
        verified_net_cogs_vnd=rep.verified_net_cogs_vnd,
        verified_gross_profit_vnd=rep.verified_gross_profit_vnd,
        verified_gross_margin_pct=rep.verified_gross_margin_pct,
        total_gross_profit_vnd=rep.total_gross_profit_vnd,
        unverified_scope_net_revenue_vnd=rep.unverified_scope_net_revenue_vnd,
    )


COVERAGE_ROWS_RETURNED = 120


@hide_cost_without_permission
def get_inventory_valuation_coverage(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    category: str | None = None,
    q: str | None = None,
) -> InventoryValuationCoverageResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    conds = [StockBalance.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        conds.append(StockBalance.location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise FinanceNotFoundError("Không tìm thấy đơn vị/kho đã chọn.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        conds.append(StockBalance.location_id == loc.id)

    # Every balance is counted but only the first rows are sent back, so plain columns are enough.
    # Names are ranked once per product and place: sorting every balance by text is what takes the time.
    place_order = (
        select(OrgLocation.id, func.rank().over(order_by=OrgLocation.location_name).label("position"))
        .where(OrgLocation.source_namespace == ns)
        .subquery()
    )
    product_order = (
        select(Product.id, func.rank().over(order_by=Product.product_name).label("position"))
        .where(Product.source_namespace == ns)
        .subquery()
    )
    rows = session.execute(
        select(
            StockBalance.on_hand_quantity,
            StockBalance.opening_quantity,
            StockBalance.verified_costed_quantity,
            StockBalance.verified_cost_pool_amount,
            OrgLocation.public_id.label("location_public_id"),
            OrgLocation.location_code,
            OrgLocation.location_name,
            Product.public_id.label("product_public_id"),
            Product.external_product_id,
            Product.product_code,
            Product.product_name,
            Product.unit,
            Product.cost_price,
            ProductCategory.name.label("category_name"),
        )
        .join(Product, Product.id == StockBalance.product_id)
        .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
        .join(place_order, place_order.c.id == StockBalance.location_id)
        .join(product_order, product_order.c.id == StockBalance.product_id)
        .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
        .where(*conds)
        .order_by(place_order.c.position, product_order.c.position, StockBalance.id)
    ).all()

    cat_norm = category.strip().casefold() if category and category.strip() else None
    q_norm = q.strip().casefold() if q and q.strip() else None

    full_cnt = 0
    partial_cnt = 0
    opening_only_cnt = 0
    tot_on_hand = 0
    tot_ver_units = 0
    tot_unver_units = 0
    tot_ver_pool = Decimal("0.00")

    pairs = 0
    items: list[StockValuationCoverageRow] = []
    for bal in rows:
        cname = bal.category_name or "Chưa phân loại"
        if cat_norm and cname.casefold() != cat_norm:
            continue
        if q_norm and not (
            q_norm in bal.external_product_id.casefold()
            or q_norm in bal.product_name.casefold()
            or q_norm in bal.location_name.casefold()
            or q_norm in bal.location_code.casefold()
        ):
            continue
        pairs += 1

        on_hand = int(bal.on_hand_quantity)
        ver_raw = int(bal.verified_costed_quantity or 0)
        ver_eff = min(on_hand, ver_raw)
        unver_u = max(0, on_hand - ver_eff)
        cov_st = _compute_cost_coverage_status(bal)

        if cov_st == "FULL_VERIFIED":
            full_cnt += 1
        elif cov_st == "PARTIAL_OPENING_UNVERIFIED":
            partial_cnt += 1
        elif cov_st == "UNVERIFIED_OPENING_ONLY":
            opening_only_cnt += 1

        pool_amt = Decimal(bal.verified_cost_pool_amount or Decimal("0.00"))
        tot_on_hand += on_hand
        tot_ver_units += ver_eff
        tot_unver_units += unver_u
        tot_ver_pool += pool_amt
        if len(items) >= COVERAGE_ROWS_RETURNED:
            continue

        wavg = (
            (pool_amt / Decimal(ver_raw)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
            if ver_raw > 0
            else None
        )
        pool_vnd = _round_vnd_int(pool_amt)
        items.append(
            StockValuationCoverageRow(
                location_id=bal.location_public_id,
                location_code=bal.location_code,
                location_name=bal.location_name,
                product_id=bal.product_public_id,
                external_product_id=bal.external_product_id,
                product_code=bal.product_code,
                product_name=bal.product_name,
                category=cname,
                base_unit=bal.unit,
                on_hand_quantity=on_hand,
                opening_quantity=int(bal.opening_quantity),
                verified_costed_quantity=ver_eff,
                unverified_quantity=unver_u,
                cost_coverage_status=cov_st,  # type: ignore[arg-type]
                weighted_avg_verified_unit_cost=format_decimal_amount(wavg),
                verified_pool_value_vnd=format_decimal_vnd(pool_vnd),
                total_inventory_value_vnd=(
                    format_decimal_vnd(pool_vnd) if unver_u == 0 else None
                ),
                reference_catalog_cost=format_decimal_amount(bal.cost_price),
            )
        )

    ver_pool_total_vnd = format_decimal_vnd(tot_ver_pool)
    tot_inv_val_vnd = ver_pool_total_vnd if tot_unver_units == 0 else None
    unit_cov_pct = (
        round((tot_ver_units / tot_on_hand) * 100.0, 2) if tot_on_hand > 0 else None
    )

    return InventoryValuationCoverageResponse(
        source_namespace=ns,
        currency=profile.currency,
        valuation_method="WEIGHTED_AVERAGE_AT_ISSUE",
        opening_valuation_status="UNVERIFIED_OPENING_COST_UNKNOWN",
        opening_valuation_note_vi=OPENING_VALUATION_NOTE_VI,
        total_pairs_count=pairs,
        full_verified_pairs_count=full_cnt,
        partial_unverified_pairs_count=partial_cnt,
        opening_only_unverified_pairs_count=opening_only_cnt,
        total_on_hand_units=tot_on_hand,
        verified_costed_units=tot_ver_units,
        unverified_opening_units=tot_unver_units,
        unit_cost_coverage_pct=unit_cov_pct,
        verified_inventory_value_vnd=ver_pool_total_vnd,
        total_inventory_value_vnd=tot_inv_val_vnd,
        items=items,
    )
