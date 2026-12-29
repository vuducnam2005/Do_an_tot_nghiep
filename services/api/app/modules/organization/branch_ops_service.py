"""Service layer for branch daily closings, 2-level operational requests, and own-branch staff management (V5-P3)."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import json
import secrets
from typing import Any

from fastapi import status
from sqlalchemy import and_, case, delete, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.business_time import vietnam_today
from app.core.config import Settings
from app.core.errors import (
    AppServiceError,
    LocationAccessDeniedError,
    OrgResourceNotFoundError,
    RolePermissionDeniedError,
    UserNotFoundError,
    UsernameAlreadyExistsError,
)
from app.modules.alerts.models import AlertOperationalTask
from app.modules.audit.writer import record_central_audit_event_safe
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import (
    AssignedLocationSummary,
    AuthUserPublic,
    AuthUserSummary,
)
from app.modules.auth.service import (
    _count_active_sessions_map,
    _to_user_summary,
    hash_password,
    load_assigned_locations_map,
)
from app.modules.finance.models import SalesCustomerReturn
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.lot_flow import LotStock, lot_stock_map
from app.modules.inventory.models import StockBalance
from app.modules.messaging.directive_sources import issue_for_branch_request
from app.modules.messaging.models import MsgConversation, MsgParticipant
from app.modules.messaging.realtime import notify_messaging_subscribers
from app.modules.messaging.service import emit_work_event_system_message_post_commit
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.branch_ops_models import (
    BranchDailyClosing,
    BranchDailyClosingEvent,
    BranchOperationalRequest,
    BranchPriceOverride,
)
from app.modules.organization.branch_ops_schemas import (
    BranchDailyClosingEventItem,
    BranchDailyClosingItem,
    BranchDailyClosingListResponse,
    BranchDailyClosingPreviewRequest,
    BranchDailyClosingPreviewResponse,
    BranchManagerWorkspaceResponse,
    BranchOperationalRequestItem,
    BranchOperationalRequestListResponse,
    BranchRequestStatus,
    BranchRequestType,
    BranchStaffListResponse,
    BranchTodayClosingStatusItem,
    CreateBranchRequestPayload,
    CreateBranchStaffRequest,
    DailyClosingStatus,
    DecideBranchRequestPayload,
    ManagerActionQueueItem,
    ReviewBranchDailyClosingRequest,
    StoreAttentionSummaryItem,
    UpdateBranchRequestExecutionPayload,
    UpdateBranchStaffRequest,
    UpsertBranchDailyClosingRequest,
)
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import Product
from app.modules.products.profitability import (
    compute_product_profitability,
    format_signed_decimal_amount,
    user_can_view_cost,
)
from app.modules.products.repository import resolve_product_by_identifier
from app.modules.products.schemas import format_decimal_amount
from app.modules.sales.models import OperationalSaleCollection, OperationalSaleOrder, SalesOrder, SalesOrderItem
from app.modules.sales.profiles import resolve_sales_source_profile


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(8)}"


def _quantize_vnd(val: Decimal) -> Decimal:
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _fmt_vnd_str(val: Decimal | None) -> str:
    if val is None:
        return "0"
    return str(_quantize_vnd(val))


def _resolve_active_branch(
    session: Session,
    *,
    source_namespace: str,
    scope: UserLocationScope,
    location_public_id: str,
) -> OrgLocation:
    clean_id = (location_public_id or "").strip()
    assert_location_id_permitted(scope, clean_id)
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.public_id == clean_id,
        )
    )
    if loc is None:
        raise OrgResourceNotFoundError("Không tìm thấy chi nhánh yêu cầu.")
    if loc.is_system_unknown or loc.status != "ACTIVE":
        raise AppServiceError(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            error_code="VALIDATION_ERROR",
            message="Thao tác chỉ áp dụng cho chi nhánh đang hoạt động.",
        )
    return loc


def _load_users_by_id(session: Session, user_ids: set[int]) -> dict[int, AuthUser]:
    if not user_ids:
        return {}
    rows = list(session.scalars(select(AuthUser).where(AuthUser.id.in_(user_ids))))
    return {u.id: u for u in rows}


@dataclass(frozen=True)
class _DailySystemMetrics:
    orders_count: int
    gross_revenue_vnd: Decimal
    returns_amount_vnd: Decimal
    net_revenue_vnd: Decimal
    cogs_vnd: Decimal | None
    gross_profit_vnd: Decimal | None
    cost_coverage_pct: Decimal
    reconciliation_scope: str
    pos_cash_revenue_vnd: Decimal | None
    pos_non_cash_revenue_vnd: Decimal | None
    pos_unpaid_revenue_vnd: Decimal
    debt_returns_vnd: Decimal
    debt_collected_cash_vnd: Decimal
    debt_collected_non_cash_vnd: Decimal
    pos_orders_count: int
    imported_orders_count: int

    @property
    def expected_receipts_vnd(self) -> Decimal:
        """Money the store should hold for this day: its revenue, less what was sold on credit, plus old debts paid."""
        return (
            self.net_revenue_vnd
            - self.pos_unpaid_revenue_vnd
            + self.debt_returns_vnd
            + self.debt_collected_cash_vnd
            + self.debt_collected_non_cash_vnd
        )


def _scope_note_vi(scope_code: str, pos_orders: int, imported_orders: int) -> str:
    if scope_code == "POS_PAYMENT_BREAKDOWN_REFERENCE" and pos_orders > 0:
        return (
            f"Phạm vi chốt doanh thu & đối chiếu tham khảo theo phương thức thanh toán từ {pos_orders} đơn tại quầy "
            f"({imported_orders} đơn nhập từ tệp không tách phương thức thanh toán; chưa bao gồm số dư quỹ đầu ca, thu chi lẻ và nộp quỹ)."
        )
    return (
        "Phạm vi chốt doanh thu và khai báo thực thu cuối ngày (chưa có sổ quỹ đầu ca, phiếu thu/chi lẻ, nộp tiền về quỹ nên không phải đối soát tồn két tiền mặt đầy đủ)."
    )


def _compute_daily_system_metrics(
    session: Session,
    *,
    source_namespace: str,
    location: OrgLocation,
    closing_date: date,
) -> _DailySystemMetrics:
    verified_channels = tuple(
        sorted(
            set(
                session.scalars(
                    select(OrgChannelLocationMapping.legacy_channel).where(
                        OrgChannelLocationMapping.source_namespace == source_namespace,
                        OrgChannelLocationMapping.mapping_status == "VERIFIED",
                        OrgChannelLocationMapping.location_id == location.id,
                    )
                )
            )
        )
    )
    if verified_channels:
        loc_cond = or_(
            SalesOrder.location_id == location.id,
            and_(
                SalesOrder.location_id.is_(None),
                SalesOrder.channel.in_(verified_channels),
            ),
        )
    else:
        loc_cond = SalesOrder.location_id == location.id

    sales_row = session.execute(
        select(
            func.count(func.distinct(SalesOrder.id)),
            func.coalesce(func.sum(SalesOrderItem.line_revenue), 0),
            func.sum(SalesOrderItem.line_cogs),
            func.count(SalesOrderItem.line_cogs),
            func.coalesce(
                func.sum(
                    case(
                        (SalesOrderItem.line_cogs.is_not(None), SalesOrderItem.line_revenue),
                        else_=0,
                    )
                ),
                0,
            ),
        )
        .select_from(SalesOrderItem)
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .where(
            SalesOrder.source_namespace == source_namespace,
            SalesOrder.order_date == closing_date,
            loc_cond,
        )
    ).one()

    orders_count = int(sales_row[0] or 0)
    gross_rev = _quantize_vnd(Decimal(sales_row[1] or 0))
    cogs_count = int(sales_row[3] or 0)
    cogs_val = _quantize_vnd(Decimal(sales_row[2])) if cogs_count > 0 and sales_row[2] is not None else None
    costed_rev = Decimal(sales_row[4] or 0)

    returned_sum, restocked_cost_sum = session.execute(
        select(
            func.coalesce(func.sum(SalesCustomerReturn.reversed_net_revenue_amount), 0),
            func.coalesce(func.sum(SalesCustomerReturn.verified_restocked_cogs_reversed_amount), 0),
        ).where(
            SalesCustomerReturn.source_namespace == source_namespace,
            SalesCustomerReturn.location_id == location.id,
            SalesCustomerReturn.return_date == closing_date,
            SalesCustomerReturn.status == "POSTED",
        )
    ).one()
    returns_val = _quantize_vnd(Decimal(returned_sum))
    if cogs_val is not None:  # goods back on the shelf take their cost with them
        cogs_val -= _quantize_vnd(Decimal(restocked_cost_sum))

    net_rev = gross_rev - returns_val
    gross_profit = (net_rev - cogs_val) if cogs_val is not None else None
    if gross_rev > 0:
        cov_pct = ((costed_rev * Decimal(100)) / gross_rev).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        cov_pct = max(Decimal("0.00"), min(Decimal("100.00"), cov_pct))
    else:
        cov_pct = Decimal("100.00") if orders_count == 0 else Decimal("0.00")

    # Compute optional payment breakdown from confirmed OperationalSaleOrder rows (never fabricated for CSV imports)
    pos_rows = session.execute(
        select(
            OperationalSaleOrder.payment_method,
            OperationalSaleOrder.payment_status,
            func.count(OperationalSaleOrder.id),
            func.coalesce(func.sum(OperationalSaleOrder.net_revenue_amount), 0),
        )
        .where(
            OperationalSaleOrder.source_namespace == source_namespace,
            OperationalSaleOrder.location_id == location.id,
            OperationalSaleOrder.sale_date == closing_date,
            OperationalSaleOrder.status == "CONFIRMED",
        )
        .group_by(OperationalSaleOrder.payment_method, OperationalSaleOrder.payment_status)
    ).all()
    pos_cash = Decimal("0")
    pos_non_cash = Decimal("0")
    pos_unpaid = Decimal("0")
    pos_orders_cnt = 0
    for pm, paid, cnt, amt in pos_rows:
        c_int = int(cnt or 0)
        a_dec = _quantize_vnd(Decimal(amt or 0))
        pos_orders_cnt += c_int
        if paid == "UNPAID_MANUAL":
            pos_unpaid += a_dec
        elif str(pm) == "CASH_MANUAL":
            pos_cash += a_dec
        else:
            pos_non_cash += a_dec
    imported_cnt = max(0, orders_count - pos_orders_cnt)

    # Goods of an unpaid sale that come back lower the revenue, yet no money left the store for them.
    kept_back = func.greatest(0, SalesCustomerReturn.reversed_net_revenue_amount - SalesCustomerReturn.refund_amount)
    debt_returns = session.scalar(
        select(func.coalesce(func.sum(kept_back), 0))
        .join(OperationalSaleOrder, OperationalSaleOrder.id == SalesCustomerReturn.operational_sale_id)
        .where(
            SalesCustomerReturn.source_namespace == source_namespace,
            SalesCustomerReturn.location_id == location.id,
            SalesCustomerReturn.return_date == closing_date,
            OperationalSaleOrder.payment_status == "UNPAID_MANUAL",
        )
    )
    is_cash = OperationalSaleCollection.payment_method == "CASH_MANUAL"
    collected_cash, collected_non_cash = session.execute(
        select(
            func.coalesce(func.sum(OperationalSaleCollection.amount).filter(is_cash), 0),
            func.coalesce(func.sum(OperationalSaleCollection.amount).filter(~is_cash), 0),
        ).where(
            OperationalSaleCollection.source_namespace == source_namespace,
            OperationalSaleCollection.location_id == location.id,
            OperationalSaleCollection.collected_on == closing_date,
        )
    ).one()
    rec_scope = (
        "POS_PAYMENT_BREAKDOWN_REFERENCE"
        if pos_orders_cnt > 0
        else "REVENUE_DECLARATION_ONLY"
    )

    return _DailySystemMetrics(
        orders_count=orders_count,
        gross_revenue_vnd=gross_rev,
        returns_amount_vnd=returns_val,
        net_revenue_vnd=net_rev,
        cogs_vnd=cogs_val,
        gross_profit_vnd=gross_profit,
        cost_coverage_pct=cov_pct,
        reconciliation_scope=rec_scope,
        pos_cash_revenue_vnd=pos_cash if pos_orders_cnt > 0 else None,
        pos_non_cash_revenue_vnd=pos_non_cash if pos_orders_cnt > 0 else None,
        pos_unpaid_revenue_vnd=pos_unpaid,
        debt_returns_vnd=_quantize_vnd(Decimal(debt_returns or 0)),
        debt_collected_cash_vnd=Decimal(collected_cash),
        debt_collected_non_cash_vnd=Decimal(collected_non_cash),
        pos_orders_count=pos_orders_cnt,
        imported_orders_count=imported_cnt,
    )


def _closing_to_item(
    row: BranchDailyClosing,
    *,
    location: OrgLocation,
    users_by_id: dict[int, AuthUser],
    can_view_cost: bool,
    events: list[BranchDailyClosingEventItem] | None = None,
) -> BranchDailyClosingItem:
    sub_user = users_by_id.get(row.submitted_by_user_id) if row.submitted_by_user_id else None
    rev_user = users_by_id.get(row.reviewed_by_user_id) if row.reviewed_by_user_id else None
    rec_scope = str(getattr(row, "reconciliation_scope", None) or "REVENUE_DECLARATION_ONLY")
    pos_cnt = int(getattr(row, "pos_orders_count", 0) or 0)
    imp_cnt = int(getattr(row, "imported_orders_count", 0) or 0)
    return BranchDailyClosingItem(
        closing_id=row.public_id,
        location_id=location.public_id,
        location_code=location.location_code,
        location_name=location.location_name,
        closing_date=row.closing_date,
        status=row.status,  # type: ignore[arg-type]
        system_orders_count=int(row.system_orders_count),
        system_gross_revenue_vnd=_fmt_vnd_str(Decimal(row.system_gross_revenue_vnd)),
        system_returns_amount_vnd=_fmt_vnd_str(Decimal(row.system_returns_amount_vnd)),
        system_net_revenue_vnd=_fmt_vnd_str(Decimal(row.system_net_revenue_vnd)),
        system_cogs_vnd=(
            _fmt_vnd_str(Decimal(row.system_cogs_vnd))
            if can_view_cost and row.system_cogs_vnd is not None
            else None
        ),
        system_gross_profit_vnd=(
            _fmt_vnd_str(Decimal(row.system_gross_profit_vnd))
            if can_view_cost and row.system_gross_profit_vnd is not None
            else None
        ),
        cost_coverage_pct=float(row.cost_coverage_pct or 0),
        reconciliation_scope=rec_scope,  # type: ignore[arg-type]
        reconciliation_scope_note_vi=_scope_note_vi(rec_scope, pos_cnt, imp_cnt),
        pos_cash_revenue_vnd=(
            _fmt_vnd_str(Decimal(row.pos_cash_revenue_vnd))
            if row.pos_cash_revenue_vnd is not None
            else None
        ),
        pos_non_cash_revenue_vnd=(
            _fmt_vnd_str(Decimal(row.pos_non_cash_revenue_vnd))
            if row.pos_non_cash_revenue_vnd is not None
            else None
        ),
        pos_unpaid_revenue_vnd=_fmt_vnd_str(row.pos_unpaid_revenue_vnd),
        debt_returns_vnd=_fmt_vnd_str(row.debt_returns_vnd),
        debt_collected_cash_vnd=_fmt_vnd_str(row.debt_collected_cash_vnd),
        debt_collected_non_cash_vnd=_fmt_vnd_str(row.debt_collected_non_cash_vnd),
        expected_receipts_vnd=_fmt_vnd_str(
            row.system_net_revenue_vnd if row.expected_receipts_vnd is None else row.expected_receipts_vnd
        ),
        pos_orders_count=pos_cnt,
        imported_orders_count=imp_cnt,
        revision_number=int(getattr(row, "revision_number", 1) or 1),
        declared_cash_vnd=_fmt_vnd_str(Decimal(row.declared_cash_vnd)),
        declared_transfer_vnd=_fmt_vnd_str(Decimal(row.declared_transfer_vnd)),
        variance_vnd=_fmt_vnd_str(Decimal(row.variance_vnd)),
        variance_note=row.variance_note,
        operational_notes=row.operational_notes,
        submitted_by_username=sub_user.username if sub_user else None,
        submitted_by_display_name=sub_user.display_name if sub_user else None,
        submitted_at=row.submitted_at,
        reviewed_by_username=rev_user.username if rev_user else None,
        reviewed_by_display_name=rev_user.display_name if rev_user else None,
        reviewed_at=row.reviewed_at,
        review_note=row.review_note,
        cost_visibility="VISIBLE" if can_view_cost else "RESTRICTED",
        events=events or [],
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def preview_branch_daily_closing(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: BranchDailyClosingPreviewRequest,
) -> BranchDailyClosingPreviewResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    loc = _resolve_active_branch(
        session,
        source_namespace=ns,
        scope=scope,
        location_public_id=payload.location_id,
    )
    metrics = _compute_daily_system_metrics(
        session,
        source_namespace=ns,
        location=loc,
        closing_date=payload.closing_date,
    )
    existing = session.scalar(
        select(BranchDailyClosing).where(
            BranchDailyClosing.source_namespace == ns,
            BranchDailyClosing.location_id == loc.id,
            BranchDailyClosing.closing_date == payload.closing_date,
        )
    )
    can_view_cost = user_can_view_cost(current_user)
    return BranchDailyClosingPreviewResponse(
        location_id=loc.public_id,
        location_code=loc.location_code,
        location_name=loc.location_name,
        closing_date=payload.closing_date,
        system_orders_count=metrics.orders_count,
        system_gross_revenue_vnd=_fmt_vnd_str(metrics.gross_revenue_vnd),
        system_returns_amount_vnd=_fmt_vnd_str(metrics.returns_amount_vnd),
        system_net_revenue_vnd=_fmt_vnd_str(metrics.net_revenue_vnd),
        system_cogs_vnd=(
            _fmt_vnd_str(metrics.cogs_vnd)
            if can_view_cost and metrics.cogs_vnd is not None
            else None
        ),
        system_gross_profit_vnd=(
            _fmt_vnd_str(metrics.gross_profit_vnd)
            if can_view_cost and metrics.gross_profit_vnd is not None
            else None
        ),
        cost_coverage_pct=float(metrics.cost_coverage_pct),
        reconciliation_scope=metrics.reconciliation_scope,  # type: ignore[arg-type]
        reconciliation_scope_note_vi=_scope_note_vi(
            metrics.reconciliation_scope,
            metrics.pos_orders_count,
            metrics.imported_orders_count,
        ),
        pos_cash_revenue_vnd=(
            _fmt_vnd_str(metrics.pos_cash_revenue_vnd)
            if metrics.pos_cash_revenue_vnd is not None
            else None
        ),
        pos_non_cash_revenue_vnd=(
            _fmt_vnd_str(metrics.pos_non_cash_revenue_vnd)
            if metrics.pos_non_cash_revenue_vnd is not None
            else None
        ),
        pos_unpaid_revenue_vnd=_fmt_vnd_str(metrics.pos_unpaid_revenue_vnd),
        debt_returns_vnd=_fmt_vnd_str(metrics.debt_returns_vnd),
        debt_collected_cash_vnd=_fmt_vnd_str(metrics.debt_collected_cash_vnd),
        debt_collected_non_cash_vnd=_fmt_vnd_str(metrics.debt_collected_non_cash_vnd),
        expected_receipts_vnd=_fmt_vnd_str(metrics.expected_receipts_vnd),
        pos_orders_count=metrics.pos_orders_count,
        imported_orders_count=metrics.imported_orders_count,
        existing_closing_id=existing.public_id if existing else None,
        existing_status=existing.status if existing else None,  # type: ignore[arg-type]
    )


def list_branch_daily_closings(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    status_filter: DailyClosingStatus | None = None,
    closing_date: date | None = None,
    limit: int = 50,
) -> BranchDailyClosingListResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    if location_id and location_id.strip():
        assert_location_id_permitted(scope, location_id.strip())

    loc_stmt = select(OrgLocation).where(
        OrgLocation.source_namespace == ns,
        OrgLocation.is_system_unknown.is_(False),
    )
    if scope.enforced and not scope.has_all_access:
        loc_stmt = loc_stmt.where(OrgLocation.id.in_(scope.allowed_location_ids))
    locs = list(session.scalars(loc_stmt.order_by(OrgLocation.location_name.asc(), OrgLocation.id.asc())))
    locs_by_id = {loc.id: loc for loc in locs}

    conditions = [BranchDailyClosing.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        conditions.append(BranchDailyClosing.location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        target_loc = next((loc for loc in locs if loc.public_id == location_id.strip()), None)
        if target_loc is None:
            raise OrgResourceNotFoundError("Không tìm thấy chi nhánh yêu cầu.")
        conditions.append(BranchDailyClosing.location_id == target_loc.id)
    if status_filter is not None:
        conditions.append(BranchDailyClosing.status == status_filter)
    if closing_date is not None:
        conditions.append(BranchDailyClosing.closing_date == closing_date)

    rows = list(
        session.scalars(
            select(BranchDailyClosing)
            .where(*conditions)
            .order_by(BranchDailyClosing.closing_date.desc(), BranchDailyClosing.updated_at.desc())
            .limit(limit)
        )
    )
    total = int(
        session.scalar(select(func.count(BranchDailyClosing.id)).where(*conditions)) or 0
    )

    user_ids: set[int] = set()
    closing_ids = [row.id for row in rows]
    event_rows = (
        list(
            session.scalars(
                select(BranchDailyClosingEvent)
                .where(BranchDailyClosingEvent.closing_id.in_(closing_ids))
                .order_by(BranchDailyClosingEvent.created_at.desc(), BranchDailyClosingEvent.id.desc())
            )
        )
        if closing_ids
        else []
    )
    for row in rows:
        if row.submitted_by_user_id:
            user_ids.add(row.submitted_by_user_id)
        if row.reviewed_by_user_id:
            user_ids.add(row.reviewed_by_user_id)
    for ev in event_rows:
        if ev.actor_user_id:
            user_ids.add(ev.actor_user_id)
    users_by_id = _load_users_by_id(session, user_ids)
    events_by_closing: dict[int, list[BranchDailyClosingEventItem]] = {}
    for ev in event_rows:
        actor = users_by_id.get(ev.actor_user_id) if ev.actor_user_id else None
        events_by_closing.setdefault(ev.closing_id, []).append(
            BranchDailyClosingEventItem(
                event_id=ev.public_id,
                event_type=ev.event_type,
                from_status=ev.from_status,
                to_status=ev.to_status,
                revision_number=int(ev.revision_number),
                declared_cash_vnd=_fmt_vnd_str(Decimal(ev.declared_cash_vnd)),
                declared_transfer_vnd=_fmt_vnd_str(Decimal(ev.declared_transfer_vnd)),
                variance_vnd=_fmt_vnd_str(Decimal(ev.variance_vnd)),
                note=ev.note,
                actor_display_name=actor.display_name if actor else None,
                created_at=ev.created_at,
            )
        )
    can_view_cost = user_can_view_cost(current_user)

    items = [
        _closing_to_item(
            row,
            location=locs_by_id[row.location_id],
            users_by_id=users_by_id,
            can_view_cost=can_view_cost,
            events=events_by_closing.get(row.id, [])[:15],
        )
        for row in rows
        if row.location_id in locs_by_id
    ]

    board_date = closing_date or vietnam_today()
    # A warehouse sells nothing, so it has no day to close.
    active_locs = sorted(
        (loc for loc in locs if loc.status == "ACTIVE" and loc.location_type != "WAREHOUSE"),
        key=lambda loc: loc.location_code,
    )
    board_rows = {
        r.location_id: r
        for r in session.scalars(
            select(BranchDailyClosing).where(
                BranchDailyClosing.source_namespace == ns,
                BranchDailyClosing.closing_date == board_date,
                BranchDailyClosing.location_id.in_([l.id for l in active_locs] or [-1]),
            )
        )
    }
    today_board: list[BranchTodayClosingStatusItem] = []
    for loc in active_locs:
        existing = board_rows.get(loc.id)
        if existing is not None:
            today_board.append(
                BranchTodayClosingStatusItem(
                    location_id=loc.public_id,
                    location_code=loc.location_code,
                    location_name=loc.location_name,
                    closing_date=board_date,
                    closing_id=existing.public_id,
                    status=existing.status,  # type: ignore[arg-type]
                    system_net_revenue_vnd=_fmt_vnd_str(Decimal(existing.system_net_revenue_vnd)),
                    variance_vnd=_fmt_vnd_str(Decimal(existing.variance_vnd)),
                )
            )
        else:
            sys_m = _compute_daily_system_metrics(
                session,
                source_namespace=ns,
                location=loc,
                closing_date=board_date,
            )
            today_board.append(
                BranchTodayClosingStatusItem(
                    location_id=loc.public_id,
                    location_code=loc.location_code,
                    location_name=loc.location_name,
                    closing_date=board_date,
                    closing_id=None,
                    status="NOT_SUBMITTED",
                    system_net_revenue_vnd=_fmt_vnd_str(sys_m.net_revenue_vnd),
                    variance_vnd=None,
                )
            )

    return BranchDailyClosingListResponse(
        items=items,
        total=total,
        today_date=board_date,
        today_board=today_board,
    )


def upsert_branch_daily_closing(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpsertBranchDailyClosingRequest,
) -> BranchDailyClosingItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    loc = _resolve_active_branch(
        session,
        source_namespace=ns,
        scope=scope,
        location_public_id=payload.location_id,
    )
    metrics = _compute_daily_system_metrics(
        session,
        source_namespace=ns,
        location=loc,
        closing_date=payload.closing_date,
    )
    declared_cash = _quantize_vnd(payload.declared_cash_vnd)
    declared_transfer = _quantize_vnd(payload.declared_transfer_vnd)
    variance_vnd = (declared_cash + declared_transfer) - metrics.expected_receipts_vnd

    now = _utc_now()
    existing = session.scalar(
        select(BranchDailyClosing)
        .where(
            BranchDailyClosing.source_namespace == ns,
            BranchDailyClosing.location_id == loc.id,
            BranchDailyClosing.closing_date == payload.closing_date,
        )
        .with_for_update()
    )
    if existing is not None and existing.status == "VERIFIED":
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="BRANCH_CLOSING_ALREADY_VERIFIED",
            message="Phiếu chốt sổ ngày này đã được Tổng công ty xác nhận, không thể sửa lại.",
        )

    next_status: DailyClosingStatus = "SUBMITTED" if payload.submit_now else "DRAFT"
    prev_status: str | None = existing.status if existing is not None else None
    if existing is None:
        row = BranchDailyClosing(
            public_id=_gen_id("bdc"),
            source_namespace=ns,
            location_id=loc.id,
            closing_date=payload.closing_date,
            status=next_status,
            system_orders_count=metrics.orders_count,
            system_gross_revenue_vnd=metrics.gross_revenue_vnd,
            system_returns_amount_vnd=metrics.returns_amount_vnd,
            system_net_revenue_vnd=metrics.net_revenue_vnd,
            system_cogs_vnd=metrics.cogs_vnd,
            system_gross_profit_vnd=metrics.gross_profit_vnd,
            cost_coverage_pct=metrics.cost_coverage_pct,
            reconciliation_scope=metrics.reconciliation_scope,
            pos_cash_revenue_vnd=metrics.pos_cash_revenue_vnd,
            pos_non_cash_revenue_vnd=metrics.pos_non_cash_revenue_vnd,
            pos_unpaid_revenue_vnd=metrics.pos_unpaid_revenue_vnd,
            debt_returns_vnd=metrics.debt_returns_vnd,
            debt_collected_cash_vnd=metrics.debt_collected_cash_vnd,
            debt_collected_non_cash_vnd=metrics.debt_collected_non_cash_vnd,
            expected_receipts_vnd=metrics.expected_receipts_vnd,
            pos_orders_count=metrics.pos_orders_count,
            imported_orders_count=metrics.imported_orders_count,
            revision_number=1,
            declared_cash_vnd=declared_cash,
            declared_transfer_vnd=declared_transfer,
            variance_vnd=variance_vnd,
            variance_note=payload.variance_note,
            operational_notes=payload.operational_notes,
            submitted_by_user_id=current_user.id if payload.submit_now else None,
            submitted_at=now if payload.submit_now else None,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        session.flush()
    else:
        row = existing
        row.status = next_status
        row.system_orders_count = metrics.orders_count
        row.system_gross_revenue_vnd = metrics.gross_revenue_vnd
        row.system_returns_amount_vnd = metrics.returns_amount_vnd
        row.system_net_revenue_vnd = metrics.net_revenue_vnd
        row.system_cogs_vnd = metrics.cogs_vnd
        row.system_gross_profit_vnd = metrics.gross_profit_vnd
        row.cost_coverage_pct = metrics.cost_coverage_pct
        row.reconciliation_scope = metrics.reconciliation_scope
        row.pos_cash_revenue_vnd = metrics.pos_cash_revenue_vnd
        row.pos_non_cash_revenue_vnd = metrics.pos_non_cash_revenue_vnd
        row.pos_unpaid_revenue_vnd = metrics.pos_unpaid_revenue_vnd
        row.debt_returns_vnd = metrics.debt_returns_vnd
        row.debt_collected_cash_vnd = metrics.debt_collected_cash_vnd
        row.debt_collected_non_cash_vnd = metrics.debt_collected_non_cash_vnd
        row.expected_receipts_vnd = metrics.expected_receipts_vnd
        row.pos_orders_count = metrics.pos_orders_count
        row.imported_orders_count = metrics.imported_orders_count
        row.revision_number = int(row.revision_number or 1) + 1
        row.declared_cash_vnd = declared_cash
        row.declared_transfer_vnd = declared_transfer
        row.variance_vnd = variance_vnd
        row.variance_note = payload.variance_note
        row.operational_notes = payload.operational_notes
        if payload.submit_now:
            row.submitted_by_user_id = current_user.id
            row.submitted_at = now
        row.updated_at = now

    ev_type = (
        "RESUBMITTED_EXPLANATION"
        if (payload.submit_now and prev_status == "DISCREPANCY_FLAGGED")
        else ("SUBMITTED" if payload.submit_now else "DRAFT_SAVED")
    )
    ev_row = BranchDailyClosingEvent(
        public_id=_gen_id("bdce"),
        closing_id=row.id,
        event_type=ev_type,
        from_status=prev_status,
        to_status=next_status,
        revision_number=int(row.revision_number),
        declared_cash_vnd=declared_cash,
        declared_transfer_vnd=declared_transfer,
        variance_vnd=variance_vnd,
        note=payload.variance_note or payload.operational_notes,
        actor_user_id=current_user.id,
        created_at=now,
    )
    session.add(ev_row)
    session.flush()

    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="BRANCH_CLOSING_SUBMITTED" if payload.submit_now else "BRANCH_CLOSING_DRAFT_SAVED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=loc.id,
        target_type="BRANCH_DAILY_CLOSING",
        target_id=row.public_id,
        outcome="SUCCEEDED",
        summary_vi=(
            f"{loc.location_name} "
            f"{'gửi chốt sổ' if payload.submit_now else 'lưu nháp chốt sổ'} "
            f"ngày {payload.closing_date.strftime('%d/%m/%Y')} (chênh lệch {variance_vnd} ₫)."
        ),
        details={
            "location_id": loc.public_id,
            "closing_date": payload.closing_date.isoformat(),
            "status": next_status,
            "revision_number": int(row.revision_number),
            "system_net_revenue_vnd": str(metrics.net_revenue_vnd),
            "expected_receipts_vnd": str(metrics.expected_receipts_vnd),
            "variance_vnd": str(variance_vnd),
        },
    )
    session.commit()
    session.refresh(row)

    # Strictly post-commit notification into linked work thread (never fires on rollback)
    if payload.submit_now:
        emit_work_event_system_message_post_commit(
            settings=settings,
            source_namespace=ns,
            work_entity_type="DAILY_CLOSING",
            work_entity_id=row.public_id,
            summary_vi=(
                f"{current_user.display_name} đã "
                f"{'gửi lại giải trình chốt sổ' if ev_type == 'RESUBMITTED_EXPLANATION' else 'gửi phiếu chốt sổ'} "
                f"ngày {row.closing_date.strftime('%d/%m/%Y')} ({loc.location_name}) — lần {row.revision_number}."
            ),
            actor_user_id=current_user.id,
            dedupe_key=f"cls_{row.public_id}_rev_{row.revision_number}_{ev_type}",
        )

    all_events = list(
        session.scalars(
            select(BranchDailyClosingEvent)
            .where(BranchDailyClosingEvent.closing_id == row.id)
            .order_by(BranchDailyClosingEvent.created_at.desc(), BranchDailyClosingEvent.id.desc())
            .limit(15)
        )
    )
    uid_set = {uid for uid in (row.submitted_by_user_id, row.reviewed_by_user_id) if uid}
    uid_set.update(e.actor_user_id for e in all_events if e.actor_user_id)
    users_by_id = _load_users_by_id(session, uid_set)
    event_items = [
        BranchDailyClosingEventItem(
            event_id=e.public_id,
            event_type=e.event_type,
            from_status=e.from_status,
            to_status=e.to_status,
            revision_number=int(e.revision_number),
            declared_cash_vnd=_fmt_vnd_str(Decimal(e.declared_cash_vnd)),
            declared_transfer_vnd=_fmt_vnd_str(Decimal(e.declared_transfer_vnd)),
            variance_vnd=_fmt_vnd_str(Decimal(e.variance_vnd)),
            note=e.note,
            actor_display_name=(
                users_by_id[e.actor_user_id].display_name
                if e.actor_user_id and e.actor_user_id in users_by_id
                else None
            ),
            created_at=e.created_at,
        )
        for e in all_events
    ]
    return _closing_to_item(
        row,
        location=loc,
        users_by_id=users_by_id,
        can_view_cost=user_can_view_cost(current_user),
        events=event_items,
    )


def review_branch_daily_closing(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    closing_id: str,
    payload: ReviewBranchDailyClosingRequest,
) -> BranchDailyClosingItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    row = session.scalar(
        select(BranchDailyClosing)
        .where(
            BranchDailyClosing.source_namespace == ns,
            BranchDailyClosing.public_id == closing_id,
        )
        .with_for_update()
    )
    if row is None:
        raise OrgResourceNotFoundError("Không tìm thấy phiếu chốt sổ cần đối soát.")
    if row.status == "DRAFT":
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="BRANCH_CLOSING_NOT_SUBMITTED",
            message="Phiếu chốt sổ đang ở trạng thái nháp và chưa được chi nhánh gửi lên.",
        )
    if row.status == "VERIFIED":
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="BRANCH_CLOSING_ALREADY_VERIFIED",
            message="Phiếu chốt sổ đã được xác nhận chốt và không thể đối soát lại.",
        )
    if row.submitted_by_user_id is not None and row.submitted_by_user_id == current_user.id:
        raise RolePermissionDeniedError(
            "Không được phép tự đối soát phiếu chốt sổ do chính mình gửi lên."
        )

    loc = session.get(OrgLocation, row.location_id)
    if loc is None:
        raise OrgResourceNotFoundError("Không tìm thấy chi nhánh của phiếu chốt sổ.")

    prev_status = row.status
    now = _utc_now()
    row.status = payload.decision
    row.reviewed_by_user_id = current_user.id
    row.reviewed_at = now
    row.review_note = payload.review_note
    row.updated_at = now

    session.add(
        BranchDailyClosingEvent(
            public_id=_gen_id("bdce"),
            closing_id=row.id,
            event_type=payload.decision,
            from_status=prev_status,
            to_status=payload.decision,
            revision_number=int(row.revision_number or 1),
            declared_cash_vnd=Decimal(row.declared_cash_vnd),
            declared_transfer_vnd=Decimal(row.declared_transfer_vnd),
            variance_vnd=Decimal(row.variance_vnd),
            note=payload.review_note,
            actor_user_id=current_user.id,
            created_at=now,
        )
    )

    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="BRANCH_CLOSING_REVIEWED",
        severity="WARNING" if payload.decision == "DISCREPANCY_FLAGGED" else "INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=loc.id,
        target_type="BRANCH_DAILY_CLOSING",
        target_id=row.public_id,
        outcome="SUCCEEDED",
        summary_vi=(
            f"Đối soát phiếu chốt sổ {loc.location_name} ngày {row.closing_date.isoformat()}: "
            f"{payload.decision}."
        ),
        details={
            "decision": payload.decision,
            "review_note": payload.review_note,
        },
    )
    session.commit()
    session.refresh(row)

    emit_work_event_system_message_post_commit(
        settings=settings,
        source_namespace=ns,
        work_entity_type="DAILY_CLOSING",
        work_entity_id=row.public_id,
        summary_vi=(
            f"{current_user.display_name} đã "
            f"{'xác nhận khớp phiếu chốt sổ' if payload.decision == 'VERIFIED' else 'yêu cầu giải trình chênh lệch phiếu chốt sổ'} "
            f"ngày {row.closing_date.strftime('%d/%m/%Y')} ({loc.location_name})"
            + (f": {payload.review_note}" if payload.review_note else ".")
        ),
        actor_user_id=current_user.id,
        dedupe_key=f"cls_rev_{row.public_id}_{row.revision_number}_{payload.decision}",
    )

    all_events = list(
        session.scalars(
            select(BranchDailyClosingEvent)
            .where(BranchDailyClosingEvent.closing_id == row.id)
            .order_by(BranchDailyClosingEvent.created_at.desc(), BranchDailyClosingEvent.id.desc())
            .limit(15)
        )
    )
    uid_set = {uid for uid in (row.submitted_by_user_id, row.reviewed_by_user_id) if uid}
    uid_set.update(e.actor_user_id for e in all_events if e.actor_user_id)
    users_by_id = _load_users_by_id(session, uid_set)
    event_items = [
        BranchDailyClosingEventItem(
            event_id=e.public_id,
            event_type=e.event_type,
            from_status=e.from_status,
            to_status=e.to_status,
            revision_number=int(e.revision_number),
            declared_cash_vnd=_fmt_vnd_str(Decimal(e.declared_cash_vnd)),
            declared_transfer_vnd=_fmt_vnd_str(Decimal(e.declared_transfer_vnd)),
            variance_vnd=_fmt_vnd_str(Decimal(e.variance_vnd)),
            note=e.note,
            actor_display_name=(
                users_by_id[e.actor_user_id].display_name
                if e.actor_user_id and e.actor_user_id in users_by_id
                else None
            ),
            created_at=e.created_at,
        )
        for e in all_events
    ]
    return _closing_to_item(
        row,
        location=loc,
        users_by_id=users_by_id,
        can_view_cost=user_can_view_cost(current_user),
        events=event_items,
    )


# ---------------------------------------------------------------------------
# 2-Level Operational Requests
# ---------------------------------------------------------------------------


def _request_to_item(
    row: BranchOperationalRequest,
    *,
    location: OrgLocation,
    users_by_id: dict[int, AuthUser],
) -> BranchOperationalRequestItem:
    req_user = users_by_id.get(row.requested_by_user_id) if row.requested_by_user_id else None
    dec_user = users_by_id.get(row.decided_by_user_id) if row.decided_by_user_id else None
    assigned_user = users_by_id.get(row.assigned_to_user_id) if row.assigned_to_user_id else None
    exec_user = users_by_id.get(row.executed_by_user_id) if row.executed_by_user_id else None
    try:
        parsed_payload = json.loads(row.payload_json) if row.payload_json else {}
        if not isinstance(parsed_payload, dict):
            parsed_payload = {}
    except Exception:
        parsed_payload = {}
    try:
        parsed_evidence = json.loads(row.evidence_summary_json) if row.evidence_summary_json else None
        if not isinstance(parsed_evidence, dict):
            parsed_evidence = None
    except Exception:
        parsed_evidence = None
    try:
        parsed_atts = json.loads(row.attachment_ids_json) if row.attachment_ids_json else []
        if not isinstance(parsed_atts, list):
            parsed_atts = []
    except Exception:
        parsed_atts = []
    return BranchOperationalRequestItem(
        request_id=row.public_id,
        location_id=location.public_id,
        location_code=location.location_code,
        location_name=location.location_name,
        request_type=row.request_type,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        priority_level=getattr(row, "priority_level", "MEDIUM") or "MEDIUM",  # type: ignore[arg-type]
        title=row.title,
        reason_vi=row.reason_vi,
        payload=parsed_payload,
        estimated_value_vnd=(
            _fmt_vnd_str(Decimal(row.estimated_value_vnd))
            if row.estimated_value_vnd is not None
            else None
        ),
        requested_by_username=req_user.username if req_user else None,
        requested_by_display_name=req_user.display_name if req_user else None,
        decided_by_username=dec_user.username if dec_user else None,
        decided_by_display_name=dec_user.display_name if dec_user else None,
        decision_note=row.decision_note,
        decided_at=row.decided_at,
        linked_artifact_type=row.linked_artifact_type,
        linked_artifact_id=row.linked_artifact_id,
        assigned_to_display_name=assigned_user.display_name if assigned_user else None,
        evidence_summary=parsed_evidence,
        attachment_ids=[str(a) for a in parsed_atts],
        source_message_id=row.source_message_id,
        execution_status=getattr(row, "execution_status", "NOT_APPLICABLE") or "NOT_APPLICABLE",  # type: ignore[arg-type]
        execution_note=row.execution_note,
        execution_doc_ref=row.execution_doc_ref,
        executed_by_display_name=exec_user.display_name if exec_user else None,
        executed_at=row.executed_at,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _validate_and_enrich_request_payload(
    session: Session,
    *,
    source_namespace: str,
    request_type: BranchRequestType,
    raw_payload: dict[str, Any],
) -> tuple[dict[str, Any], Decimal | None]:
    clean: dict[str, Any] = dict(raw_payload or {})
    if request_type == "LOCAL_PRICE_CHANGE":
        raw_pid = str(clean.get("product_id") or "").strip()
        if not raw_pid:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Đề xuất đổi giá bán cục bộ cần chọn sản phẩm áp dụng.",
            )
        raw_price = clean.get("proposed_selling_price")
        if raw_price is None or str(raw_price).strip() == "":
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Vui lòng nhập mức giá bán đề xuất (VND).",
            )
        try:
            proposed_price = Decimal(str(raw_price).strip()).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
        except InvalidOperation:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Mức giá bán đề xuất không hợp lệ.",
            ) from None
        if proposed_price < 0:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Mức giá bán đề xuất không được âm.",
            )

        prod = resolve_product_by_identifier(
            session,
            source_namespace=source_namespace,
            product_ref=raw_pid,
        )
        eff_from_raw = str(clean.get("effective_from") or vietnam_today().isoformat()).strip()
        eff_to_raw = str(clean.get("effective_to") or "").strip() or None
        try:
            eff_from = date.fromisoformat(eff_from_raw)
            eff_to = date.fromisoformat(eff_to_raw) if eff_to_raw else None
        except ValueError:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Ngày hiệu lực của đề xuất giá bán không đúng định dạng YYYY-MM-DD.",
            ) from None
        if eff_to is not None and eff_to < eff_from:
            raise AppServiceError(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                error_code="VALIDATION_ERROR",
                message="Ngày kết thúc hiệu lực phải lớn hơn hoặc bằng ngày bắt đầu.",
            )

        cur_prof = compute_product_profitability(prod.selling_price, prod.cost_price)
        new_prof = compute_product_profitability(proposed_price, prod.cost_price)
        margin_delta: float | None = None
        if cur_prof.gross_margin_pct is not None and new_prof.gross_margin_pct is not None:
            margin_delta = float(
                (new_prof.gross_margin_pct - cur_prof.gross_margin_pct).quantize(
                    Decimal("0.01"),
                    rounding=ROUND_HALF_UP,
                )
            )
        enriched = {
            "product_id": prod.public_id,
            "external_product_id": prod.external_product_id,
            "product_name": prod.product_name,
            "current_selling_price": format_decimal_amount(prod.selling_price),
            "catalog_cost_price": format_decimal_amount(prod.cost_price),
            "proposed_selling_price": format_decimal_amount(proposed_price),
            "current_margin_pct": (
                float(cur_prof.gross_margin_pct)
                if cur_prof.gross_margin_pct is not None
                else None
            ),
            "proposed_margin_pct": (
                float(new_prof.gross_margin_pct)
                if new_prof.gross_margin_pct is not None
                else None
            ),
            "proposed_unit_profit": format_signed_decimal_amount(new_prof.unit_profit),
            "margin_delta_pct": margin_delta,
            "is_below_cost": new_prof.margin_band == "LOSS",
            "effective_from": eff_from.isoformat(),
            "effective_to": eff_to.isoformat() if eff_to else None,
        }
        return enriched, _quantize_vnd(proposed_price)

    if request_type in (
        "REPLENISHMENT_REQUEST",
        "STOCK_TRANSFER_REQUEST",
        "EXPIRY_DAMAGE_HANDLING",
    ):
        qty_raw = clean.get("requested_quantity")
        if qty_raw is not None and str(qty_raw).strip() != "":
            try:
                qty_int = int(qty_raw)
            except (TypeError, ValueError):
                raise AppServiceError(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    error_code="VALIDATION_ERROR",
                    message="Số lượng đề xuất phải là số nguyên dương.",
                ) from None
            if qty_int <= 0 or qty_int > 1_000_000:
                raise AppServiceError(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    error_code="VALIDATION_ERROR",
                    message="Số lượng đề xuất phải từ 1 đến 1.000.000.",
                )
            clean["requested_quantity"] = qty_int
        return clean, None

    return clean, None


def list_branch_requests(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    status_filter: BranchRequestStatus | None = None,
    request_type: BranchRequestType | None = None,
    limit: int = 50,
) -> BranchOperationalRequestListResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()

    if location_id and location_id.strip():
        assert_location_id_permitted(scope, location_id.strip())

    loc_stmt = select(OrgLocation).where(OrgLocation.source_namespace == ns)
    if scope.enforced and not scope.has_all_access:
        loc_stmt = loc_stmt.where(OrgLocation.id.in_(scope.allowed_location_ids))
    locs = list(session.scalars(loc_stmt))
    locs_by_id = {loc.id: loc for loc in locs}

    scope_conditions = [BranchOperationalRequest.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        scope_conditions.append(
            BranchOperationalRequest.location_id.in_(scope.allowed_location_ids)
        )
    if location_id and location_id.strip():
        target = next((loc for loc in locs if loc.public_id == location_id.strip()), None)
        if target is None:
            raise OrgResourceNotFoundError("Không tìm thấy chi nhánh yêu cầu.")
        scope_conditions.append(BranchOperationalRequest.location_id == target.id)

    counts_rows = session.execute(
        select(BranchOperationalRequest.status, func.count(BranchOperationalRequest.id))
        .where(*scope_conditions)
        .group_by(BranchOperationalRequest.status)
    ).all()
    counts_by_status = {str(st): int(cnt or 0) for st, cnt in counts_rows}

    query_conditions = list(scope_conditions)
    if status_filter is not None:
        query_conditions.append(BranchOperationalRequest.status == status_filter)
    if request_type is not None:
        query_conditions.append(BranchOperationalRequest.request_type == request_type)

    rows = list(
        session.scalars(
            select(BranchOperationalRequest)
            .where(*query_conditions)
            .order_by(BranchOperationalRequest.created_at.desc(), BranchOperationalRequest.id.desc())
            .limit(limit)
        )
    )
    total = int(
        session.scalar(select(func.count(BranchOperationalRequest.id)).where(*query_conditions))
        or 0
    )

    user_ids: set[int] = set()
    for r in rows:
        for uid in (
            r.requested_by_user_id,
            r.decided_by_user_id,
            r.assigned_to_user_id,
            r.executed_by_user_id,
        ):
            if uid:
                user_ids.add(uid)
    users_by_id = _load_users_by_id(session, user_ids)

    items = [
        _request_to_item(r, location=locs_by_id[r.location_id], users_by_id=users_by_id)
        for r in rows
        if r.location_id in locs_by_id
    ]
    return BranchOperationalRequestListResponse(
        items=items,
        total=total,
        pending_count=counts_by_status.get("PENDING_APPROVAL", 0),
        approved_count=counts_by_status.get("APPROVED", 0),
        rejected_count=counts_by_status.get("REJECTED", 0),
    )


def create_branch_request(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateBranchRequestPayload,
) -> BranchOperationalRequestItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    loc = _resolve_active_branch(
        session,
        source_namespace=ns,
        scope=scope,
        location_public_id=payload.location_id,
    )

    if payload.idempotency_key:
        existing_idem = session.scalar(
            select(BranchOperationalRequest).where(
                BranchOperationalRequest.source_namespace == ns,
                BranchOperationalRequest.idempotency_key == payload.idempotency_key,
            )
        )
        if existing_idem is not None:
            existing_loc = session.get(OrgLocation, existing_idem.location_id) or loc
            users = _load_users_by_id(
                session,
                {
                    uid
                    for uid in (existing_idem.requested_by_user_id, existing_idem.decided_by_user_id)
                    if uid
                },
            )
            return _request_to_item(existing_idem, location=existing_loc, users_by_id=users)

    enriched_payload, derived_value = _validate_and_enrich_request_payload(
        session,
        source_namespace=ns,
        request_type=payload.request_type,
        raw_payload=payload.payload,
    )
    est_val = (
        _quantize_vnd(payload.estimated_value_vnd)
        if payload.estimated_value_vnd is not None
        else derived_value
    )
    resolved_product_id: int | None = None
    prod_ref = payload.product_id or str(enriched_payload.get("product_id") or "").strip()
    if prod_ref:
        try:
            prod_obj = resolve_product_by_identifier(
                session,
                source_namespace=ns,
                product_ref=prod_ref,
            )
            resolved_product_id = prod_obj.id
            enriched_payload.setdefault("product_id", prod_obj.public_id)
            enriched_payload.setdefault("external_product_id", prod_obj.external_product_id)
            enriched_payload.setdefault("product_name", prod_obj.product_name)
        except Exception:
            resolved_product_id = None

    resolved_lot_id: int | None = None
    if payload.lot_id and payload.lot_id.strip():
        lot_obj = session.scalar(
            select(InventoryLot).where(
                InventoryLot.source_namespace == ns,
                InventoryLot.location_id == loc.id,
                InventoryLot.public_id == payload.lot_id.strip(),
            )
        )
        if lot_obj is not None:
            resolved_lot_id = lot_obj.id
            enriched_payload["lot_id"] = lot_obj.public_id
            enriched_payload["lot_code"] = lot_obj.lot_code

    now = _utc_now()
    row = BranchOperationalRequest(
        public_id=_gen_id("breq"),
        source_namespace=ns,
        location_id=loc.id,
        request_type=payload.request_type,
        status="PENDING_APPROVAL",
        priority_level=payload.priority_level,
        title=payload.title,
        reason_vi=payload.reason_vi,
        payload_json=json.dumps(enriched_payload, ensure_ascii=False),
        estimated_value_vnd=est_val,
        requested_by_user_id=current_user.id,
        product_id=resolved_product_id,
        lot_id=resolved_lot_id,
        assigned_to_user_id=payload.assigned_to_user_id,
        evidence_summary_json=(
            json.dumps(payload.evidence_summary, ensure_ascii=False)
            if payload.evidence_summary is not None
            else None
        ),
        attachment_ids_json=(
            json.dumps(payload.attachment_ids, ensure_ascii=False)
            if payload.attachment_ids
            else None
        ),
        source_message_id=payload.source_message_id,
        execution_status="NOT_APPLICABLE",
        idempotency_key=payload.idempotency_key,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.flush()

    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="BRANCH_REQUEST_CREATED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=loc.id,
        target_type="BRANCH_OPERATIONAL_REQUEST",
        target_id=row.public_id,
        outcome="SUCCEEDED",
        summary_vi=(
            f"{loc.location_name} gửi đề xuất: {payload.title}."
        ),
        details={
            "location_id": loc.public_id,
            "request_type": payload.request_type,
            "estimated_value_vnd": str(est_val) if est_val is not None else None,
        },
    )
    session.commit()
    session.refresh(row)
    users = _load_users_by_id(session, {current_user.id})
    return _request_to_item(row, location=loc, users_by_id=users)


def decide_branch_request(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    request_id: str,
    payload: DecideBranchRequestPayload,
) -> BranchOperationalRequestItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    row = session.scalar(
        select(BranchOperationalRequest)
        .where(
            BranchOperationalRequest.source_namespace == ns,
            BranchOperationalRequest.public_id == request_id,
        )
        .with_for_update()
    )
    if row is None:
        raise OrgResourceNotFoundError("Không tìm thấy đề xuất chi nhánh cần phê duyệt.")
    if row.status != "PENDING_APPROVAL":
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="BRANCH_REQUEST_ALREADY_DECIDED",
            message="Đề xuất này đã được xử lý trước đó.",
        )
    if row.requested_by_user_id is not None and row.requested_by_user_id == current_user.id:
        raise RolePermissionDeniedError(
            "Không được phép tự phê duyệt hoặc từ chối đề xuất do chính mình tạo."
        )

    loc = session.get(OrgLocation, row.location_id)
    if loc is None:
        raise OrgResourceNotFoundError("Không tìm thấy chi nhánh của đề xuất.")

    now = _utc_now()
    row.status = payload.decision
    row.decided_by_user_id = current_user.id
    row.decided_at = now
    row.decision_note = payload.decision_note
    row.updated_at = now

    if payload.decision == "APPROVED":
        parsed_payload = json.loads(row.payload_json) if row.payload_json else {}
        if row.request_type == "LOCAL_PRICE_CHANGE":
            prod_ref = str(parsed_payload.get("product_id") or "").strip()
            prod = resolve_product_by_identifier(
                session,
                source_namespace=ns,
                product_ref=prod_ref,
            )
            override_price = Decimal(str(parsed_payload["proposed_selling_price"])).quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP,
            )
            eff_from = date.fromisoformat(
                str(parsed_payload.get("effective_from") or vietnam_today().isoformat())
            )
            eff_to_raw = parsed_payload.get("effective_to")
            eff_to = date.fromisoformat(str(eff_to_raw)) if eff_to_raw else None

            # Deactivate prior active override for same (ns, loc, product) before creating new active one
            session.execute(
                update(BranchPriceOverride)
                .where(
                    BranchPriceOverride.source_namespace == ns,
                    BranchPriceOverride.location_id == loc.id,
                    BranchPriceOverride.product_id == prod.id,
                    BranchPriceOverride.is_active.is_(True),
                )
                .values(is_active=False, updated_at=now)
            )
            override = BranchPriceOverride(
                public_id=_gen_id("bpo"),
                source_namespace=ns,
                location_id=loc.id,
                product_id=prod.id,
                override_selling_price=override_price,
                effective_from=eff_from,
                effective_to=eff_to,
                approved_request_id=row.id,
                approved_by_user_id=current_user.id,
                is_active=True,
                created_at=now,
                updated_at=now,
            )
            session.add(override)
            session.flush()
            row.linked_artifact_type = "BRANCH_PRICE_OVERRIDE"
            row.linked_artifact_id = override.public_id
            row.execution_status = "COMPLETED"
            row.executed_by_user_id = current_user.id
            row.executed_at = now
        else:
            # STRICT SEPARATION: Approval NEVER mutates stock directly; requires operational execution doc!
            row.linked_artifact_type = "OPERATIONAL_APPROVAL_RECORD"
            row.linked_artifact_id = _gen_id("apr")
            row.execution_status = "PENDING_EXECUTION"
    else:
        row.execution_status = "NOT_APPLICABLE"

    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="BRANCH_REQUEST_DECIDED",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=loc.id,
        target_type="BRANCH_OPERATIONAL_REQUEST",
        target_id=row.public_id,
        outcome="SUCCEEDED",
        summary_vi=(
            f"{'Duyệt' if payload.decision == 'APPROVED' else 'Từ chối'} đề xuất của {loc.location_name}: {row.title}."
        ),
        details={
            "decision": payload.decision,
            "decision_note": payload.decision_note,
            "linked_artifact_type": row.linked_artifact_type,
            "linked_artifact_id": row.linked_artifact_id,
            "execution_status": row.execution_status,
        },
    )
    if payload.decision == "APPROVED":
        issue_for_branch_request(session, ns=ns, actor=current_user, request=row)
    session.commit()
    notify_messaging_subscribers()
    session.refresh(row)

    # Strictly post-commit work-thread notification (never fires on rollback)
    emit_work_event_system_message_post_commit(
        settings=settings,
        source_namespace=ns,
        work_entity_type="BRANCH_REQUEST",
        work_entity_id=row.public_id,
        summary_vi=(
            f"{current_user.display_name} đã "
            f"{'phê duyệt' if payload.decision == 'APPROVED' else 'từ chối'} đề xuất \"{row.title}\" ({loc.location_name})"
            + (
                " — cần thực hiện chứng từ kho/mua hàng và cập nhật hoàn tất."
                if payload.decision == "APPROVED" and row.execution_status == "PENDING_EXECUTION"
                else ""
            )
            + (f" Ghi chú: {payload.decision_note}" if payload.decision_note else "")
        ),
        actor_user_id=current_user.id,
        dedupe_key=f"req_dec_{row.public_id}_{payload.decision}",
    )

    users = _load_users_by_id(
        session,
        {
            uid
            for uid in (
                row.requested_by_user_id,
                row.decided_by_user_id,
                row.assigned_to_user_id,
                row.executed_by_user_id,
            )
            if uid
        },
    )
    return _request_to_item(row, location=loc, users_by_id=users)


_EXECUTION_VI = {
    "IN_PROGRESS": "Bắt đầu thực hiện",
    "COMPLETED": "Đã làm xong",
    "VERIFIED_OUTCOME": "Đã đối chiếu kết quả",
}


def update_branch_request_execution(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    request_id: str,
    payload: UpdateBranchRequestExecutionPayload,
) -> BranchOperationalRequestItem:
    """Record operational execution/completion separately from approval (never mutates stock automatically)."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    row = session.scalar(
        select(BranchOperationalRequest)
        .where(
            BranchOperationalRequest.source_namespace == ns,
            BranchOperationalRequest.public_id == request_id,
        )
        .with_for_update()
    )
    if row is None:
        raise OrgResourceNotFoundError("Không tìm thấy đề xuất cần cập nhật tiến độ thực hiện.")
    if scope.enforced and not scope.has_all_access and row.location_id not in scope.allowed_location_ids:
        raise LocationAccessDeniedError("Bạn không có quyền cập nhật đề xuất ngoài phạm vi cửa hàng của mình.")
    if row.status != "APPROVED":
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="BRANCH_REQUEST_NOT_APPROVED",
            message="Chỉ có thể cập nhật tiến độ thực hiện sau khi đề xuất đã được phê duyệt.",
        )

    allowed_transitions: dict[str, set[str]] = {
        "PENDING_EXECUTION": {"IN_PROGRESS", "COMPLETED"},
        "IN_PROGRESS": {"COMPLETED"},
        "COMPLETED": {"VERIFIED_OUTCOME"},
    }
    if payload.execution_status not in allowed_transitions.get(row.execution_status, set()):
        raise AppServiceError(
            status_code=status.HTTP_409_CONFLICT,
            error_code="INVALID_EXECUTION_TRANSITION",
            message=f"Không thể chuyển trạng thái thực hiện từ {row.execution_status} sang {payload.execution_status}.",
        )
    if payload.execution_status == "VERIFIED_OUTCOME" and "branch_requests:approve" not in current_user.permissions:
        raise RolePermissionDeniedError("Chỉ cấp điều phối mới có quyền đối chiếu hoàn tất cuối cùng.")

    loc = session.get(OrgLocation, row.location_id)
    if loc is None:
        raise OrgResourceNotFoundError("Không tìm thấy chi nhánh của đề xuất.")

    now = _utc_now()
    row.execution_status = payload.execution_status
    row.execution_note = payload.execution_note or row.execution_note
    if payload.execution_doc_ref and payload.execution_doc_ref.strip():
        row.execution_doc_ref = payload.execution_doc_ref.strip()
    row.executed_by_user_id = current_user.id
    row.executed_at = now
    row.updated_at = now

    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="BRANCH_REQUEST_EXECUTION_UPDATED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=loc.id,
        target_type="BRANCH_OPERATIONAL_REQUEST",
        target_id=row.public_id,
        outcome="SUCCEEDED",
        summary_vi=f"{_EXECUTION_VI[payload.execution_status]} đề xuất của {loc.location_name}: {row.title}.",
        details={
            "execution_status": payload.execution_status,
            "execution_doc_ref": row.execution_doc_ref,
        },
    )
    session.commit()
    session.refresh(row)

    emit_work_event_system_message_post_commit(
        settings=settings,
        source_namespace=ns,
        work_entity_type="BRANCH_REQUEST",
        work_entity_id=row.public_id,
        summary_vi=(
            f"{current_user.display_name} cập nhật đề xuất \"{row.title}\": {_EXECUTION_VI[payload.execution_status].lower()}"
            + (f" (Chứng từ: {row.execution_doc_ref})" if row.execution_doc_ref else "")
            + "."
        ),
        actor_user_id=current_user.id,
        dedupe_key=f"req_exec_{row.public_id}_{payload.execution_status}",
    )

    users = _load_users_by_id(
        session,
        {
            uid
            for uid in (
                row.requested_by_user_id,
                row.decided_by_user_id,
                row.assigned_to_user_id,
                row.executed_by_user_id,
            )
            if uid
        },
    )
    return _request_to_item(row, location=loc, users_by_id=users)


