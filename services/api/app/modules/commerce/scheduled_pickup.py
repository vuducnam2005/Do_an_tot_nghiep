"""Online orders collected later: goods sent over from another store, or ordered before stock arrives.

Three facts are kept apart: what the order needs, what is on its way, and what is held for it at a store. Only held
goods can be handed over, and handing them over is the one moment they leave stock (see `commit_reservations...`).

Lock order, everywhere: orders by id, then the transfer, then stock balances.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import secrets
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.business_time import VIETNAM_TZ, vietnam_date
from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import (
    CommerceOrder,
    CommerceOrderEvent,
    CommerceOrderItem,
    CommerceOrderScheduleHistory,
    CommercePickupToken,
    CommerceProductProfile,
    CommerceStockReservation,
    CommerceStoreConfig,
)
from app.modules.commerce.order_money import MONEY_RECEIVED, goods_may_move
from app.modules.commerce.reservation_service import (
    compute_online_sellable_qty_map,
    release_order_reservations_in_tx,
    resolve_reservation_hold_duration,
)
from app.modules.inventory.lot_flow import LotStock, line_in_transit, lot_stock_map, sellable_units
from app.modules.inventory.models import StockBalance, StockTransfer, StockTransferLine
from app.modules.inventory.service import (
    _ensure_and_lock_balances,
    assert_may_send_goods_from,
    cancel_draft_transfer_in_tx,
    create_transfer_in_tx,
)
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation

WAITING_STATUS = {"TRANSFER_PICKUP": "WAITING_STOCK_TRANSFER", "PREORDER_PICKUP": "WAITING_PREORDER_SUPPLY"}
SCHEDULED_MODES = tuple(WAITING_STATUS)
LIVE_TRANSFER_STATUSES = ("DRAFT", "IN_TRANSIT", "PARTIALLY_RECEIVED")
_AT_COUNTER = ("PREPARING", "READY_FOR_PICKUP", "PICKUP_OVERDUE")
DEFAULT_PICKUP_HOLD_HOURS = 48

Units = dict[int, int]  # product row id -> units in the stock unit
Balances = dict[tuple[int, int], StockBalance]


@dataclass(frozen=True)
class SupplyDoc:
    """The stock document that brought the goods."""

    doc_type: str
    code: str


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


def vietnam_time(value: datetime) -> str:
    return _utc(value).astimezone(VIETNAM_TZ).strftime("%H:%M %d/%m/%Y")


def is_scheduled(order: CommerceOrder) -> bool:
    return order.fulfillment_mode in WAITING_STATUS


def pickup_hold_hours(session: Session, order: CommerceOrder) -> int:
    hours = session.scalar(
        select(CommerceStoreConfig.pickup_hold_hours).where(
            CommerceStoreConfig.source_namespace == order.source_namespace,
            CommerceStoreConfig.location_id == order.fulfilling_location_id,
        )
    )
    return int(hours) if hours is not None else DEFAULT_PICKUP_HOLD_HOURS


def _event(session: Session, order: CommerceOrder, event_type: str, summary: str, now: datetime, *, actor: str | None = None) -> None:
    session.add(
        CommerceOrderEvent(
            order_id=order.id,
            actor_type="SYSTEM" if actor is None else "STAFF",
            actor_ref_id=actor,
            event_type=event_type,
            summary_vi=summary[:300],
            created_at=now,
        )
    )


# --- What an order needs, holds and expects ----------------------------------------------------


def _items(session: Session, order: CommerceOrder) -> list[CommerceOrderItem]:
    return list(
        session.scalars(select(CommerceOrderItem).where(CommerceOrderItem.order_id == order.id).order_by(CommerceOrderItem.id))
    )


def needed_units(items: Iterable[CommerceOrderItem]) -> Units:
    """Two packs of one product are the same goods in the stock room."""
    units: Units = {}
    for item in items:
        units[int(item.product_id)] = units.get(int(item.product_id), 0) + int(item.base_quantity)
    return units


def _holds(session: Session, order: CommerceOrder, *, lock: bool = True) -> list[CommerceStockReservation]:
    query = (
        select(CommerceStockReservation)
        .where(CommerceStockReservation.order_id == order.id, CommerceStockReservation.status == "ACTIVE")
        .order_by(CommerceStockReservation.location_id, CommerceStockReservation.product_id, CommerceStockReservation.id)
    )
    return list(session.scalars(query.with_for_update() if lock else query))


def _held_at(holds: Iterable[CommerceStockReservation], location_id: int | None = None) -> Units:
    units: Units = {}
    for hold in holds:
        if location_id is None or int(hold.location_id) == int(location_id):
            units[int(hold.product_id)] = units.get(int(hold.product_id), 0) + int(hold.quantity)
    return units


def _on_the_way(session: Session, order: CommerceOrder) -> Units:
    units: Units = {}
    for line in session.scalars(
        select(StockTransferLine)
        .join(StockTransfer, StockTransfer.id == StockTransferLine.transfer_id)
        .where(StockTransfer.commerce_order_id == order.id, StockTransfer.status.in_(("IN_TRANSIT", "PARTIALLY_RECEIVED")))
    ):
        units[int(line.product_id)] = units.get(int(line.product_id), 0) + line_in_transit(line)
    return units


def _minus(units: Units, *taken: Units) -> Units:
    left = {pid: qty - sum(t.get(pid, 0) for t in taken) for pid, qty in units.items()}
    return {pid: qty for pid, qty in left.items() if qty > 0}


def _shelf_life(session: Session, order: CommerceOrder, product_ids: Iterable[int]) -> dict[int, int]:
    return {
        int(p.product_id): int(p.min_shelf_life_days or 0)
        for p in session.scalars(
            select(CommerceProductProfile).where(
                CommerceProductProfile.source_namespace == order.source_namespace,
                CommerceProductProfile.product_id.in_(list(product_ids)),
            )
        )
    }


def _lock_balances(session: Session, order: CommerceOrder, location_ids: Iterable[int], product_ids: Iterable[int], now: datetime) -> Balances:
    products = list(product_ids)
    pairs = [(int(loc), int(pid)) for loc in set(location_ids) for pid in products]
    return _ensure_and_lock_balances(session, source_namespace=order.source_namespace, pairs=pairs, now=now)


def _lots(
    session: Session, order: CommerceOrder, location_ids: Iterable[int], product_ids: Iterable[int], now: datetime, *, shelf_life: bool
) -> dict[tuple[int, int], LotStock]:
    """`shelf_life`: count goods that are too close to their date for a new online promise as not available."""
    products = list(product_ids)
    return lot_stock_map(
        session,
        source_namespace=order.source_namespace,
        location_ids=sorted({int(loc) for loc in location_ids}),
        product_ids=products,
        today=vietnam_date(now),
        min_shelf_life_by_product=_shelf_life(session, order, products) if shelf_life else None,
    )


def _hold_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    items: Sequence[CommerceOrderItem],
    location_id: int,
    units: Units,
    balances: Balances,
    until: datetime,
    now: datetime,
    supply: SupplyDoc | None = None,
) -> None:
    """Hold these units at one store, line by line. The caller has locked the balances and checked the goods are there."""
    holds = _holds(session, order)
    per_item: Units = {}
    for hold in holds:
        per_item[int(hold.order_item_id)] = per_item.get(int(hold.order_item_id), 0) + int(hold.quantity)
    here = {int(h.order_item_id): h for h in holds if int(h.location_id) == int(location_id)}
    left = dict(units)
    for item in items:
        pid = int(item.product_id)
        take = min(left.get(pid, 0), int(item.base_quantity) - per_item.get(int(item.id), 0))
        if take <= 0:
            continue
        left[pid] -= take
        balance = balances[(int(location_id), pid)]
        balance.reserved_quantity = int(balance.reserved_quantity) + take
        balance.updated_at = now
        hold = here.get(int(item.id))
        if hold is not None:
            hold.quantity = int(hold.quantity) + take
        else:
            hold = CommerceStockReservation(
                public_id=f"resv_{secrets.token_hex(10)}",
                tenant_id=order.tenant_id,
                source_namespace=order.source_namespace,
                order_id=order.id,
                order_item_id=item.id,
                location_id=location_id,
                product_id=item.product_id,
                variant_id=item.variant_id,
                quantity=take,
                status="ACTIVE",
                created_at=now,
            )
            session.add(hold)
        hold.expires_at = until
        if supply is not None:
            hold.supply_doc_type, hold.supply_doc_code = supply.doc_type, supply.code
    session.flush()


def _let_go_in_tx(session: Session, *, holds: Iterable[CommerceStockReservation], balances: Balances, reason: str, now: datetime) -> None:
    for hold in holds:
        balance = balances[(int(hold.location_id), int(hold.product_id))]
        balance.reserved_quantity = max(0, int(balance.reserved_quantity) - int(hold.quantity))
        balance.updated_at = now
        hold.status, hold.released_at, hold.release_reason = "RELEASED", now, reason
    session.flush()


def _serve_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    balances: Balances,
    now: datetime,
    supply: SupplyDoc | None = None,
    location_id: int | None = None,
    shelf_life: bool = True,
) -> Units:
    """Hold what the order still lacks from goods that can be sold at this store. Returns the units taken."""
    place = int(location_id or order.fulfilling_location_id)
    items = _items(session, order)
    lacking = _minus(needed_units(items), _held_at(_holds(session, order)), _on_the_way(session, order))
    lacking = {pid: qty for pid, qty in lacking.items() if (place, pid) in balances}
    if not lacking:
        return {}
    lots = _lots(session, order, [place], lacking, now, shelf_life=shelf_life)
    take = {pid: min(qty, sellable_units(balances[(place, pid)], lots)) for pid, qty in lacking.items()}
    take = {pid: qty for pid, qty in take.items() if qty > 0}
    if take:
        _hold_in_tx(
            session,
            order=order,
            items=items,
            location_id=place,
            units=take,
            balances=balances,
            until=_paid_hold_until(session, order, now),
            now=now,
            supply=supply,
        )
    return take


def _paid_hold_until(session: Session, order: CommerceOrder, now: datetime) -> datetime:
    """Goods of a paid order stay held until the promised date plus the store's own collection time."""
    promised = _utc(order.promised_ready_at) if order.promised_ready_at else now
    return max(promised, now) + timedelta(hours=pickup_hold_hours(session, order))


