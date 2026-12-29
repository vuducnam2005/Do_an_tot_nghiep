"""One set of cost rules for every stock move, whatever the channel (counter, online, return, supplier, transfer).

Method: weighted average of the units whose purchase cost is proven. A stock balance keeps two numbers for them:
how many units (`verified_costed_quantity`) and how much money (`verified_cost_pool_amount`).

Functions here only calculate, from a balance the caller has already locked. The ledger writer
(`_append_ledger_and_apply_balance`) applies the result, so quantity, money and ledger row always change together,
and the ledger row links the result to its document.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP

from app.modules.inventory.models import StockBalance

ZERO = Decimal("0.00")
_CENT = Decimal("0.01")
_UNIT = Decimal("0.0001")
_DONG = Decimal("1")

VERIFIED = "VERIFIED_RECEIPT_COST"
UNVERIFIED = "UNVERIFIED_OPENING_COST"
NO_COST = "NOT_APPLICABLE_NO_COST"

SALE_VERIFIED = "VERIFIED_WEIGHTED_AVG"
SALE_PARTIAL = "PARTIAL_OPENING_UNVERIFIED"
SALE_UNVERIFIED = "UNVERIFIED_OPENING_ONLY"


def _round(value: Decimal, step: Decimal) -> Decimal:
    return value.quantize(step, rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class StockValuation:
    """What one stock move does to the proven cost of a balance. Quantities are base units, never packs."""

    quantity: int
    verified_quantity: int = 0  # part of `quantity` with a proven cost
    value: Decimal = ZERO  # money entering or leaving stock for that part
    unit_cost: Decimal | None = None  # per proven base unit
    status: str = NO_COST  # wording of the stock ledger
    difference: Decimal = ZERO  # `value` minus the amount on the document (cost of goods sold, supplier credit)
    replaces_latest_cost: bool = True


@dataclass(frozen=True)
class SaleValuation:
    """Cost of goods sold for one line. `cost_of_goods` stays None unless every unit has a proven cost."""

    stock: StockValuation
    status: str
    cost_of_goods: Decimal | None = None


def _share(balance: StockBalance, verified_quantity: int) -> tuple[Decimal, Decimal | None]:
    """(money, average unit cost) of some proven units. The last units take all the money that is left."""
    held, pool = int(balance.verified_costed_quantity or 0), Decimal(balance.verified_cost_pool_amount or ZERO)
    if verified_quantity <= 0 or held <= 0:
        return ZERO, None
    value = pool if verified_quantity == held else _round(pool * verified_quantity / held, _CENT)
    return value, _round(pool / held, _UNIT)


def value_sale(balance: StockBalance, quantity: int) -> SaleValuation:
    """Goods sold. Units without a proven cost leave first, and the sale's cost stays unknown while any is on hand."""
    on_hand, held = int(balance.on_hand_quantity), int(balance.verified_costed_quantity or 0)
    if held <= 0:
        return SaleValuation(StockValuation(quantity, status=UNVERIFIED), SALE_UNVERIFIED)
    if held != on_hand:
        taken = max(0, held - (on_hand - quantity))
        value, _ = _share(balance, taken)
        return SaleValuation(StockValuation(quantity, taken, value, status=UNVERIFIED), SALE_PARTIAL)

    pool = Decimal(balance.verified_cost_pool_amount or ZERO)
    cost = _round(pool * quantity / held, _DONG)
    # Sales are booked in whole dong. A fraction left behind by the last unit goes to `difference`, not into thin air.
    value = pool if quantity == held else min(pool, _round(cost, _CENT))
    unit_cost = _round(pool / held, _UNIT)
    return SaleValuation(
        StockValuation(quantity, quantity, value, unit_cost, VERIFIED, difference=value - cost), SALE_VERIFIED, cost
    )


def value_proportional_issue(balance: StockBalance, quantity: int) -> StockValuation:
    """Transfer, stocktake loss or write-off: proven and unproven units leave in the ratio they are held."""
    on_hand, held = int(balance.on_hand_quantity), int(balance.verified_costed_quantity or 0)
    if quantity <= 0 or on_hand <= 0 or held <= 0:
        return StockValuation(quantity)
    taken = min(quantity, held)
    if held < on_hand:
        share = int(_round(Decimal(held) * quantity / on_hand, _DONG))
        taken = min(held, max(share, held - (on_hand - quantity)))
    if taken <= 0:
        return StockValuation(quantity, status=UNVERIFIED)
    value, unit_cost = _share(balance, taken)
    return StockValuation(quantity, taken, value, unit_cost, VERIFIED)


def value_reversal_out(balance: StockBalance, quantity: int) -> StockValuation:
    """Undo a stock increase that had no proven cost: proven units are touched only when nothing else is left."""
    held = int(balance.verified_costed_quantity or 0)
    taken = max(0, held - (int(balance.on_hand_quantity) - quantity))
    value, unit_cost = _share(balance, taken)
    return StockValuation(quantity, taken, value, unit_cost, VERIFIED if taken else NO_COST)


def value_supplier_return(balance: StockBalance, quantity: int, credit: Decimal) -> StockValuation:
    """Goods sent back to a supplier leave stock at the average cost; the supplier credits the receipt price.

    The two amounts differ once other receipts were mixed in. `difference` keeps that amount on the ledger row.
    """
    taken = min(quantity, int(balance.verified_costed_quantity or 0))
    value, unit_cost = _share(balance, taken)
    return StockValuation(quantity, taken, value, unit_cost, VERIFIED if taken else UNVERIFIED, value - credit)


def value_receipt(
    quantity: int, unit_cost: Decimal, *, verified_quantity: int | None = None, value: Decimal | None = None
) -> StockValuation:
    """Goods arriving with a proven cost. Pass `value` when the document total is known; it wins over the unit cost."""
    taken = quantity if verified_quantity is None else verified_quantity
    if value is None:
        value = _round(taken * _round(unit_cost, _CENT), _CENT)
    return StockValuation(quantity, taken, value, unit_cost, VERIFIED)


def value_declared(quantity: int, unit_cost: Decimal) -> StockValuation:
    """Units already on hand get a cost from a document. No goods move, and the latest purchase price stays."""
    return StockValuation(0, quantity, _round(quantity * unit_cost, _CENT), unit_cost, VERIFIED, replaces_latest_cost=False)


def value_declaration_undone(quantity: int, value: Decimal) -> StockValuation:
    """Take a declared cost out again, exactly as much as it brought in."""
    return StockValuation(0, -quantity, -value, status=UNVERIFIED)


def cumulative_share(total: Decimal, whole: int, already: int, quantity: int, step: Decimal = _DONG) -> Decimal:
    """Part of `total` for the next `quantity` of `whole` units; the parts always add up to exactly `total`."""
    return _round(total * (already + quantity) / whole, step) - _round(total * already / whole, step)


def value_customer_return(quantity: int, unit_cost: Decimal | None, returned_cost: Decimal | None) -> StockValuation:
    """Sellable goods come back at the cost that left with them, never at today's cost."""
    if unit_cost is None or returned_cost is None:
        return StockValuation(quantity, status=UNVERIFIED)
    return StockValuation(quantity, quantity, returned_cost, unit_cost, VERIFIED, replaces_latest_cost=False)