# ---------------------------------------------------------------------------
# Own-Branch Staff Management (exclusively for branch_manager)
# ---------------------------------------------------------------------------


def _low_stock_by_location(session: Session, source_namespace: str, location_ids: list[int]) -> Counter[int]:
    """Products per branch that are sold out or at their reorder level, counted like the stock screen does."""
    lots = lot_stock_map(session, source_namespace=source_namespace, location_ids=location_ids)
    found: Counter[int] = Counter()
    for loc, product, on_hand, reserved, reorder_level in session.execute(
        select(
            StockBalance.location_id,
            StockBalance.product_id,
            StockBalance.on_hand_quantity,
            StockBalance.reserved_quantity,
            StockBalance.reorder_level,
        ).where(StockBalance.source_namespace == source_namespace, StockBalance.location_id.in_(location_ids))
    ):
        found[loc] += lots.get((loc, product), LotStock()).sellable(on_hand, reserved) <= (reorder_level or 0)
    return found


def _resolve_branch_manager_scope(
    session: Session,
    *,
    source_namespace: str,
    current_user: AuthUserPublic,
) -> tuple[UserLocationScope, list[OrgLocation]]:
    if current_user.role != "branch_manager":
        raise RolePermissionDeniedError(
            "Chức năng quản lý nhân viên chi nhánh chỉ dành cho Quản lý chi nhánh."
        )
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if not scope.allowed_location_ids:
        raise LocationAccessDeniedError(
            "Tài khoản Quản lý chi nhánh chưa được phân công chi nhánh hoạt động."
        )
    locs = list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.id.in_(scope.allowed_location_ids),
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.status == "ACTIVE",
            )
            .order_by(OrgLocation.location_name.asc(), OrgLocation.id.asc())
        )
    )
    if not locs:
        raise LocationAccessDeniedError(
            "Không có chi nhánh đang hoạt động nào trong phạm vi quản lý của bạn."
        )
    return scope, locs