def _missing_at_counter(session: Session, order: CommerceOrder) -> Units:
    return _minus(needed_units(_items(session, order)), _held_at(_holds(session, order), int(order.fulfilling_location_id)))


def _follow_goods(session: Session, order: CommerceOrder, now: datetime) -> bool:
    """Set the preparation state from the goods really held. True when everything stands at the pickup store."""
    complete = not _missing_at_counter(session, order)
    before = order.fulfillment_status
    if complete and before == WAITING_STATUS[order.fulfillment_mode]:
        order.fulfillment_status = "PREPARING"
        _event(session, order, "GOODS_HELD_AT_STORE", "Hàng đã về đủ tại cửa hàng và được giữ riêng cho đơn này.", now)
    elif not complete and before in _AT_COUNTER:
        order.fulfillment_status = WAITING_STATUS[order.fulfillment_mode]
        token = session.scalar(select(CommercePickupToken).where(CommercePickupToken.order_id == order.id).with_for_update())
        if token is not None and token.status in ("ACTIVE", "EXPIRED"):
            token.status = "REVOKED"
        order.pickup_ready_at = order.pickup_expires_at = None
        _event(session, order, "GOODS_SHORT_AT_STORE", "Cửa hàng cần bổ sung hàng trước khi bàn giao đơn này.", now)
    if order.fulfillment_status != before:
        order.version = int(order.version) + 1
        order.updated_at = now
    return complete


# --- Stores that can send the goods -------------------------------------------------------------


@dataclass
class SendingStore:
    location: OrgLocation
    available: Units = field(default_factory=dict)
    covers_all: bool = False


