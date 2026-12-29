"""The one place that answers "what does this exact pack cost?" for every channel.

Order (unchanged from PRODUCT-57): branch list -> channel list -> chain list -> pack's own price -> product price.
A list row or product price without a variant is the price of ONE BASE UNIT. It applies to a variant only when that
variant is sold by the same base unit; a pack without its own price is UNSET and is never multiplied or guessed.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.modules.products.models import (
    Product,
    ProductPriceList,
    ProductPriceListItem,
    ProductVariant,
)

VIETNAM_TZ = timezone(timedelta(hours=7))
ONLINE_CHANNEL = "ONLINE_STOREFRONT"
_LIST_SCOPES = (
    ("LOCATION", "LOCATION_PRICE_LIST"),
    ("CHANNEL", "CHANNEL_PRICE_LIST"),
    ("GLOBAL", "GLOBAL_PRICE_LIST"),
)


def vietnam_today() -> date:
    return datetime.now(timezone.utc).astimezone(VIETNAM_TZ).date()


@dataclass(frozen=True)
class ResolvedPrice:
    amount: Decimal | None
    source: str
    currency: str
    list_name: str | None = None
    effective_from: date | None = None
    effective_to: date | None = None


def same_unit(left: str | None, right: str | None) -> bool:
    return " ".join((left or "").split()).casefold() == " ".join((right or "").split()).casefold()


def pack_factor(variant: ProductVariant | None) -> int | None:
    """Base units in one sold unit, or None when the stored factor is not a whole number of at least 1."""
    if variant is None:
        return 1
    factor = Decimal(variant.unit_conversion_factor)
    return int(factor) if factor >= 1 and factor == factor.to_integral_value() else None


def is_sold_in_base_unit(product: Product, variant: ProductVariant | None) -> bool:
    if variant is None:
        return True
    return pack_factor(variant) == 1 and (
        not (variant.selling_unit or "").strip()
        or not (product.unit or "").strip()
        or same_unit(variant.selling_unit, product.unit)
    )


def pack_title(product: Product, variant: ProductVariant | None) -> str:
    if variant is None:
        return f"Sản phẩm '{product.product_name}'"
    return f"Quy cách '{variant.variant_name}' của sản phẩm '{product.product_name}'"


def missing_price_message(product: Product, variant: ProductVariant | None) -> str:
    return f"{pack_title(product, variant)} chưa có giá bán nên chưa thể bán."


def invalid_factor_message(product: Product, variant: ProductVariant | None) -> str:
    return f"{pack_title(product, variant)} có số lượng quy đổi chưa phải số nguyên nên chưa thể bán."


def quantity_label(
    quantity: int,
    *,
    unit: str | None,
    factor: int = 1,
    base_unit: str | None = None,
    pack_spec: str | None = None,
) -> str:
    """'2 thùng 24 chai' for a pack, '1 combo 2 hộp' for a pack sold under its own code, else '3 chai'."""
    sold = (unit or base_unit or "đơn vị").strip().lower() or "đơn vị"
    if factor > 1:
        return f"{quantity} {sold} {factor} {(base_unit or 'đơn vị').strip().lower()}"
    spec = (pack_spec or "").strip()
    if spec.lower().startswith(f"{sold} "):
        return f"{quantity} {sold}{spec[len(sold):]}"
    return f"{quantity} {sold}"


def base_quantity_label(quantity: int, *, factor: int, base_unit: str | None) -> str | None:
    if factor <= 1:
        return None
    return f"{quantity * factor:,}".replace(",", ".") + f" {(base_unit or 'đơn vị').strip().lower()}"


class PriceBook:
    """Price-list rows valid on one day for a set of products, answered in memory."""

    def __init__(self, rows: Iterable[tuple[ProductPriceListItem, ProductPriceList]]) -> None:
        self._rows: dict[int, list[tuple[ProductPriceListItem, ProductPriceList]]] = {}
        for item, price_list in rows:
            self._rows.setdefault(int(item.product_id), []).append((item, price_list))

    def locations(self, product: Product) -> set[int]:
        """Branches that have their own list for this product (so others can share the chain answer)."""
        return {int(pl.location_id) for _item, pl in self._rows.get(int(product.id), ()) if pl.location_id is not None}

    def channels(self, product: Product) -> set[str]:
        return {str(pl.channel) for _item, pl in self._rows.get(int(product.id), ()) if pl.channel is not None}

    def resolve(
        self,
        product: Product,
        variant: ProductVariant | None = None,
        *,
        location_db_id: int | None = None,
        channel: str | None = None,
    ) -> ResolvedPrice:
        base_unit = is_sold_in_base_unit(product, variant)
        variant_db_id = int(variant.id) if variant is not None else None
        for scope, source in _LIST_SCOPES:
            matches = [
                (item, pl)
                for item, pl in self._rows.get(int(product.id), ())
                if pl.scope_type == scope
                and (scope != "LOCATION" or (location_db_id is not None and pl.location_id == location_db_id))
                and (scope != "CHANNEL" or (channel is not None and pl.channel == channel))
                and pl.currency == product.currency
                and (item.variant_id == variant_db_id or (item.variant_id is None and base_unit))
            ]
            if matches:
                item, pl = min(
                    matches,
                    key=lambda m: (m[0].variant_id != variant_db_id, -m[0].effective_from.toordinal(), -m[0].id),
                )
                return ResolvedPrice(
                    amount=Decimal(item.unit_price),
                    source=source,
                    currency=pl.currency,
                    list_name=pl.price_list_name,
                    effective_from=item.effective_from,
                    effective_to=item.effective_to,
                )
        if variant is not None and variant.selling_price is not None:
            return ResolvedPrice(Decimal(variant.selling_price), "VARIANT_BASE", variant.currency)
        if base_unit and product.selling_price is not None:
            return ResolvedPrice(Decimal(product.selling_price), "PRODUCT_BASE", product.currency)
        return ResolvedPrice(None, "UNSET", product.currency)


def load_price_book(
    session: Session,
    *,
    source_namespace: str,
    product_ids: Iterable[int] | None = None,
    effective_on: date | None = None,
) -> PriceBook:
    """Load active list rows for the day (Vietnam today by default); product_ids=None loads the whole catalogue."""
    on = effective_on or vietnam_today()
    stmt = (
        select(ProductPriceListItem, ProductPriceList)
        .join(ProductPriceList, ProductPriceList.id == ProductPriceListItem.price_list_id)
        .where(
            ProductPriceListItem.source_namespace == source_namespace,
            ProductPriceList.is_active.is_(True),
            ProductPriceListItem.effective_from <= on,
            or_(ProductPriceListItem.effective_to.is_(None), ProductPriceListItem.effective_to >= on),
        )
    )
    if product_ids is not None:
        ids = sorted({int(pid) for pid in product_ids})
        if not ids:
            return PriceBook(())
        stmt = stmt.where(ProductPriceListItem.product_id.in_(ids))
    return PriceBook((item, pl) for item, pl in session.execute(stmt).all())
