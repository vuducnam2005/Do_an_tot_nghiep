"""Service layer for branch daily closings, 2-level operational requests, and own-branch staff management (V5-P3)."""

from __future__ import annotations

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

from app.core.config import Settings
from app.core.errors import (
    AppServiceError,
    LocationAccessDeniedError,
    OrgResourceNotFoundError,
    RolePermissionDeniedError,
    UserNotFoundError,
    UsernameAlreadyExistsError,
)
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
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.branch_ops_models import (
    BranchDailyClosing,
    BranchOperationalRequest,
    BranchPriceOverride,
)
from app.modules.organization.branch_ops_schemas import (
    BranchDailyClosingItem,
    BranchDailyClosingListResponse,
    BranchDailyClosingPreviewRequest,
    BranchDailyClosingPreviewResponse,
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
    ReviewBranchDailyClosingRequest,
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
from app.modules.sales.models import SalesOrder, SalesOrderItem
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

    returns_val = _quantize_vnd(
        Decimal(
            session.scalar(
                select(func.coalesce(func.sum(SalesCustomerReturn.reversed_net_revenue_amount), 0)).where(
                    SalesCustomerReturn.source_namespace == source_namespace,
                    SalesCustomerReturn.location_id == location.id,
                    SalesCustomerReturn.return_date == closing_date,
                    SalesCustomerReturn.status == "POSTED",
                )
            )
            or 0
        )
    )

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

    return _DailySystemMetrics(
        orders_count=orders_count,
        gross_revenue_vnd=gross_rev,
        returns_amount_vnd=returns_val,
        net_revenue_vnd=net_rev,
        cogs_vnd=cogs_val,
        gross_profit_vnd=gross_profit,
        cost_coverage_pct=cov_pct,
    )


def _closing_to_item(
    row: BranchDailyClosing,
    *,
    location: OrgLocation,
    users_by_id: dict[int, AuthUser],
    can_view_cost: bool,
) -> BranchDailyClosingItem:
    sub_user = users_by_id.get(row.submitted_by_user_id) if row.submitted_by_user_id else None
    rev_user = users_by_id.get(row.reviewed_by_user_id) if row.reviewed_by_user_id else None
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
    for row in rows:
        if row.submitted_by_user_id:
            user_ids.add(row.submitted_by_user_id)
        if row.reviewed_by_user_id:
            user_ids.add(row.reviewed_by_user_id)
    users_by_id = _load_users_by_id(session, user_ids)
    can_view_cost = user_can_view_cost(current_user)

    items = [
        _closing_to_item(
            row,
            location=locs_by_id[row.location_id],
            users_by_id=users_by_id,
            can_view_cost=can_view_cost,
        )
        for row in rows
        if row.location_id in locs_by_id
    ]

    board_date = closing_date or date.today()
    active_locs = [loc for loc in locs if loc.status == "ACTIVE"]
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
    variance_vnd = (declared_cash + declared_transfer) - metrics.net_revenue_vnd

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
        row.declared_cash_vnd = declared_cash
        row.declared_transfer_vnd = declared_transfer
        row.variance_vnd = variance_vnd
        row.variance_note = payload.variance_note
        row.operational_notes = payload.operational_notes
        if payload.submit_now:
            row.submitted_by_user_id = current_user.id
            row.submitted_at = now
        row.updated_at = now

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
            f"Chi nhánh {loc.location_name} "
            f"{'gửi chốt sổ' if payload.submit_now else 'lưu nháp chốt sổ'} "
            f"ngày {payload.closing_date.isoformat()} (chênh lệch {variance_vnd} ₫)."
        ),
        details={
            "location_id": loc.public_id,
            "closing_date": payload.closing_date.isoformat(),
            "status": next_status,
            "system_net_revenue_vnd": str(metrics.net_revenue_vnd),
            "variance_vnd": str(variance_vnd),
        },
    )
    session.commit()
    session.refresh(row)
    users_by_id = _load_users_by_id(
        session,
        {uid for uid in (row.submitted_by_user_id, row.reviewed_by_user_id) if uid},
    )
    return _closing_to_item(
        row,
        location=loc,
        users_by_id=users_by_id,
        can_view_cost=user_can_view_cost(current_user),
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

    loc = session.get(OrgLocation, row.location_id)
    if loc is None:
        raise OrgResourceNotFoundError("Không tìm thấy chi nhánh của phiếu chốt sổ.")

    now = _utc_now()
    row.status = payload.decision
    row.reviewed_by_user_id = current_user.id
    row.reviewed_at = now
    row.review_note = payload.review_note
    row.updated_at = now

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
    users_by_id = _load_users_by_id(
        session,
        {uid for uid in (row.submitted_by_user_id, row.reviewed_by_user_id) if uid},
    )
    return _closing_to_item(
        row,
        location=loc,
        users_by_id=users_by_id,
        can_view_cost=user_can_view_cost(current_user),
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
    try:
        parsed_payload = json.loads(row.payload_json) if row.payload_json else {}
        if not isinstance(parsed_payload, dict):
            parsed_payload = {}
    except Exception:
        parsed_payload = {}
    return BranchOperationalRequestItem(
        request_id=row.public_id,
        location_id=location.public_id,
        location_code=location.location_code,
        location_name=location.location_name,
        request_type=row.request_type,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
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
        eff_from_raw = str(clean.get("effective_from") or date.today().isoformat()).strip()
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

    if request_type in ("REPLENISHMENT_REQUEST", "STOCK_TRANSFER_REQUEST"):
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
        if r.requested_by_user_id:
            user_ids.add(r.requested_by_user_id)
        if r.decided_by_user_id:
            user_ids.add(r.decided_by_user_id)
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
    now = _utc_now()
    row = BranchOperationalRequest(
        public_id=_gen_id("breq"),
        source_namespace=ns,
        location_id=loc.id,
        request_type=payload.request_type,
        status="PENDING_APPROVAL",
        title=payload.title,
        reason_vi=payload.reason_vi,
        payload_json=json.dumps(enriched_payload, ensure_ascii=False),
        estimated_value_vnd=est_val,
        requested_by_user_id=current_user.id,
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
            f"Chi nhánh {loc.location_name} gửi đề xuất {payload.request_type}: {payload.title}."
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
                str(parsed_payload.get("effective_from") or date.today().isoformat())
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
        else:
            row.linked_artifact_type = "OPERATIONAL_APPROVAL_RECORD"
            row.linked_artifact_id = _gen_id("apr")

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
            f"Tổng công ty xử lý đề xuất {row.public_id} ({loc.location_name}): {payload.decision}."
        ),
        details={
            "decision": payload.decision,
            "decision_note": payload.decision_note,
            "linked_artifact_type": row.linked_artifact_type,
            "linked_artifact_id": row.linked_artifact_id,
        },
    )
    session.commit()
    session.refresh(row)
    users = _load_users_by_id(
        session,
        {uid for uid in (row.requested_by_user_id, row.decided_by_user_id) if uid},
    )
    return _request_to_item(row, location=loc, users_by_id=users)


# ---------------------------------------------------------------------------
# Own-Branch Staff Management (exclusively for branch_manager)
# ---------------------------------------------------------------------------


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
