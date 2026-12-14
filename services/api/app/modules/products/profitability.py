"""Single Source of Truth for product cost, selling price, gross profit, and margin classification (V5-P2)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Literal

from app.modules.auth.schemas import AuthUserPublic

MarginBand = Literal[
    "LOSS",
    "LOW_MARGIN",
    "HEALTHY_MARGIN",
    "HIGH_MARGIN",
    "MISSING_COST",
]
MarginBandFilter = Literal[
    "ALL",
    "LOSS",
    "LOW_MARGIN",
    "HEALTHY_MARGIN",
    "HIGH_MARGIN",
    "MISSING_COST",
]
CostVisibility = Literal["VISIBLE", "RESTRICTED"]

LOW_MARGIN_THRESHOLD_PCT = Decimal("15")
HIGH_MARGIN_THRESHOLD_PCT = Decimal("30")


@dataclass(frozen=True)
class ProductProfitability:
    """Exact Decimal-computed unit profitability and margin classification."""

    unit_profit: Decimal | None
    gross_margin_pct: Decimal | None
    markup_pct: Decimal | None
    margin_band: MarginBand


def compute_product_profitability(
    selling_price: Decimal | None,
    cost_price: Decimal | None,
) -> ProductProfitability:
    """Compute exact unit profit, gross margin %, markup %, and margin band without float drift.

    Never coerces NULL cost_price or selling_price into 0.
    """
    if selling_price is None or cost_price is None:
        return ProductProfitability(
            unit_profit=None,
            gross_margin_pct=None,
            markup_pct=None,
            margin_band="MISSING_COST",
        )

    unit_profit = (selling_price - cost_price).quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP,
    )
    gross_margin_pct: Decimal | None = (
        ((unit_profit * Decimal(100)) / selling_price).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        if selling_price > 0
        else None
    )
    markup_pct: Decimal | None = (
        ((unit_profit * Decimal(100)) / cost_price).quantize(
            Decimal("0.01"),
            rounding=ROUND_HALF_UP,
        )
        if cost_price > 0
        else None
    )

    if unit_profit < 0:
        band: MarginBand = "LOSS"
    elif gross_margin_pct is None or gross_margin_pct < LOW_MARGIN_THRESHOLD_PCT:
        band = "LOW_MARGIN"
    elif gross_margin_pct < HIGH_MARGIN_THRESHOLD_PCT:
        band = "HEALTHY_MARGIN"
    else:
        band = "HIGH_MARGIN"

    return ProductProfitability(
        unit_profit=unit_profit,
        gross_margin_pct=gross_margin_pct,
        markup_pct=markup_pct,
        margin_band=band,
    )


def user_can_view_cost(current_user: AuthUserPublic | None) -> bool:
    """Return True if caller is permitted to read product cost prices and profitability."""
    if current_user is None:
        return True
    if current_user.is_admin:
        return True
    return "finance:view_cost" in current_user.permissions


def format_signed_decimal_amount(value: Decimal | int | None) -> str | None:
    """Serialize signed Decimal VND without scientific notation (preserves negative profit)."""
    if value is None:
        return None
    if isinstance(value, int):
        return str(value)
    quantized = value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if quantized == quantized.to_integral_value():
        return str(quantized.to_integral_value())
    return format(quantized.normalize(), "f")