def sending_stores(session: Session, *, source_namespace: str, destination_id: int, units: Units, shelf_life: dict[int, int] | None = None) -> list[SendingStore]:
    """Other places with these goods, best first: one that has everything, then the one with the most to spare."""
    places = list(
        session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
                OrgLocation.location_type.in_(("STORE", "WAREHOUSE")),
                OrgLocation.id != destination_id,
            )
        )
    )
    sellable = compute_online_sellable_qty_map(
        session,
        source_namespace=source_namespace,
        location_ids=[int(p.id) for p in places],
        product_ids=list(units),
        min_shelf_life_by_product=shelf_life,
    )
    stores = [
        SendingStore(
            location=place,
            available=(have := {pid: sellable.get((int(place.id), pid), 0) for pid in units}),
            covers_all=bool(units) and all(have[pid] >= qty for pid, qty in units.items()),
        )
        for place in places
    ]
    spare = lambda s: min((s.available[pid] - qty for pid, qty in units.items()), default=0)  # noqa: E731
    return sorted(stores, key=lambda s: (not s.covers_all, -spare(s), int(s.location.id)))


def _lacking_at_store(session: Session, order: CommerceOrder, items: Sequence[CommerceOrderItem]) -> tuple[Units, dict[int, int]]:
    """Products the pickup store cannot supply in full by itself, with the whole quantity: they travel together."""
    needed = needed_units(items)
    shelf = _shelf_life(session, order, needed)
    here = compute_online_sellable_qty_map(
        session,
        source_namespace=order.source_namespace,
        location_ids=[int(order.fulfilling_location_id)],
        product_ids=list(needed),
        min_shelf_life_by_product=shelf,
    )
    return {pid: qty for pid, qty in needed.items() if here.get((int(order.fulfilling_location_id), pid), 0) < qty}, shelf


def _resolve_sending_place(session: Session, order: CommerceOrder, public_id: str) -> OrgLocation:
    place = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == order.source_namespace,
            OrgLocation.public_id == public_id.strip(),
            OrgLocation.status == "ACTIVE",
            OrgLocation.is_system_unknown.is_(False),
        )
    )
    if place is None or place.id == order.fulfilling_location_id:
        raise AppServiceError(422, "INVALID_SOURCE_LOCATION", "Chi nhánh nguồn không hợp lệ hoặc đã ngừng hoạt động.")
    return place


# --- Pickup date: the store offers, the customer answers -----------------------------------------


def open_proposal(session: Session, order: CommerceOrder) -> CommerceOrderScheduleHistory | None:
    return session.scalar(
        select(CommerceOrderScheduleHistory)
        .where(CommerceOrderScheduleHistory.order_id == order.id, CommerceOrderScheduleHistory.customer_decision == "PENDING")
        .with_for_update()
    )


def close_open_proposal_in_tx(session: Session, order: CommerceOrder, *, decision: str, now: datetime) -> CommerceOrderScheduleHistory | None:
    proposal = open_proposal(session, order)
    if proposal is not None:
        proposal.customer_decision, proposal.decided_at = decision, now
        session.flush()
    return proposal


def propose_schedule_in_tx(
    session: Session,
    *,
    settings: Settings,
    order: CommerceOrder,
    current_user: AuthUserPublic,
    ready_at: datetime | None,
    reason: str | None,
    source_public_id: str | None,
    now: datetime,
) -> str:
    """Offer a pickup date. It replaces the offer still open; the promised date changes only when the customer accepts."""
    if ready_at is None:
        raise AppServiceError(422, "SCHEDULE_DATE_REQUIRED", "Vui lòng chọn ngày giờ dự kiến sẵn sàng hàng.")
    ready_at = _utc(ready_at)
    if ready_at <= now:
        raise AppServiceError(422, "SCHEDULE_IN_PAST", "Lịch hẹn phải ở sau thời điểm hiện tại.")
    before_payment = order.order_status in ("DRAFT_PREORDER", "AWAITING_CUSTOMER_ACCEPT")
    if order.order_status in ("AWAITING_PAYMENT", "PAYMENT_PENDING"):
        raise AppServiceError(
            409,
            "PAYMENT_WINDOW_OPEN",
            "Khách đã đồng ý lịch và đang thanh toán nên chưa thể đổi lịch. "
            "Hãy chờ hết hạn thanh toán, hoặc hủy đơn chưa thanh toán này.",
        )
    if not before_payment and (order.order_status != "CONFIRMED" or order.payment_status not in MONEY_RECEIVED):
        raise AppServiceError(409, "SCHEDULE_NOT_ALLOWED", "Trạng thái đơn hiện tại không cho phép gửi lịch hẹn.")
    if order.fulfillment_mode == "DELIVERY":
        raise AppServiceError(409, "INVALID_FULFILLMENT_MODE", "Lịch hẹn chỉ áp dụng cho đơn nhận tại cửa hàng.")

    source: OrgLocation | None = None
    if before_payment and order.fulfillment_mode == "TRANSFER_PICKUP":
        lacking, shelf = _lacking_at_store(session, order, _items(session, order))
        if source_public_id and source_public_id.strip():
            source = _resolve_sending_place(session, order, source_public_id)
            assert_may_send_goods_from(session, current_user=current_user, source_namespace=order.source_namespace, source=source)
        if lacking:
            stores = sending_stores(
                session,
                source_namespace=order.source_namespace,
                destination_id=int(order.fulfilling_location_id),
                units=lacking,
                shelf_life=shelf,
            )
            ready = [s.location for s in stores if s.covers_all and (source is None or s.location.id == source.id)]
            if not ready:
                raise AppServiceError(
                    409,
                    "TRANSFER_SOURCE_SHORT",
                    f"{source.location_name} không còn đủ hàng cho đơn này. Hãy chọn chi nhánh khác."
                    if source is not None
                    else "Hiện không chi nhánh nào có đủ toàn bộ hàng còn thiếu của đơn này.",
                )
            source = ready[0]
        else:
            source = None

    close_open_proposal_in_tx(session, order, decision="SUPERSEDED", now=now)
    version = 1 + int(
        session.scalar(
            select(func.coalesce(func.max(CommerceOrderScheduleHistory.version_no), 0)).where(
                CommerceOrderScheduleHistory.order_id == order.id
            )
        )
        or 0
    )
    session.add(
        CommerceOrderScheduleHistory(
            public_id=f"sch_{secrets.token_hex(10)}",
            order_id=order.id,
            version_no=version,
            proposed_ready_at=ready_at,
            respond_by=min(ready_at, now + timedelta(hours=settings.commerce_schedule_response_hours)),
            source_location_id=source.id if source is not None else None,
            reason_vi=(reason or "")[:255],
            customer_decision="PENDING",
            created_by_user_id=current_user.id,
            created_at=now,
        )
    )
    if before_payment:
        order.order_status = "AWAITING_CUSTOMER_ACCEPT"
    return f"Cửa hàng gửi lịch hẹn lần {version}: {vietnam_time(ready_at)}. Chờ khách phản hồi."