def list_branch_staff(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> BranchStaffListResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope, allowed_locs = _resolve_branch_manager_scope(
        session,
        source_namespace=ns,
        current_user=current_user,
    )
    allowed_ids = {loc.id for loc in allowed_locs}
    now = _utc_now()

    candidate_users = list(
        session.scalars(
            select(AuthUser)
            .join(UserLocationMembership, UserLocationMembership.user_id == AuthUser.id)
            .where(
                AuthUser.role == "branch_staff",
                UserLocationMembership.source_namespace == ns,
                UserLocationMembership.is_active.is_(True),
                UserLocationMembership.location_id.in_(allowed_ids),
            )
            .distinct()
            .order_by(AuthUser.id.asc())
        )
    )
    user_ids = [u.id for u in candidate_users]
    counts_map = _count_active_sessions_map(session, user_ids=user_ids, now=now)
    assigned_map = load_assigned_locations_map(session, user_ids=user_ids, source_namespace=ns)

    items = [
        _to_user_summary(
            u,
            active_sessions_count=counts_map.get(u.id, 0),
            assigned_locations=assigned_map.get(u.id, []),
        )
        for u in candidate_users
    ]
    return BranchStaffListResponse(
        items=items,
        total=len(items),
        allowed_locations=[
            AssignedLocationSummary(
                location_id=loc.public_id,
                location_code=loc.location_code,
                location_name=loc.location_name,
                location_type=loc.location_type,
            )
            for loc in allowed_locs
        ],
    )


def create_branch_staff(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateBranchStaffRequest,
) -> AuthUserSummary:
    if payload.role != "branch_staff":
        raise RolePermissionDeniedError(
            "Quản lý chi nhánh chỉ được phép tạo tài khoản Nhân viên chi nhánh (branch_staff)."
        )
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope, _ = _resolve_branch_manager_scope(
        session,
        source_namespace=ns,
        current_user=current_user,
    )
    loc = _resolve_active_branch(
        session,
        source_namespace=ns,
        scope=scope,
        location_public_id=payload.location_id,
    )
    now = _utc_now()
    new_user = AuthUser(
        username=payload.username,
        display_name=payload.display_name,
        password_hash=hash_password(payload.temporary_password),
        is_active=True,
        is_admin=False,
        role="branch_staff",
        location_access_mode="SCOPED",
        must_change_password=True,
        created_at=now,
        updated_at=now,
    )
    session.add(new_user)
    try:
        session.flush()
        session.add(
            UserLocationMembership(
                user_id=new_user.id,
                location_id=loc.id,
                source_namespace=ns,
                is_active=True,
                granted_by_user_id=current_user.id,
            )
        )
        record_central_audit_event_safe(
            session,
            source_namespace=ns,
            event_domain="ACCESS_CONTROL",
            event_action="BRANCH_STAFF_CREATED",
            severity="WARNING",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            location_id=loc.id,
            target_type="AUTH_USER",
            target_id=new_user.username,
            outcome="SUCCEEDED",
            summary_vi=(
                f"Quản lý chi nhánh {loc.location_name} tạo tài khoản nhân viên {new_user.username}."
            ),
            details={"location_id": loc.public_id, "role": "branch_staff"},
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        raise UsernameAlreadyExistsError() from None
    session.refresh(new_user)
    return _to_user_summary(
        new_user,
        active_sessions_count=0,
        assigned_locations=[
            AssignedLocationSummary(
                location_id=loc.public_id,
                location_code=loc.location_code,
                location_name=loc.location_name,
                location_type=loc.location_type,
            )
        ],
    )


def update_branch_staff(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    target_user_id: int,
    payload: UpdateBranchStaffRequest,
) -> AuthUserSummary:
    if payload.role is not None and payload.role != "branch_staff":
        raise RolePermissionDeniedError(
            "Quản lý chi nhánh không được nâng hoặc thay đổi vai trò vượt ngoài Nhân viên chi nhánh."
        )
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope, allowed_locs = _resolve_branch_manager_scope(
        session,
        source_namespace=ns,
        current_user=current_user,
    )
    allowed_ids = {loc.id for loc in allowed_locs}

    target_user = session.scalar(
        select(AuthUser).where(AuthUser.id == target_user_id).with_for_update()
    )
    if target_user is None:
        raise UserNotFoundError()
    if target_user.role != "branch_staff":
        raise RolePermissionDeniedError(
            "Bạn chỉ được phép quản lý tài khoản có vai trò Nhân viên chi nhánh thuộc chi nhánh của mình."
        )

    staff_loc_ids = set(
        session.scalars(
            select(UserLocationMembership.location_id).where(
                UserLocationMembership.user_id == target_user.id,
                UserLocationMembership.source_namespace == ns,
                UserLocationMembership.is_active.is_(True),
            )
        )
    )
    if not staff_loc_ids or not staff_loc_ids.issubset(allowed_ids):
        raise LocationAccessDeniedError(
            "Tài khoản nhân viên này không thuộc phạm vi chi nhánh do bạn quản lý."
        )

    new_loc: OrgLocation | None = None
    if payload.location_id is not None and payload.location_id.strip():
        new_loc = _resolve_active_branch(
            session,
            source_namespace=ns,
            scope=scope,
            location_public_id=payload.location_id,
        )

    now = _utc_now()
    if payload.display_name is not None:
        target_user.display_name = payload.display_name
    was_active = bool(target_user.is_active)
    if payload.is_active is not None:
        target_user.is_active = payload.is_active
    target_user.updated_at = now

    loc_changed = False
    if new_loc is not None and staff_loc_ids != {new_loc.id}:
        loc_changed = True
        session.execute(
            delete(UserLocationMembership).where(
                UserLocationMembership.user_id == target_user.id,
                UserLocationMembership.source_namespace == ns,
            )
        )
        session.add(
            UserLocationMembership(
                user_id=target_user.id,
                location_id=new_loc.id,
                source_namespace=ns,
                is_active=True,
                granted_by_user_id=current_user.id,
            )
        )

    if payload.revoke_sessions or (was_active and not target_user.is_active) or loc_changed:
        session.execute(
            update(AuthSession)
            .where(AuthSession.user_id == target_user.id, AuthSession.revoked_at.is_(None))
            .values(revoked_at=now)
        )

    record_central_audit_event_safe(
        session,
        source_namespace=ns,
        event_domain="ACCESS_CONTROL",
        event_action="BRANCH_STAFF_UPDATED",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=new_loc.id if new_loc else next(iter(staff_loc_ids)),
        target_type="AUTH_USER",
        target_id=target_user.username,
        outcome="SUCCEEDED",
        summary_vi=f"Quản lý chi nhánh cập nhật nhân viên {target_user.username} (hoạt động={target_user.is_active}).",
        details={
            "is_active": target_user.is_active,
            "revoke_sessions": payload.revoke_sessions or loc_changed or not target_user.is_active,
        },
    )
    session.commit()
    session.refresh(target_user)
    counts_map = _count_active_sessions_map(session, user_ids=[target_user.id], now=now)
    assigned_after = load_assigned_locations_map(
        session,
        user_ids=[target_user.id],
        source_namespace=ns,
    ).get(target_user.id, [])
    return _to_user_summary(
        target_user,
        active_sessions_count=counts_map.get(target_user.id, 0),
        assigned_locations=assigned_after,
    )


# ---------------------------------------------------------------------------
# Unified Store Manager & Coordinator Operational Summary
# ---------------------------------------------------------------------------


def get_branch_manager_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
) -> BranchManagerWorkspaceResponse:
    """
    Lightweight operational summary for Dashboard (Store Manager, Store Staff, and Owner Store-Attention).
    Never falls back to chain-wide data when a scoped user has zero assigned stores.
    """
    from datetime import timedelta

    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=ns,
    )
    now = _utc_now()
    today = vietnam_today()
    is_scoped = bool(scope.enforced and not scope.has_all_access)

    # Find primary active coordinator so Store Manager has 1-click "Nhắn chủ doanh nghiệp"
    coord = session.scalar(
        select(AuthUser)
        .where(AuthUser.is_active.is_(True), AuthUser.role == "admin", AuthUser.id != current_user.id)
        .order_by(AuthUser.id.asc())
    )

    if is_scoped and not scope.allowed_location_ids:
        return BranchManagerWorkspaceResponse(
            as_of_date=today,
            generated_at=now,
            is_scoped_mode=True,
            has_assigned_locations=False,
            coordinator_user_id=coord.id if coord else None,
            coordinator_display_name=coord.display_name if coord else None,
        )

    loc_stmt = select(OrgLocation).where(
        OrgLocation.source_namespace == ns,
        OrgLocation.is_system_unknown.is_(False),
        OrgLocation.status == "ACTIVE",
    )
    if is_scoped:
        loc_stmt = loc_stmt.where(OrgLocation.id.in_(scope.allowed_location_ids))
    locs = list(session.scalars(loc_stmt.order_by(OrgLocation.location_name.asc(), OrgLocation.id.asc())))
    locs_by_id = {l.id: l for l in locs}

    assigned_summaries = [
        AssignedLocationSummary(
            location_id=l.public_id,
            location_code=l.location_code,
            location_name=l.location_name,
            location_type=l.location_type,
        )
        for l in locs
    ]

    active_loc: OrgLocation | None = None
    if location_id and location_id.strip():
        assert_location_id_permitted(scope, location_id.strip())
        active_loc = next((l for l in locs if l.public_id == location_id.strip()), None)
    elif is_scoped and locs:
        active_loc = locs[0]

    target_loc_ids = [active_loc.id] if active_loc is not None else [l.id for l in locs]
    target_loc_pub_ids = [active_loc.public_id] if active_loc is not None else [l.public_id for l in locs]

    # Unread messages & unacknowledged announcements for current_user
    unread_msgs = 0
    unacked_ann = 0
    my_parts = list(
        session.execute(
            select(MsgParticipant, MsgConversation)
            .join(MsgConversation, MsgConversation.id == MsgParticipant.conversation_id)
            .where(
                MsgConversation.source_namespace == ns,
                MsgConversation.is_archived.is_(False),
                MsgParticipant.user_id == current_user.id,
                MsgParticipant.is_active.is_(True),
            )
        ).all()
    )
    for part, conv in my_parts:
        floor = max(int(part.visible_from_seq), int(part.last_read_seq))
        unread_msgs += max(0, int(conv.last_seq) - floor)
        if (
            conv.conversation_type == "ANNOUNCEMENT"
            and part.member_role == "READ_ONLY"
            and int(conv.last_seq) > 0
            and int(part.announcement_ack_seq) < int(conv.last_seq)
        ):
            unacked_ann += 1

    # Daily closing status for today (active store) + flagged closings
    today_closings_map = {
        r.location_id: r
        for r in session.scalars(
            select(BranchDailyClosing).where(
                BranchDailyClosing.source_namespace == ns,
                BranchDailyClosing.closing_date == today,
                BranchDailyClosing.location_id.in_(target_loc_ids or [-1]),
            )
        )
    }
    flagged_closings = list(
        session.scalars(
            select(BranchDailyClosing)
            .where(
                BranchDailyClosing.source_namespace == ns,
                BranchDailyClosing.location_id.in_(target_loc_ids or [-1]),
                BranchDailyClosing.status == "DISCREPANCY_FLAGGED",
            )
            .order_by(BranchDailyClosing.closing_date.desc())
            .limit(10)
        )
    )

    today_closing_item: BranchTodayClosingStatusItem | None = None
    if active_loc is not None:
        tc_row = today_closings_map.get(active_loc.id)
        if tc_row is not None:
            today_closing_item = BranchTodayClosingStatusItem(
                location_id=active_loc.public_id,
                location_code=active_loc.location_code,
                location_name=active_loc.location_name,
                closing_date=today,
                closing_id=tc_row.public_id,
                status=tc_row.status,  # type: ignore[arg-type]
                system_net_revenue_vnd=_fmt_vnd_str(Decimal(tc_row.system_net_revenue_vnd)),
                variance_vnd=_fmt_vnd_str(Decimal(tc_row.variance_vnd)),
            )
        else:
            sys_m = _compute_daily_system_metrics(
                session,
                source_namespace=ns,
                location=active_loc,
                closing_date=today,
            )
            today_closing_item = BranchTodayClosingStatusItem(
                location_id=active_loc.public_id,
                location_code=active_loc.location_code,
                location_name=active_loc.location_name,
                closing_date=today,
                closing_id=None,
                status="NOT_SUBMITTED",
                system_net_revenue_vnd=_fmt_vnd_str(sys_m.net_revenue_vnd),
                variance_vnd=None,
            )

    # Operational requests (if user has create/approve permission)
    can_view_reqs = (
        "branch_requests:create" in current_user.permissions
        or "branch_requests:approve" in current_user.permissions
    )
    pending_reqs: list[BranchOperationalRequestItem] = []
    recent_decided_reqs: list[BranchOperationalRequestItem] = []
    pending_exec_rows: list[BranchOperationalRequest] = []
    if can_view_reqs and target_loc_ids:
        req_rows = list(
            session.scalars(
                select(BranchOperationalRequest)
                .where(
                    BranchOperationalRequest.source_namespace == ns,
                    BranchOperationalRequest.location_id.in_(target_loc_ids),
                )
                .order_by(BranchOperationalRequest.updated_at.desc(), BranchOperationalRequest.id.desc())
                .limit(30)
            )
        )
        req_uids = {
            uid
            for r in req_rows
            for uid in (r.requested_by_user_id, r.decided_by_user_id, r.assigned_to_user_id, r.executed_by_user_id)
            if uid
        }
        req_users = _load_users_by_id(session, req_uids)
        for r in req_rows:
            if r.location_id not in locs_by_id:
                continue
            item = _request_to_item(r, location=locs_by_id[r.location_id], users_by_id=req_users)
            if r.status == "PENDING_APPROVAL" and len(pending_reqs) < 8:
                pending_reqs.append(item)
            elif r.status in ("APPROVED", "REJECTED") and len(recent_decided_reqs) < 8:
                recent_decided_reqs.append(item)
            if r.status == "APPROVED" and r.execution_status in ("PENDING_EXECUTION", "IN_PROGRESS"):
                pending_exec_rows.append(r)

    # Open AlertOperationalTask items scoped to store / user
    open_tasks: list[AlertOperationalTask] = []
    if "alerts:view" in current_user.permissions:
        t_conds = [
            AlertOperationalTask.source_namespace == ns,
            AlertOperationalTask.status.in_(("OPEN", "IN_PROGRESS")),
        ]
        if target_loc_pub_ids and is_scoped:
            t_conds.append(
                or_(
                    AlertOperationalTask.location_public_id.in_(target_loc_pub_ids),
                    AlertOperationalTask.assignee_user_id == current_user.id,
                )
            )
        elif active_loc is not None:
            t_conds.append(AlertOperationalTask.location_public_id == active_loc.public_id)
        open_tasks = list(
            session.scalars(
                select(AlertOperationalTask)
                .where(*t_conds)
                .order_by(AlertOperationalTask.due_date.asc().nullslast(), AlertOperationalTask.created_at.desc())
                .limit(15)
            )
        )

    # Inventory low stock & expiry counts (honest as-of today, separate from revenue period!)
    low_stock_cnt = 0
    expired_lots_cnt = 0
    near14_lots_cnt = 0
    untracked_units = 0
    if "inventory:view" in current_user.permissions and target_loc_ids:
        low_stock_cnt = sum(_low_stock_by_location(session, ns, target_loc_ids).values())
        total_on_hand = int(
            session.scalar(
                select(func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
                    StockBalance.source_namespace == ns,
                    StockBalance.location_id.in_(target_loc_ids),
                )
            )
            or 0
        )

        lot_rows = list(
            session.scalars(
                select(InventoryLot).where(
                    InventoryLot.source_namespace == ns,
                    InventoryLot.location_id.in_(target_loc_ids),
                    InventoryLot.remaining_quantity > 0,
                    InventoryLot.status.in_(("ACTIVE", "QUARANTINED")),
                )
            )
        )
        tracked_units = 0
        d14 = today + timedelta(days=14)
        for lt in lot_rows:
            tracked_units += int(lt.remaining_quantity)
            if lt.expiry_date is not None:
                if lt.expiry_date < today:
                    expired_lots_cnt += 1
                elif lt.expiry_date <= d14:
                    near14_lots_cnt += 1
        untracked_units = max(0, total_on_hand - tracked_units)

    # Unified, de-duplicated "Việc cần làm hôm nay" queue
    actions: list[ManagerActionQueueItem] = []
    if active_loc is not None and "branch_closing:submit" in current_user.permissions:
        if today_closing_item and today_closing_item.status in ("NOT_SUBMITTED", "DRAFT"):
            actions.append(
                ManagerActionQueueItem(
                    item_id=f"cls_today_{active_loc.public_id}",
                    category="CLOSING_MISSING",
                    severity="HIGH",
                    title="Chưa gửi chốt sổ cuối ngày hôm nay",
                    detail_vi=f"{active_loc.location_name} cần đối chiếu doanh thu ngày {today.strftime('%d/%m/%Y')} và gửi chốt sổ.",
                    location_name=active_loc.location_name,
                    due_label_vi="Cuối ngày hôm nay",
                    status_label_vi="Chưa gửi" if today_closing_item.status == "NOT_SUBMITTED" else "Bản nháp",
                    target_href=f"/ops?tab=closings&closing_date={today.isoformat()}",
                )
            )
    for fc in flagged_closings[:3]:
        floc = locs_by_id.get(fc.location_id)
        actions.append(
            ManagerActionQueueItem(
                item_id=f"cls_flag_{fc.public_id}",
                category="CLOSING_DISCREPANCY",
                severity="CRITICAL",
                title=f"Chốt sổ ngày {fc.closing_date.strftime('%d/%m/%Y')} cần giải trình",
                detail_vi=fc.review_note or "Cấp điều phối đã gắn cờ chênh lệch cần cập nhật giải trình.",
                location_name=floc.location_name if floc else None,
                due_label_vi="Ưu tiên xử lý ngay",
                status_label_vi="Cần giải trình",
                target_href=f"/ops?tab=closings&closing_date={fc.closing_date.isoformat()}",
            )
        )
    for pr in pending_reqs[:3]:
        actions.append(
            ManagerActionQueueItem(
                item_id=f"req_pend_{pr.request_id}",
                category="REQUEST_PENDING",
                severity="HIGH" if pr.priority_level in ("HIGH", "URGENT") else "MEDIUM",
                title=pr.title,
                detail_vi=f"{pr.location_name} · Đang chờ phê duyệt.",
                location_name=pr.location_name,
                status_label_vi="Chờ duyệt",
                target_href=f"/ops?tab=requests&request_id={pr.request_id}",
            )
        )
    for er in pending_exec_rows[:3]:
        eloc = locs_by_id.get(er.location_id)
        actions.append(
            ManagerActionQueueItem(
                item_id=f"req_exec_{er.public_id}",
                category="REQUEST_EXECUTION",
                severity="MEDIUM",
                title=f"Thực hiện đề xuất đã duyệt: {er.title}",
                detail_vi="Đề xuất đã được duyệt, cần hoàn tất chứng từ nhập/điều chuyển kho và cập nhật kết quả.",
                location_name=eloc.location_name if eloc else None,
                status_label_vi="Chờ thực hiện" if er.execution_status == "PENDING_EXECUTION" else "Đang thực hiện",
                target_href=f"/ops?tab=requests&request_id={er.public_id}",
            )
        )
    if expired_lots_cnt > 0 or near14_lots_cnt > 0:
        actions.append(
            ManagerActionQueueItem(
                item_id="inv_expiry_summary",
                category="EXPIRY_ALERT",
                severity="CRITICAL" if expired_lots_cnt > 0 else "HIGH",
                title=f"Kiểm tra hạn dùng ({expired_lots_cnt} lô quá hạn, {near14_lots_cnt} lô cận hạn ≤14 ngày)",
                detail_vi="Rà soát lô hàng cận/quá hạn tại cửa hàng và lập đề xuất xử lý nếu cần.",
                location_name=active_loc.location_name if active_loc else None,
                status_label_vi="Cảnh báo hạn dùng",
                target_href=(
                    f"/advisor?advisor_tab=inventory&location_id={active_loc.public_id}"
                    if active_loc
                    else "/advisor?advisor_tab=inventory"
                ),
            )
        )
    if low_stock_cnt > 0:
        actions.append(
            ManagerActionQueueItem(
                item_id="inv_low_stock_summary",
                category="LOW_STOCK",
                severity="HIGH",
                title=f"{low_stock_cnt} mặt hàng sắp thiếu hoặc hết tồn",
                detail_vi="Mở danh sách tồn kho để kiểm tra và gửi đề xuất nhập thêm.",
                location_name=active_loc.location_name if active_loc else None,
                status_label_vi="Cần bổ sung",
                target_href=(
                    f"/advisor?advisor_tab=inventory&location_id={active_loc.public_id}"
                    if active_loc
                    else "/advisor?advisor_tab=inventory"
                ),
            )
        )
    for tk in open_tasks[:3]:
        actions.append(
            ManagerActionQueueItem(
                item_id=f"task_{tk.public_id}",
                category="TASK_ASSIGNED",
                severity="HIGH" if tk.priority in ("CRITICAL", "HIGH") else "MEDIUM",
                title=tk.title,
                detail_vi=(tk.description or "Công việc vận hành được giao cần cập nhật tiến độ.")[:140],
                location_name=tk.location_name,
                due_label_vi=tk.due_date.strftime("%d/%m/%Y") if tk.due_date else None,
                status_label_vi="Đang làm" if tk.status == "IN_PROGRESS" else "Chưa xử lý",
                target_href=tk.source_link_path or "/decisions",
            )
        )
    if unacked_ann > 0:
        actions.append(
            ManagerActionQueueItem(
                item_id="msg_unacked_ann",
                category="ANNOUNCEMENT_ACK",
                severity="HIGH",
                title=f"{unacked_ann} thông báo nội bộ chờ xác nhận đã đọc",
                detail_vi="Mở Trao đổi nội bộ để xem thông báo mới từ ban điều hành và bấm xác nhận.",
                status_label_vi="Chưa xác nhận",
                target_href="/messages?type=ANNOUNCEMENT",
            )
        )
    if unread_msgs > 0:
        actions.append(
            ManagerActionQueueItem(
                item_id="msg_unread_summary",
                category="UNREAD_MESSAGE",
                severity="INFO",
                title=f"{unread_msgs} tin nhắn nội bộ chưa đọc",
                detail_vi="Phản hồi trao đổi mới trong hộp thư nội bộ.",
                status_label_vi="Chưa đọc",
                target_href="/messages?unread=1",
            )
        )

    # Owner / Coordinator store attention board (compact view of which store needs help)
    store_board: list[StoreAttentionSummaryItem] = []
    if not is_scoped and locs:
        all_loc_ids = [l.id for l in locs]
        bm_rows = session.execute(
            select(UserLocationMembership.location_id, AuthUser.id, AuthUser.display_name)
            .join(AuthUser, AuthUser.id == UserLocationMembership.user_id)
            .where(
                UserLocationMembership.source_namespace == ns,
                UserLocationMembership.is_active.is_(True),
                UserLocationMembership.location_id.in_(all_loc_ids),
                AuthUser.role == "branch_manager",
                AuthUser.is_active.is_(True),
            )
        ).all()
        bm_by_loc: dict[int, tuple[int, str]] = {}
        for lid, uid, dname in bm_rows:
            bm_by_loc.setdefault(int(lid), (int(uid), str(dname)))

        pend_req_by_loc = dict(
            session.execute(
                select(BranchOperationalRequest.location_id, func.count(BranchOperationalRequest.id))
                .where(
                    BranchOperationalRequest.source_namespace == ns,
                    BranchOperationalRequest.location_id.in_(all_loc_ids),
                    BranchOperationalRequest.status == "PENDING_APPROVAL",
                )
                .group_by(BranchOperationalRequest.location_id)
            ).all()
        )
        flagged_by_loc = dict(
            session.execute(
                select(BranchDailyClosing.location_id, func.count(BranchDailyClosing.id))
                .where(
                    BranchDailyClosing.source_namespace == ns,
                    BranchDailyClosing.location_id.in_(all_loc_ids),
                    BranchDailyClosing.status == "DISCREPANCY_FLAGGED",
                )
                .group_by(BranchDailyClosing.location_id)
            ).all()
        )
        d14 = today + timedelta(days=14)
        exp_by_loc = dict(
            session.execute(
                select(InventoryLot.location_id, func.count(InventoryLot.id))
                .where(
                    InventoryLot.source_namespace == ns,
                    InventoryLot.location_id.in_(all_loc_ids),
                    InventoryLot.remaining_quantity > 0,
                    InventoryLot.expiry_date.is_not(None),
                    InventoryLot.expiry_date <= d14,
                )
                .group_by(InventoryLot.location_id)
            ).all()
        )
        low_by_loc = _low_stock_by_location(session, ns, all_loc_ids)
        for loc in locs:
            tc = today_closings_map.get(loc.id)
            bm_pair = bm_by_loc.get(loc.id)
            store_board.append(
                StoreAttentionSummaryItem(
                    location_id=loc.public_id,
                    location_code=loc.location_code,
                    location_name=loc.location_name,
                    today_closing_status=tc.status if tc else "NOT_SUBMITTED",  # type: ignore[arg-type]
                    pending_requests_count=int(pend_req_by_loc.get(loc.id, 0) or 0),
                    flagged_closings_count=int(flagged_by_loc.get(loc.id, 0) or 0),
                    open_tasks_count=sum(1 for t in open_tasks if t.location_public_id == loc.public_id),
                    low_stock_count=int(low_by_loc.get(loc.id, 0) or 0),
                    near_expiry_lots_count=int(exp_by_loc.get(loc.id, 0) or 0),
                    manager_user_id=bm_pair[0] if bm_pair else None,
                    manager_display_name=bm_pair[1] if bm_pair else None,
                )
            )

    return BranchManagerWorkspaceResponse(
        as_of_date=today,
        generated_at=now,
        is_scoped_mode=is_scoped,
        has_assigned_locations=len(assigned_summaries) > 0,
        active_location=(
            AssignedLocationSummary(
                location_id=active_loc.public_id,
                location_code=active_loc.location_code,
                location_name=active_loc.location_name,
                location_type=active_loc.location_type,
            )
            if active_loc
            else None
        ),
        assigned_locations=assigned_summaries,
        coordinator_user_id=coord.id if coord else None,
        coordinator_display_name=coord.display_name if coord else None,
        today_closing=today_closing_item,
        pending_requests=pending_reqs,
        recent_decided_requests=recent_decided_reqs,
        today_actions=actions[:12],
        unread_messages_count=unread_msgs,
        unacked_announcements_count=unacked_ann,
        open_tasks_count=len(open_tasks),
        low_stock_count=low_stock_cnt,
        expired_lots_count=expired_lots_cnt,
        near_expiry_14d_lots_count=near14_lots_cnt,
        untracked_stock_units=untracked_units,
        store_attention_board=store_board,
    )
