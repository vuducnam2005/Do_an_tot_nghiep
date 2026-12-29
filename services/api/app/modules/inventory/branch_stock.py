"""Sellable stock of each product at every store this account may see, next to the central warehouse."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
import re
import unicodedata

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.inventory.models import StockBalance
from app.modules.organization.access import UserLocationScope
from app.modules.organization.models import OrgLocation

_STORE_PREFIX_RE = re.compile(r"^(?:cơ sở|chi nhánh|cửa hàng|siêu thị)\s+", re.IGNORECASE)


def short_place_name(name: str) -> str:
    """Initials used where five stores share one table cell: "Cơ sở Phố Xốm" becomes "PX"."""
    plain = unicodedata.normalize("NFD", _STORE_PREFIX_RE.sub("", name).replace("Đ", "D").replace("đ", "d"))
    words = "".join(ch for ch in plain if not unicodedata.combining(ch)).split()
    return "".join(word[0] for word in words).upper() or name[:3].upper()


@dataclass(frozen=True)
class StockPlace:
    pk: int
    location_id: str
    code: str
    name: str

    @property
    def short_name(self) -> str:
        return short_place_name(self.name)


@dataclass
class BranchStock:
    stores: list[StockPlace] = field(default_factory=list)
    central: list[StockPlace] = field(default_factory=list)
    # {product pk: {location pk: sellable units}}; a missing pair means the place never stocked the product
    units: dict[int, dict[int, int]] = field(default_factory=dict)
    # The minimum a store set for itself, where it set one
    minimums: dict[tuple[int, int], int] = field(default_factory=dict)

    @property
    def central_name(self) -> str | None:
        return " + ".join(place.name for place in self.central) or None

    def at(self, product_pk: int, place: StockPlace) -> int:
        return self.units.get(product_pk, {}).get(place.pk, 0)

    def in_stores(self, product_pk: int) -> int:
        return sum(self.at(product_pk, place) for place in self.stores)

    def is_short(self, product_pk: int, place: StockPlace, *, product_minimum: int | None) -> bool:
        """Empty, or down to the minimum. A store that never stocked the product is not short of it."""
        units = self.units.get(product_pk, {}).get(place.pk)
        if units is None:
            return False
        return units <= max(self.minimums.get((product_pk, place.pk), 0), int(product_minimum or 0))

    def at_central(self, product_pk: int) -> int | None:
        return sum(self.at(product_pk, place) for place in self.central) if self.central else None


def load_branch_stock(
    session: Session,
    *,
    source_namespace: str,
    scope: UserLocationScope | None,
    product_pks: Sequence[int] | None = None,
) -> BranchStock:
    """A branch account gets its own stores plus the central warehouse, never another store."""
    # Here and not at the top: the stock ledger imports the product catalogue, which imports this module
    from app.modules.inventory.lot_flow import lot_stock_map, sellable_units

    if product_pks is not None and not product_pks:
        return BranchStock()
    limited = scope is not None and scope.enforced and not scope.has_all_access
    found = BranchStock()
    for pk, public_id, code, name, kind in session.execute(
        select(
            OrgLocation.id,
            OrgLocation.public_id,
            OrgLocation.location_code,
            OrgLocation.location_name,
            OrgLocation.location_type,
        )
        .where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.status == "ACTIVE",
            OrgLocation.is_system_unknown.is_(False),
            OrgLocation.location_type.in_(("STORE", "WAREHOUSE")),
        )
        .order_by(OrgLocation.location_code)
    ):
        place = StockPlace(int(pk), str(public_id), str(code), str(name))
        if kind == "WAREHOUSE":
            found.central.append(place)
        elif not limited or place.pk in scope.allowed_location_ids:  # type: ignore[union-attr]
            found.stores.append(place)
    place_pks = [place.pk for place in (*found.stores, *found.central)]
    if not place_pks:
        return found
    conditions = [StockBalance.source_namespace == source_namespace, StockBalance.location_id.in_(place_pks)]
    if product_pks is not None:
        conditions.append(StockBalance.product_id.in_(product_pks))
    lots = lot_stock_map(
        session, source_namespace=source_namespace, location_ids=place_pks, product_ids=product_pks
    )
    for balance in session.execute(
        select(
            StockBalance.product_id,
            StockBalance.location_id,
            StockBalance.on_hand_quantity,
            StockBalance.reserved_quantity,
            StockBalance.reorder_level,
        ).where(*conditions)
    ):
        product_pk, place_pk = int(balance.product_id), int(balance.location_id)
        found.units.setdefault(product_pk, {})[place_pk] = sellable_units(balance, lots)
        if balance.reorder_level is not None:
            found.minimums[(product_pk, place_pk)] = int(balance.reorder_level)
    return found