def answer_schedule_in_tx(
    session: Session, *, settings: Settings, order: CommerceOrder, proposal: CommerceOrderScheduleHistory, decision: str, now: datetime
) -> tuple[str | None, AppServiceError | None]:
    """Record the customer's answer to one offer. The caller holds the order lock and commits.

    Returns what happened (None for a repeated click) and an error to raise after the commit: an offer that turned out
    to be outdated is closed for good, even though the customer's answer is refused.
    """
    if proposal.customer_decision != "PENDING":
        replaced = session.scalar(
            select(CommerceOrderScheduleHistory.id)
            .where(
                CommerceOrderScheduleHistory.order_id == order.id,
                CommerceOrderScheduleHistory.version_no > proposal.version_no,
                CommerceOrderScheduleHistory.customer_decision.in_(("PENDING", "ACCEPTED")),
            )
            .limit(1)
        )
        if proposal.customer_decision == decision and replaced is None:
            return None, None
        raise AppServiceError(
            409, "SCHEDULE_CLOSED", "Lịch hẹn này đã được thay thế, hết hạn hoặc đã có câu trả lời. Vui lòng xem lịch mới nhất của đơn."
        )

    before_payment = order.order_status == "AWAITING_CUSTOMER_ACCEPT"

    def close(result: str) -> None:
        proposal.customer_decision, proposal.decided_at = result, now
        if before_payment and result != "ACCEPTED":
            order.order_status = "DRAFT_PREORDER"
        session.flush()

    if decision == "CANCEL_REQUESTED":
        proposal.customer_decision, proposal.decided_at = decision, now
        session.flush()
        return "Khách muốn hủy đơn thay vì nhận theo lịch hẹn.", None
    if decision == "DECLINED":
        close("DECLINED")
        return (
            "Khách chưa đồng ý lịch hẹn này; chờ cửa hàng gửi lịch khác."
            if before_payment
            else "Khách không đổi lịch; đơn giữ lịch hẹn đã thống nhất trước đó."
        ), None

    if min(_utc(proposal.respond_by or proposal.proposed_ready_at), _utc(proposal.proposed_ready_at)) <= now:
        close("EXPIRED")
        return "Lịch hẹn đã quá hạn phản hồi; chờ cửa hàng gửi lịch khác.", AppServiceError(
            409, "SCHEDULE_EXPIRED", "Lịch hẹn này đã quá hạn phản hồi. Cửa hàng sẽ gửi lịch mới cho bạn."
        )
    if not before_payment:
        if order.order_status != "CONFIRMED":
            raise AppServiceError(409, "SCHEDULE_NOT_ALLOWED", "Trạng thái đơn hiện tại không cho phép đổi lịch hẹn.")
        close("ACCEPTED")
        order.promised_ready_at = proposal.proposed_ready_at
        until = _paid_hold_until(session, order, now)
        for hold in _holds(session, order):
            hold.expires_at = until
        return f"Khách đồng ý lịch hẹn mới: {vietnam_time(proposal.proposed_ready_at)}.", None

    until = now + resolve_reservation_hold_duration(settings, payment_method=order.selected_payment_method)
    if order.fulfillment_mode == "TRANSFER_PICKUP" and not _hold_for_payment_in_tx(session, order=order, proposal=proposal, until=until, now=now):
        close("SUPERSEDED")
        return "Hàng cho lịch hẹn này vừa hết; chờ cửa hàng tìm nguồn hàng và gửi lịch khác.", AppServiceError(
            409, "SCHEDULE_GOODS_GONE", "Rất tiếc, hàng cho lịch hẹn này vừa hết. Cửa hàng sẽ gửi lịch khác cho bạn."
        )
    close("ACCEPTED")
    order.promised_ready_at = proposal.proposed_ready_at
    order.reservation_expires_at = until
    order.order_status, order.payment_status = "AWAITING_PAYMENT", "UNPAID"
    return f"Khách đồng ý lịch hẹn {vietnam_time(proposal.proposed_ready_at)}. Đơn mở thanh toán đến {vietnam_time(until)}.", None


def _hold_for_payment_in_tx(
    session: Session, *, order: CommerceOrder, proposal: CommerceOrderScheduleHistory, until: datetime, now: datetime
) -> bool:
    """Hold each product where it stands: at the pickup store when it has enough, otherwise at the sending store."""
    items = _items(session, order)
    needed = needed_units(items)
    here, there = int(order.fulfilling_location_id), int(proposal.source_location_id or 0)
    places = [p for p in (here, there) if p]
    balances = _lock_balances(session, order, places, needed, now)
    lots = _lots(session, order, places, needed, now, shelf_life=True)
    plan: dict[int, Units] = {}
    for pid, qty in needed.items():
        place = next((p for p in places if sellable_units(balances[(p, pid)], lots) >= qty), None)
        if place is None:
            return False
        plan.setdefault(place, {})[pid] = qty
    for place, units in plan.items():
        _hold_in_tx(session, order=order, items=items, location_id=place, units=units, balances=balances, until=until, now=now)
    order.source_location_id = there if there in plan else None
    return True


