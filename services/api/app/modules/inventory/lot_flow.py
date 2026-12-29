"""Which lots travel with a stock move, so a lot keeps its code and dates wherever the goods go.

`reconcile_lots_on_outbound_in_tx` decides which lots leave and writes a lot movement linked to the stock ledger row.
Functions here read those movements back and put the same lots into stock again at the place the goods arrive.
Goods whose lot nobody recorded stay without a lot: nothing here invents a code or a date.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta

from sqlalchemy import Date, case, func, literal, select
from sqlalchemy.orm import Session

from app.core.errors import AppServiceError, StockConflictError
from app.modules.inventory.lot_models import InventoryLot, InventoryLotMovement
from app.modules.inventory.lot_service import _gen_id, business_today_vn, classify_expiry_bucket
from app.modules.inventory.models import StockBalance, StockLedgerEntry, StockTransferLine, StockTransferLineLot

NO_LOT_NOTE = " (chưa rõ lô)"


@dataclass(frozen=True)
class LotShare:
    """Some units of one lot. `lot_id` is the row they came from, when there is one."""

    lot_code: str
    quantity: int
    manufactured_date: date | None = None
    expiry_date: date | None = None
    expiry_date_type: str = "NONE"
    quarantined: int = 0
    lot_id: int | None = None

    @classmethod
    def of(cls, lot: InventoryLot, quantity: int, quarantined: int = 0) -> LotShare:
        return cls(
            lot.lot_code, quantity, lot.manufactured_date, lot.expiry_date, lot.expiry_date_type, quarantined, lot.id
        )


@dataclass(frozen=True)
class LotStock:
    """How much of a balance cannot be sold because of its lots, and how much has no lot at all."""

    expired: int = 0
    quarantined: int = 0
    tracked: int = 0

    @property
    def blocked(self) -> int:
        return self.expired + self.quarantined

    def usable(self, on_hand: int) -> int:
        """In stock, not expired, not in quarantine - whether or not someone holds it."""
        return max(0, min(on_hand, max(on_hand, self.tracked) - self.blocked))

    def sellable(self, on_hand: int, reserved: int) -> int:
        """The one formula for "can be sold": usable and not reserved."""
        return max(0, self.usable(on_hand) - max(0, reserved))


_NO_LOTS = LotStock()


def sellable_units(balance: StockBalance | None, lots: dict[tuple[int, int], LotStock]) -> int:
    """Units of this balance that can be sold or sent on; `lots` comes from `lot_stock_map`."""
    if balance is None:
        return 0
    of_balance = lots.get((balance.location_id, balance.product_id), _NO_LOTS)
    return of_balance.sellable(int(balance.on_hand_quantity), int(balance.reserved_quantity))


def lot_stock_map(
    session: Session,
    *,
    source_namespace: str,
    location_ids: Sequence[int] | None = None,
    product_ids: Sequence[int] | None = None,
    today: date | None = None,
    min_shelf_life_by_product: dict[int, int] | None = None,
) -> dict[tuple[int, int], LotStock]:
    """{(location, product): LotStock}. A unit that is both expired and quarantined counts as expired.

    Goods can be sold until the end of their expiry date, Vietnam time. A product with a minimum shelf life must have
    at least that many days left; goods with fewer days count as expired.
    """
    today = today or business_today_vn()
    earliest = {int(p): today + timedelta(days=int(d)) for p, d in (min_shelf_life_by_product or {}).items() if d and d > 0}
    expired = InventoryLot.expiry_date < (
        case(earliest, value=InventoryLot.product_id, else_=literal(today, Date)) if earliest else today
    )
    quarantined = case(
        (expired, 0),
        (InventoryLot.status.in_(("QUARANTINED", "EXPIRED_BLOCKED")), InventoryLot.remaining_quantity),
        else_=InventoryLot.quarantined_quantity,
    )
    query = select(
        InventoryLot.location_id,
        InventoryLot.product_id,
        func.sum(case((expired, InventoryLot.remaining_quantity), else_=0)),
        func.sum(quarantined),
        func.sum(InventoryLot.remaining_quantity),
    ).where(InventoryLot.source_namespace == source_namespace, InventoryLot.remaining_quantity > 0)
    if location_ids:
        query = query.where(InventoryLot.location_id.in_(list(location_ids)))
    if product_ids:
        query = query.where(InventoryLot.product_id.in_(list(product_ids)))
    return {
        (int(loc), int(product)): LotStock(int(late), int(held), int(total))
        for loc, product, late, held, total in session.execute(
            query.group_by(InventoryLot.location_id, InventoryLot.product_id)
        )
    }


def lots_moved_by(
    session: Session, entry_ids: Iterable[int], *, movement_types: Sequence[str] | None = None
) -> dict[int, list[LotShare]]:
    """{ledger entry: lots it moved}, as positive quantities, in the order they were taken."""
    ids = sorted(set(entry_ids))
    if not ids:
        return {}
    query = (
        select(InventoryLotMovement, InventoryLot)
        .join(InventoryLot, InventoryLot.id == InventoryLotMovement.lot_id)
        .where(InventoryLotMovement.stock_ledger_entry_id.in_(ids))
        .order_by(InventoryLotMovement.id)
    )
    if movement_types:
        query = query.where(InventoryLotMovement.movement_type.in_(list(movement_types)))
    found: dict[int, dict[int, LotShare]] = defaultdict(dict)
    for move, lot in session.execute(query):
        shares = found[int(move.stock_ledger_entry_id)]
        before = shares.get(lot.id) or LotShare.of(lot, 0)
        shares[lot.id] = replace(
            before,
            quantity=before.quantity + abs(int(move.quantity_delta)),
            quarantined=before.quarantined + abs(int(move.quarantined_delta)),
        )
    return {entry_id: list(shares.values()) for entry_id, shares in found.items()}


def find_lot(session: Session, *, balance: StockBalance, lot_code: str) -> InventoryLot | None:
    """The lot with this code for the same product at the same place. A code alone never identifies a lot."""
    return session.scalar(
        select(InventoryLot)
        .where(
            InventoryLot.source_namespace == balance.source_namespace,
            InventoryLot.location_id == balance.location_id,
            InventoryLot.product_id == balance.product_id,
            func.lower(InventoryLot.lot_code) == lot_code.lower(),
        )
        .order_by(InventoryLot.id)
        .limit(1)
        .with_for_update()
        .execution_options(populate_existing=True)
    )


def _same_dates(lot: InventoryLot, share: LotShare) -> bool:
    made = (lot.manufactured_date, share.manufactured_date)
    return (lot.expiry_date, lot.expiry_date_type) == (share.expiry_date, share.expiry_date_type) and (
        None in made or made[0] == made[1]
    )


def require_same_dates(session: Session, *, balance: StockBalance, share: LotShare, place: str) -> InventoryLot | None:
    """Refuse to mix goods under one code when the dates differ: one of the two would get a wrong expiry."""
    lot = find_lot(session, balance=balance, lot_code=share.lot_code)
    if lot is not None and not _same_dates(lot, share):
        known = lot.expiry_date.strftime("%d/%m/%Y") if lot.expiry_date else "chưa có hạn"
        raise StockConflictError(
            f"Lô '{share.lot_code}' tại {place} đang ghi hạn dùng {known} hoặc ngày sản xuất khác. "
            "Hãy kiểm tra lại nhãn hàng, hoặc dùng mã lô khác để không trộn hai hạn dùng.",
            error_code="LOT_DATES_CONFLICT",
        )
    return lot


def add_lots_in_tx(
    session: Session,
    *,
    balance: StockBalance,
    entry: StockLedgerEntry,
    shares: Iterable[LotShare],
    movement_type: str,
    source_type: str,
    place: str,
    actor_user_id: int | None,
    now: datetime,
) -> None:
    """Put these lots into stock with the ledger row that brought the goods. The caller has locked the balance."""
    session.flush()  # the ledger row needs its id
    for share in shares:
        if share.quantity <= 0:
            continue
        lot = require_same_dates(session, balance=balance, share=share, place=place)
        if lot is None:
            lot = InventoryLot(
                public_id=_gen_id("lot"),
                source_namespace=balance.source_namespace,
                location_id=balance.location_id,
                product_id=balance.product_id,
                lot_code=share.lot_code,
                manufactured_date=share.manufactured_date,
                expiry_date=share.expiry_date,
                expiry_date_type=share.expiry_date_type,
                received_date=business_today_vn(now),
                initial_quantity=0,
                remaining_quantity=0,
                quarantined_quantity=0,
                status="ACTIVE",
                source_type=source_type,
                source_ref_id=entry.reference_doc_id,
                note=f"Theo chứng từ {entry.reference_code}",
                created_by_user_id=actor_user_id,
                created_at=now,
            )
            session.add(lot)
        elif lot.status == "DEPLETED":
            lot.status = "ACTIVE"
        if share.lot_id != lot.id:  # goods coming home were already counted in the first quantity
            lot.initial_quantity += share.quantity
        lot.manufactured_date = lot.manufactured_date or share.manufactured_date
        lot.remaining_quantity += share.quantity
        lot.quarantined_quantity += share.quarantined
        lot.updated_by_user_id = actor_user_id
        lot.updated_at = now
        session.flush()
        session.add(
            InventoryLotMovement(
                public_id=_gen_id("lmv"),
                source_namespace=balance.source_namespace,
                lot_id=lot.id,
                stock_ledger_entry_id=entry.id,
                movement_type=movement_type,
                quantity_delta=share.quantity,
                quarantined_delta=share.quarantined,
                remaining_after=lot.remaining_quantity,
                actor_user_id=actor_user_id,
                note=f"Theo chứng từ {entry.reference_code}",
                created_at=now,
            )
        )
    session.flush()


# --- Transfers ---------------------------------------------------------------------------------


def lot_label(lot: InventoryLot | StockTransferLineLot, today: date) -> dict[str, object]:
    """Code, dates and how close the expiry is, for a screen."""
    bucket, days = classify_expiry_bucket(lot.expiry_date, today)
    return {
        "lot_code": lot.lot_code,
        "manufactured_date": lot.manufactured_date,
        "expiry_date": lot.expiry_date,
        "expiry_date_type": lot.expiry_date_type,
        "expiry_bucket": bucket,
        "days_until_expiry": days,
    }


def lots_that_may_leave(session: Session, *, source_namespace: str, location_id: int, product_ids: Sequence[int]) -> dict[int, list[InventoryLot]]:
    """Healthy lots per product, the first to expire first: the same order the outbound allocation uses."""
    found: dict[int, list[InventoryLot]] = defaultdict(list)
    for lot in session.scalars(
        select(InventoryLot)
        .where(
            InventoryLot.source_namespace == source_namespace,
            InventoryLot.location_id == location_id,
            InventoryLot.product_id.in_(list(product_ids)),
            InventoryLot.status == "ACTIVE",
            InventoryLot.remaining_quantity > InventoryLot.quarantined_quantity,
            (InventoryLot.expiry_date.is_(None)) | (InventoryLot.expiry_date >= business_today_vn()),
        )
        .order_by(InventoryLot.expiry_date.asc().nulls_last(), InventoryLot.received_date, InventoryLot.id)
    ):
        found[int(lot.product_id)].append(lot)
    return found


def in_transit(part: StockTransferLineLot) -> int:
    return int(part.dispatched_qty) - int(part.received_qty) - int(part.returned_to_source_qty) - int(part.transit_loss_qty)


def line_in_transit(line: StockTransferLine) -> int:
    return int(line.dispatched_qty) - int(line.received_qty) - int(line.returned_to_source_qty) - int(line.transit_loss_qty)


@dataclass(frozen=True)
class ArrivedPart:
    """What happened to one lot of a transfer line in this receipt. `part` is None for goods without a lot."""

    part: StockTransferLineLot | None
    received: int
    missing: int


def split_arrival(
    line: StockTransferLine,
    *,
    product_name: str,
    received: int,
    missing: int,
    chosen: Sequence[tuple[int | None, int, int]] | None,
) -> list[ArrivedPart]:
    """Decide which lots arrived. When it is not certain, ask the person holding the goods instead of guessing.

    `chosen` holds (source lot id, received, missing) as typed by staff.
    """
    parts = {int(p.source_lot_id): p for p in line.lots if in_transit(p) > 0}
    without_lot = max(0, line_in_transit(line) - sum(in_transit(p) for p in parts.values()))
    if chosen is None:
        kinds: list[StockTransferLineLot | None] = [*parts.values(), *([None] if without_lot else [])]
        if len(kinds) == 1:
            return [ArrivedPart(kinds[0], received, missing)]
        everything = received + missing == line_in_transit(line) and 0 in (received, missing)
        if not everything:
            raise AppServiceError(
                422,
                "TRANSFER_LOT_SPLIT_REQUIRED",
                f"'{product_name}' đang chuyển theo nhiều lô. Vui lòng nhập số lượng nhận của từng lô.",
            )
        return [
            ArrivedPart(kind, *((n, 0) if received else (0, n)))
            for kind, n in ((k, in_transit(k) if k is not None else without_lot) for k in kinds)
        ]

    if (sum(c[1] for c in chosen), sum(c[2] for c in chosen)) != (received, missing) or len({c[0] for c in chosen}) != len(chosen):
        raise AppServiceError(
            422, "LOT_ALLOCATION_TOTAL_MISMATCH", f"Tổng số lượng các lô của '{product_name}' chưa khớp với số lượng nhận."
        )
    result = []
    for lot_id, got, lost in chosen:
        part = parts.get(lot_id) if lot_id is not None else None
        left = in_transit(part) if part is not None else (without_lot if lot_id is None else 0)
        if got + lost > left:
            raise StockConflictError(
                f"Lô được chọn của '{product_name}' chỉ còn {left} đơn vị đang chuyển.", error_code="STOCK_TRANSFER_OVER_RECEIVE"
            )
        result.append(ArrivedPart(part, got, lost))
    return result


def arrived_shares(parts: Iterable[ArrivedPart], *, missing: bool, held_lots: set[int]) -> list[LotShare]:
    """The lots of one receipt as stock to add. A lot recalled at the sender while on the way arrives quarantined."""
    shares = []
    for item in parts:
        quantity = item.missing if missing else item.received
        if item.part is None or quantity <= 0:
            continue
        p = item.part
        held = quantity if int(p.source_lot_id) in held_lots else 0
        shares.append(
            LotShare(p.lot_code, quantity, p.manufactured_date, p.expiry_date, p.expiry_date_type, held, int(p.source_lot_id))
        )
    return shares


# --- Goods coming back from a customer -----------------------------------------------------------


def lots_sold_to_customer(
    session: Session, *, balance: StockBalance, sale_id: str, quantity: int
) -> list[LotShare] | None:
    """Lots a returned quantity belongs to; empty when the goods had no lot, None when the sale does not prove which.

    It is proven when every unit sold came from one lot, or when the whole sale comes back at once. A label at the
    receiving branch that disagrees is no reason to turn the customer away: the goods then go back without a lot.
    """
    entries = {
        int(row.id): -int(row.quantity_delta)
        for row in session.execute(
            select(StockLedgerEntry.id, StockLedgerEntry.quantity_delta).where(
                StockLedgerEntry.source_namespace == balance.source_namespace,
                StockLedgerEntry.reference_doc_type == "OPERATIONAL_SALE",
                StockLedgerEntry.reference_doc_id == sale_id,
                StockLedgerEntry.product_id == balance.product_id,
                StockLedgerEntry.movement_type == "SALE_ISSUE",
            )
        )
    }
    merged: dict[int, LotShare] = {}
    for shares in lots_moved_by(session, entries, movement_types=("FEFO_SALE_ALLOCATION",)).values():
        for share in shares:
            assert share.lot_id is not None
            earlier = merged.get(share.lot_id)
            merged[share.lot_id] = replace(share, quantity=share.quantity + (earlier.quantity if earlier else 0))
    sold = sum(entries.values())
    if not merged:
        return []
    shares = [replace(s, quarantined=0) for s in merged.values()]
    if sum(s.quantity for s in shares) != sold:
        return None
    if len(shares) == 1:
        shares = [replace(shares[0], quantity=quantity)]
    elif quantity != sold:
        return None
    for share in shares:
        lot = find_lot(session, balance=balance, lot_code=share.lot_code)
        if lot is not None and not _same_dates(lot, share):
            return None
    return shares


def take_back_in_tx(
    session: Session,
    *,
    balance: StockBalance,
    entry: StockLedgerEntry,
    sale_id: str,
    damaged: bool,
    actor_user_id: int | None,
    now: datetime,
) -> None:
    """Goods a customer brought back: into the lot they were sold from, damaged ones straight into quarantine."""
    quantity = int(entry.quantity_delta)
    shares = lots_sold_to_customer(session, balance=balance, sale_id=sale_id, quantity=quantity)
    if shares is None:
        entry.reason = entry.reason[: 500 - len(NO_LOT_NOTE)] + NO_LOT_NOTE
    if damaged:
        # Quarantine lives on a lot. Without a known one, the return document itself is the label.
        shares = shares or [LotShare(f"TRA-{entry.reference_doc_id[-12:].upper()}", quantity)]
        shares = [replace(s, quarantined=s.quantity) for s in shares]
    add_lots_in_tx(
        session,
        balance=balance,
        entry=entry,
        shares=shares or [],
        movement_type="LOT_RETURN_QUARANTINE" if damaged else "LOT_RETURN_RESTOCK",
        source_type="CUSTOMER_RETURN",
        place="kho nhận hàng trả",
        actor_user_id=actor_user_id,
        now=now,
    )
