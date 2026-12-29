"""Single Source of Truth for product cost, selling price, gross profit, and margin classification (V5-P2)."""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from functools import wraps
from typing import Any, Literal, TypeVar

from pydantic import BaseModel

from app.modules.auth.schemas import AuthUserPublic

T = TypeVar("T")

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


# Response fields that reveal what goods cost the business, or let a reader work it out from the revenue.
COST_FIELDS = frozenset(
    {
        # counter sale and customer return
        "verified_unit_cost_at_issue",
        "verified_unit_cost_base_at_issue",
        "verified_cogs_amount_at_issue",
        "original_unit_cost_base",
        "original_line_cost_amount",
        "restocked_cogs_reversed_amount",
        "damaged_return_cost_amount",
        "verified_restocked_cogs_reversed_amount",
        "verified_damaged_cost_amount",
        # published figures after customer returns
        "cogs_after_returns",
        "gross_profit_after_returns",
        # branch performance
        "cogs",
        "gross_profit",
        "gross_margin_pct",
        "profit_share_pct",
        "total_cogs",
        "total_gross_profit",
        "overall_gross_margin_pct",
        # profit report and stock value
        "verified_gross_cogs_issued_vnd",
        "verified_restock_cogs_reversed_vnd",
        "verified_damaged_return_cost_vnd",
        "verified_net_cogs_vnd",
        "verified_gross_profit_vnd",
        "verified_gross_margin_pct",
        "total_net_cogs_vnd",
        "total_gross_profit_vnd",
        "total_gross_margin_pct",
        "weighted_avg_verified_unit_cost",
        "verified_pool_value_vnd",
        "verified_inventory_value_vnd",
        "total_inventory_value_vnd",
        "reference_catalog_cost",
        # purchasing
        "reference_cost_price",
        "preferred_contract_unit_cost",
        "contract_unit_price",
        "contract_base_unit_cost",
        "po_unit_price_purchase",
        "po_unit_cost_base",
        "po_unit_cost_base_snapshot",
        "line_ordered_amount",
        "total_ordered_amount",
        "total_received_actual_amount",
        "actual_unit_price_purchase",
        "landed_extra_cost_amount",
        "actual_unit_cost_base",
        "actual_line_total_cost",
        "total_actual_cost_amount",
        "paid_amount_vnd",
        "returned_credit_amount_vnd",
        "remaining_payable_vnd",
        "unit_cost_base",
        "reversed_cost_amount",
        "inventory_value_amount",
        "cost_difference_amount",
        "total_reversed_cost_amount",
        "total_inventory_value_amount",
        "total_cost_difference_amount",
        "line_total_cost_delta",
        "weighted_avg_verified_cost_after",
        "verified_cost_pool_after",
        # replenishment proposals
        "verified_weighted_avg_base_cost_vnd",
        "estimated_buy_cost_vnd",
        "effective_buy_cost_vnd",
        "estimated_total_buy_cost_vnd",
        "contract_purchase_unit_price_vnd",
        "total_ordered_amount_vnd",
        "budget_remaining_vnd",
        "budget_utilization_pct",
        # simulation inputs
        "verified_unit_cost_vnd",
        "declared_unit_cost_vnd",
    }
)

# Amounts written into saved sentences sit inside this bracket, so they can be taken out for people who may not see cost.
_COST_NOTE = re.compile(r"\[Số liệu giá vốn: [^\]]*\]")
_COST_NOTE_HIDDEN = "[Số liệu giá vốn: không có quyền xem]"


def cost_note(text: str) -> str:
    """Wrap an amount that reveals cost or profit before saving it in a sentence other roles can read."""
    return f"[Số liệu giá vốn: {text}]"


def _blank_cost_fields(node: object) -> None:
    if isinstance(node, (list, tuple)):
        for index, part in enumerate(node):
            if isinstance(part, str):
                if isinstance(node, list) and _COST_NOTE.search(part):
                    node[index] = _COST_NOTE.sub(_COST_NOTE_HIDDEN, part)
            else:
                _blank_cost_fields(part)
    elif isinstance(node, BaseModel):
        for name in type(node).model_fields:
            value = getattr(node, name)
            if name in COST_FIELDS:
                setattr(node, name, None)
            elif isinstance(value, str):
                if _COST_NOTE.search(value):
                    setattr(node, name, _COST_NOTE.sub(_COST_NOTE_HIDDEN, value))
            else:
                _blank_cost_fields(value)


def hide_cost(current_user: AuthUserPublic, result: T) -> T:
    """Take cost fields and cost notes out of a response unless `current_user` may view cost."""
    if not user_can_view_cost(current_user):
        _blank_cost_fields(result)
    return result


def hide_cost_without_permission(service: Callable[..., T]) -> Callable[..., T]:
    """Blank `COST_FIELDS` in what a service returns unless its `current_user` may view cost.

    Applied to services, not routes, so dashboards, exports and AI tools that reuse them follow the same rule.
    """

    @wraps(service)
    def guarded(*args: Any, **kwargs: Any) -> T:
        return hide_cost(kwargs["current_user"], service(*args, **kwargs))

    return guarded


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