def expire_unanswered_schedules_in_tx(session: Session, *, limit: int, now: datetime) -> int:
    order_ids = session.scalars(
        select(CommerceOrderScheduleHistory.order_id)
        .where(CommerceOrderScheduleHistory.customer_decision == "PENDING", CommerceOrderScheduleHistory.respond_by <= now)
        .order_by(CommerceOrderScheduleHistory.order_id)
        .limit(limit)
    ).all()
    closed = 0
    for order_id in order_ids:
        order = session.scalar(select(CommerceOrder).where(CommerceOrder.id == order_id).with_for_update(skip_locked=True))
        if order is None:
            continue
        proposal = open_proposal(session, order)
        if proposal is None or proposal.respond_by is None or _utc(proposal.respond_by) > now:
            continue
        proposal.customer_decision, proposal.decided_at = "EXPIRED", now
        if order.order_status == "AWAITING_CUSTOMER_ACCEPT":
            order.order_status = "DRAFT_PREORDER"
        order.updated_at = now
        _event(session, order, "SCHEDULE_EXPIRED", "Lịch hẹn đã quá hạn phản hồi; chờ cửa hàng gửi lịch khác.", now)
        closed += 1
    return closed


# --- Money received ------------------------------------------------------------------------------


def start_paid_order_in_tx(session: Session, *, order: CommerceOrder, now: datetime) -> bool:
    """The full amount arrived. False when the order can no longer be supplied as agreed: the money needs a person."""
    items = _items(session, order)
    holds = _holds(session, order)
    if order.order_status not in ("AWAITING_PAYMENT", "PAYMENT_PENDING") or (
        order.fulfillment_mode == "TRANSFER_PICKUP" and _minus(needed_units(items), _held_at(holds))
    ):
        release_order_reservations_in_tx(session, order=order, target_status="EXPIRED", reason="RESERVATION_EXPIRED")
        return False
    until = _paid_hold_until(session, order, now)
    for hold in holds:
        hold.expires_at = until
    order.reservation_expires_at = None
    order.order_status = "CONFIRMED"
    order.fulfillment_status = WAITING_STATUS[order.fulfillment_mode]
    if order.fulfillment_mode == "PREORDER_PICKUP":
        balances = _lock_balances(session, order, [int(order.fulfilling_location_id)], needed_units(items), now)
        _serve_in_tx(session, order=order, balances=balances, now=now)
    _follow_goods(session, order, now)
    return True


def resume_paid_order_in_tx(session: Session, *, order: CommerceOrder, now: datetime) -> bool:
    """A person goes on with an order whose payment time had ended: hold its goods again as the customer agreed."""
    if order.fulfillment_mode == "TRANSFER_PICKUP" and _minus(needed_units(_items(session, order)), _held_at(_holds(session, order))):
        release_order_reservations_in_tx(session, order=order, target_status="EXPIRED", reason="RESERVATION_EXPIRED")
        agreed = session.scalar(
            select(CommerceOrderScheduleHistory)
            .where(CommerceOrderScheduleHistory.order_id == order.id, CommerceOrderScheduleHistory.customer_decision == "ACCEPTED")
            .order_by(CommerceOrderScheduleHistory.version_no.desc())
            .limit(1)
        )
        if agreed is None or not _hold_for_payment_in_tx(
            session, order=order, proposal=agreed, until=_paid_hold_until(session, order, now), now=now
        ):
            return False
    order.order_status = "AWAITING_PAYMENT"
    return start_paid_order_in_tx(session, order=order, now=now)


# --- Transfers for an order ----------------------------------------------------------------------


def _transfers(session: Session, order: CommerceOrder, *, statuses: Sequence[str] | None = None, lock: bool = False) -> list[StockTransfer]:
    query = select(StockTransfer).where(StockTransfer.commerce_order_id == order.id).order_by(StockTransfer.id)
    if statuses is not None:
        query = query.where(StockTransfer.status.in_(statuses))
    return list(session.scalars(query.with_for_update() if lock else query))


def start_transfer_in_tx(
    session: Session, *, order: CommerceOrder, current_user: AuthUserPublic, destination: OrgLocation, source_public_id: str | None, now: datetime
) -> str:
    """Ask another store for what is not at the pickup store yet. The goods stay held for the order until they leave."""
    if order.fulfillment_mode != "TRANSFER_PICKUP":
        raise AppServiceError(409, "NOT_TRANSFER_ORDER", "Chỉ áp dụng cho đơn nhận qua điều chuyển chi nhánh.")
    if not goods_may_move(session, order):
        raise AppServiceError(
            409, "PAYMENT_REQUIRED_BEFORE_TRANSFER", "Cần khách xác nhận lịch và hoàn tất thanh toán trước khi lập phiếu điều chuyển."
        )
    if source_public_id and source_public_id.strip():
        source = _resolve_sending_place(session, order, source_public_id)
    elif order.source_location_id is not None:
        source = session.get(OrgLocation, order.source_location_id)
    else:
        source = None
    if source is None:
        raise AppServiceError(422, "SOURCE_LOCATION_REQUIRED", "Vui lòng chọn chi nhánh nguồn điều chuyển.")
    assert_may_send_goods_from(session, current_user=current_user, source_namespace=order.source_namespace, source=source)
    live = _transfers(session, order, statuses=LIVE_TRANSFER_STATUSES, lock=True)
    if live:
        raise AppServiceError(
            409,
            "TRANSFER_ALREADY_CREATED",
            f"Đơn đã có phiếu chuyển kho {live[0].transfer_code}. Muốn đổi nơi xuất, hãy hủy phiếu đó trước.",
        )

    items = _items(session, order)
    needed = needed_units(items)
    here, there = int(destination.id), int(source.id)
    balances = _lock_balances(session, order, {here, there, *(int(h.location_id) for h in _holds(session, order))}, needed, now)
    _serve_in_tx(session, order=order, balances=balances, now=now)
    missing = _missing_at_counter(session, order)
    if not missing:
        raise AppServiceError(409, "NOTHING_TO_TRANSFER", "Hàng của đơn đã đủ tại cửa hàng nhận nên không cần điều chuyển.")
    _let_go_in_tx(
        session,
        holds=[h for h in _holds(session, order) if int(h.location_id) not in (here, there)],
        balances=balances,
        reason="SOURCE_CHANGED",
        now=now,
    )
    more = _minus(missing, _held_at(_holds(session, order), there))
    lots = _lots(session, order, [there], needed, now, shelf_life=True)
    short = [i.product_name_snapshot for i in items if sellable_units(balances[(there, int(i.product_id))], lots) < more.get(int(i.product_id), 0)]
    if short:
        raise AppServiceError(
            409, "TRANSFER_SOURCE_SHORT", f"{source.location_name} không còn đủ hàng cho đơn này. Hãy chọn chi nhánh khác.", details=short
        )
    _hold_in_tx(
        session,
        order=order,
        items=items,
        location_id=there,
        units=more,
        balances=balances,
        until=_paid_hold_until(session, order, now),
        now=now,
    )
    transfer = create_transfer_in_tx(
        session,
        current_user=current_user,
        source_namespace=order.source_namespace,
        source=source,
        destination=destination,
        lines=[(pid, qty, None) for pid, qty in missing.items()],
        note=f"Điều chuyển cho đơn trực tuyến {order.order_code}",
        commerce_order_id=int(order.id),
    )
    order.linked_transfer_id = transfer.id
    order.source_location_id = source.id
    order.fulfillment_status = WAITING_STATUS[order.fulfillment_mode]
    return f"Đã lập phiếu chuyển hàng từ {source.location_name} về {destination.location_name}; chờ nơi gửi xuất hàng."


def lock_orders_for_transfer(session: Session, *, source_namespace: str, transfer_public_id: str, arriving: bool = False) -> list[CommerceOrder]:
    """Lock the order a transfer travels for before the transfer itself, and first in the list.

    With `arriving`, also the paid orders waiting for the same products at the receiving store.
    """
    row = session.execute(
        select(StockTransfer.id, StockTransfer.commerce_order_id, StockTransfer.destination_location_id).where(
            StockTransfer.source_namespace == source_namespace, StockTransfer.public_id == transfer_public_id.strip()
        )
    ).first()
    if row is None:
        return []
    own = int(row.commerce_order_id) if row.commerce_order_id is not None else None
    products = (
        session.scalars(select(StockTransferLine.product_id).where(StockTransferLine.transfer_id == row.id)).all() if arriving else []
    )
    return lock_waiting_orders(
        session, source_namespace=source_namespace, location_id=int(row.destination_location_id), product_ids=products, own_order_id=own
    )


def lock_waiting_orders(
    session: Session, *, source_namespace: str, location_id: int, product_ids: Iterable[int], own_order_id: int | None = None
) -> list[CommerceOrder]:
    """Paid orders that wait for these products at this store, oldest first."""
    products = list(product_ids)
    waiting = and_(
        CommerceOrder.source_namespace == source_namespace,
        CommerceOrder.fulfilling_location_id == location_id,
        CommerceOrder.order_status == "CONFIRMED",
        CommerceOrder.payment_status.in_(MONEY_RECEIVED),
        CommerceOrder.fulfillment_status.in_(tuple(WAITING_STATUS.values())),
        CommerceOrder.id.in_(select(CommerceOrderItem.order_id).where(CommerceOrderItem.product_id.in_(products))),
    )
    wanted = [waiting] if products else []
    if own_order_id is not None:
        wanted.append(CommerceOrder.id == own_order_id)
    if not wanted:
        return []
    orders = session.scalars(
        select(CommerceOrder).where(or_(*wanted)).order_by(CommerceOrder.id).with_for_update().execution_options(populate_existing=True)
    ).all()
    return sorted(orders, key=lambda o: (o.id != own_order_id, o.id))


def let_goods_leave_in_tx(session: Session, *, order: CommerceOrder, transfer: StockTransfer, balances: Balances, now: datetime) -> None:
    """The sending store lets the goods go: the hold there ends in the same step that takes them out of its stock."""
    from app.modules.commerce.fulfillment_service import assert_order_can_move_on

    assert_order_can_move_on(session, order=order)
    if order.order_status != "CONFIRMED":
        raise AppServiceError(409, "ORDER_NOT_CONFIRMED", "Đơn trực tuyến của phiếu này chưa sẵn sàng để chuyển hàng.")
    products = {int(line.product_id) for line in transfer.lines}
    _let_go_in_tx(
        session,
        holds=[
            h
            for h in _holds(session, order)
            if int(h.location_id) == int(transfer.source_location_id) and int(h.product_id) in products
        ],
        balances=balances,
        reason="TRANSFER_DISPATCHED",
        now=now,
    )
    order.updated_at = now
    _event(session, order, "TRANSFER_DISPATCHED", "Hàng đang trên đường về cửa hàng bạn chọn.", now)


def goods_arrived_in_tx(
    session: Session, *, orders: Sequence[CommerceOrder], location_id: int, balances: Balances, supply: SupplyDoc, now: datetime
) -> None:
    """Hold arrived goods for the orders waiting for them, before anyone else can take them. The first order goes first."""
    session.flush()
    for order in orders:
        if order.order_status != "CONFIRMED" or not is_scheduled(order) or int(order.fulfilling_location_id) != int(location_id):
            continue
        took = _serve_in_tx(session, order=order, balances=balances, now=now, supply=supply, shelf_life=False)
        if took and not _follow_goods(session, order, now):
            _event(session, order, "GOODS_PARTLY_ARRIVED", "Một phần hàng đã về cửa hàng; đang chờ phần còn lại.", now)


def goods_came_back_in_tx(session: Session, *, order: CommerceOrder, transfer: StockTransfer, balances: Balances, supply: SupplyDoc, now: datetime) -> None:
    """Goods returned to the sending store are held there again while the order still needs them."""
    session.flush()
    if order.order_status == "CONFIRMED" and is_scheduled(order):
        _serve_in_tx(
            session, order=order, balances=balances, now=now, supply=supply, location_id=int(transfer.source_location_id), shelf_life=False
        )
        order.updated_at = now


def close_supply_in_tx(session: Session, *, order: CommerceOrder, reason: str, actor_user_id: int | None, now: datetime) -> None:
    """An order that ends leaves no open offer and no draft transfer. Goods already on the way stay on the way until a
    person receives them or calls them back; they become ordinary stock wherever they arrive."""
    close_open_proposal_in_tx(session, order, decision="SUPERSEDED", now=now)
    for transfer in _transfers(session, order, statuses=("DRAFT",), lock=True):
        cancel_draft_transfer_in_tx(session, transfer=transfer, reason=reason, actor_user_id=actor_user_id, now=now)


# --- At the counter ------------------------------------------------------------------------------


def recheck_goods_in_tx(session: Session, *, order: CommerceOrder, now: datetime) -> bool:
    """Compare the hold with the goods really there. Units that expired or went into quarantine no longer count."""
    items = _items(session, order)
    needed = needed_units(items)
    holds = _holds(session, order)
    places = {int(order.fulfilling_location_id), *(int(h.location_id) for h in holds)}
    balances = _lock_balances(session, order, places, needed, now)
    lots = _lots(session, order, places, needed, now, shelf_life=False)
    lost: list[CommerceStockReservation] = []
    keep: dict[int, Units] = {}
    for place in places:
        for pid, held in _held_at(holds, place).items():
            balance = balances[(place, pid)]
            usable = lots.get((place, pid), LotStock()).usable(int(balance.on_hand_quantity))
            if usable < held:
                lost += [h for h in holds if int(h.location_id) == place and int(h.product_id) == pid]
                keep.setdefault(place, {})[pid] = usable
    _let_go_in_tx(session, holds=lost, balances=balances, reason="GOODS_NOT_SELLABLE", now=now)
    until = _paid_hold_until(session, order, now)
    for place, units in keep.items():
        _hold_in_tx(session, order=order, items=items, location_id=place, units=units, balances=balances, until=until, now=now)
    _serve_in_tx(session, order=order, balances=balances, now=now)
    return _follow_goods(session, order, now)


def assert_goods_at_counter_in_tx(session: Session, *, order: CommerceOrder, now: datetime) -> None:
    """Everything the order needs is held at the pickup store and can still be sold today."""
    items = _items(session, order)
    needed = needed_units(items)
    here = int(order.fulfilling_location_id)
    balances = _lock_balances(session, order, [here], needed, now)
    held = _held_at(_holds(session, order), here)
    lots = _lots(session, order, [here], needed, now, shelf_life=False)
    names = {int(i.product_id): i.product_name_snapshot for i in items}
    short = []
    for pid, qty in needed.items():
        usable = lots.get((here, pid), LotStock()).usable(int(balances[(here, pid)].on_hand_quantity))
        ready = min(held.get(pid, 0), usable)
        if ready < qty:
            short.append(f"{names[pid]}: có {ready}, cần {qty}")
    if short:
        raise AppServiceError(
            409,
            "GOODS_NOT_HELD",
            "Cửa hàng chưa giữ đủ hàng dùng được cho đơn này. Hãy kiểm tra lại hàng giữ hoặc bổ sung hàng.",
            details=short,
        )


def serve_waiting_orders(session: Session, *, limit: int, now: datetime) -> int:
    """Catch goods that arrived without naming an order (stocktake, returns). One short transaction per order."""
    held = (
        select(func.coalesce(func.sum(CommerceStockReservation.quantity), 0))
        .where(CommerceStockReservation.order_item_id == CommerceOrderItem.id, CommerceStockReservation.status == "ACTIVE")
        .correlate(CommerceOrderItem)
        .scalar_subquery()
    )
    order_ids = session.scalars(
        select(CommerceOrder.id)
        .where(
            CommerceOrder.order_status == "CONFIRMED",
            CommerceOrder.payment_status.in_(MONEY_RECEIVED),
            CommerceOrder.fulfillment_status.in_(tuple(WAITING_STATUS.values())),
            select(CommerceOrderItem.id)
            .join(StockBalance, StockBalance.product_id == CommerceOrderItem.product_id)
            .where(
                CommerceOrderItem.order_id == CommerceOrder.id,
                CommerceOrderItem.base_quantity > held,
                StockBalance.location_id == CommerceOrder.fulfilling_location_id,
                StockBalance.source_namespace == CommerceOrder.source_namespace,
                StockBalance.on_hand_quantity > StockBalance.reserved_quantity,
            )
            .correlate(CommerceOrder)
            .exists(),
        )
        .order_by(CommerceOrder.id)
        .limit(limit)
    ).all()
    served = 0
    for order_id in order_ids:
        order = session.scalar(
            select(CommerceOrder)
            .where(CommerceOrder.id == order_id)
            .with_for_update(skip_locked=True)
            .execution_options(populate_existing=True)
        )
        if order is None or order.order_status != "CONFIRMED" or order.fulfillment_status not in WAITING_STATUS.values():
            session.rollback()
            continue
        needed = needed_units(_items(session, order))
        if _minus(needed, _held_at(_holds(session, order)), _on_the_way(session, order)):
            balances = _lock_balances(session, order, [int(order.fulfilling_location_id)], needed, now)
            if _serve_in_tx(session, order=order, balances=balances, now=now):
                served += 1
        _follow_goods(session, order, now)
        session.commit()
    return served


# --- What staff see ------------------------------------------------------------------------------


def available_order_actions(session: Session, order: CommerceOrder) -> list[str]:
    """What staff can do with this order now. The same rules are enforced again when an action is sent."""
    from app.modules.commerce.fulfillment_service import get_open_cancel_request

    if order.order_status in ("CANCELLED", "EXPIRED", "COMPLETED", "EXCEPTION_REVIEW"):
        return []
    actions: list[str] = []
    paid = goods_may_move(session, order)
    status = order.fulfillment_status
    if get_open_cancel_request(session, order_id=order.id) is None:
        if is_scheduled(order) and (order.order_status in ("DRAFT_PREORDER", "AWAITING_CUSTOMER_ACCEPT") or paid):
            actions.append("PROPOSE_SCHEDULE")
        if paid and is_scheduled(order):
            if order.fulfillment_mode == "TRANSFER_PICKUP" and status not in ("PREPARING", "READY_FOR_PICKUP"):
                if not _transfers(session, order, statuses=LIVE_TRANSFER_STATUSES) and _missing_at_counter(session, order):
                    actions.append("INITIATE_TRANSFER")
            actions.append("RECHECK_HOLD")
        if paid and order.fulfillment_mode != "DELIVERY":
            if order.fulfillment_mode == "PICKUP_IN_STOCK" and status in ("PENDING", "AWAITING_CONFIRMATION"):
                actions.append("START_PREPARING")
            if status in ("PREPARING", "PICKUP_OVERDUE"):
                actions.append("MARK_READY_FOR_PICKUP")
            if status in ("READY_FOR_PICKUP", "PICKUP_OVERDUE"):
                actions.append("VERIFY_PICKUP")
        if paid and order.fulfillment_mode == "DELIVERY":
            if status in ("PENDING", "AWAITING_CONFIRMATION"):
                actions.append("START_PREPARING")
            elif status == "PREPARING":
                actions.append("PACK_READY_TO_SHIP")
            elif status in ("PACKED_READY_TO_SHIP", "DELIVERY_FAILED"):
                actions.append("HAND_TO_CARRIER")
            elif status == "HANDED_TO_CARRIER":
                actions += ["MARK_DELIVERED", "MARK_DELIVERY_FAILED"]
        if order.order_status == "CONFIRMED" and status not in ("HANDED_TO_CARRIER", "DELIVERY_FAILED", "DELIVERED", "PICKED_UP"):
            actions.append("REQUEST_CANCEL")
    if order.payment_status in ("UNPAID", "FAILED", "PENDING", "NOT_PAYABLE_YET") and order.paid_amount_vnd == 0:
        actions.append("CANCEL_UNPAID")
    return actions


def supply_view(session: Session, *, order: CommerceOrder, current_user: AuthUserPublic, now: datetime) -> dict[str, Any]:
    """Where the goods of one order are, and which stores this person may ask for the rest."""
    items = _items(session, order)
    needed = needed_units(items)
    here = int(order.fulfilling_location_id)
    holds = _holds(session, order, lock=False)
    held_here, held_all, coming = _held_at(holds, here), _held_at(holds), _on_the_way(session, order)
    sellable = compute_online_sellable_qty_map(
        session, source_namespace=order.source_namespace, location_ids=[here], product_ids=list(needed)
    )
    issued = needed if order.stock_deducted else {}
    lines = [
        {
            "sku": item.sku_snapshot,
            "product_name": item.product_name_snapshot,
            "unit": item.base_unit_snapshot or item.unit_label_snapshot,
            "needed": needed[pid],
            "held_here": held_here.get(pid, 0),
            "held_at_source": held_all.get(pid, 0) - held_here.get(pid, 0),
            "on_the_way": coming.get(pid, 0),
            "issued": issued.get(pid, 0),
            "missing": max(0, needed[pid] - held_all.get(pid, 0) - coming.get(pid, 0) - issued.get(pid, 0)),
            "sellable_here": sellable.get((here, pid), 0),
            "goods_receipts": sorted(
                {h.supply_doc_code for h in holds if h.supply_doc_type == "GOODS_RECEIPT" and int(h.product_id) == pid}
            ),
        }
        for pid, item in {int(i.product_id): i for i in reversed(items)}.items()
    ]
    places = {int(p.id): p for p in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == order.source_namespace))}
    transfers = [
        {
            "transfer_id": t.public_id,
            "transfer_code": t.transfer_code,
            "status": t.status,
            "source_name": places[int(t.source_location_id)].location_name,
            "requested": sum(int(line.requested_qty) for line in t.lines),
            "dispatched": sum(int(line.dispatched_qty) for line in t.lines),
            "received": sum(int(line.received_qty) for line in t.lines),
            "returned": sum(int(line.returned_to_source_qty) for line in t.lines),
            "lost": sum(int(line.transit_loss_qty) for line in t.lines),
            "dispatched_at": t.dispatched_at,
            "completed_at": t.completed_at,
        }
        for t in _transfers(session, order)
    ]
    before_payment = order.order_status in ("DRAFT_PREORDER", "AWAITING_CUSTOMER_ACCEPT")
    sources: list[dict[str, Any]] = []
    if order.fulfillment_mode == "TRANSFER_PICKUP" and "inventory:adjust" in current_user.permissions:
        wanted, shelf = _lacking_at_store(session, order, items) if before_payment else (_minus(needed, held_here), None)
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=order.source_namespace
        )
        everywhere = not scope.enforced or scope.has_all_access
        if wanted and order.order_status in ("DRAFT_PREORDER", "AWAITING_CUSTOMER_ACCEPT", "CONFIRMED"):
            for store in sending_stores(
                session, source_namespace=order.source_namespace, destination_id=here, units=wanted, shelf_life=shelf
            ):
                if not everywhere and int(store.location.id) not in scope.allowed_location_ids:
                    continue
                own = _held_at(holds, int(store.location.id))
                sources.append(
                    {
                        "location_id": store.location.public_id,
                        "location_name": store.location.location_name,
                        "covers_all": all(store.available[p] + own.get(p, 0) >= qty for p, qty in wanted.items()),
                        "available": sum(min(store.available[p] + own.get(p, 0), qty) for p, qty in wanted.items()),
                        "is_agreed_source": int(store.location.id) == int(order.source_location_id or 0),
                    }
                )
    promised = _utc(order.promised_ready_at) if order.promised_ready_at else None
    return {
        "lines": lines,
        "transfers": transfers,
        "sources": sources,
        "schedule_overdue": bool(
            promised and promised < now and order.order_status == "CONFIRMED" and order.fulfillment_status in (*WAITING_STATUS.values(), "PREPARING")
        ),
    }
