"""How long the stock of each store lasts, counted per product at a store and never as a chain-wide total.

A chain total hides the store that is about to run out behind the stock of the warehouse.
"""

from __future__ import annotations

from collections.abc import Collection

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.advisor.schemas import AdvisorCoverBucketItem
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.branch_stock import BranchStock, StockPlace, load_branch_stock
from app.modules.organization.access import UserLocationScope
from app.modules.products.models import Product

# (key, label, upper bound in days, exclusive); None = no bound
_BUCKETS: tuple[tuple[str, str, float | None], ...] = (
    ("UNDER_7", "Dưới 7 ngày", 7),
    ("DAYS_7_14", "7–14 ngày", 14),
    ("DAYS_14_30", "14–30 ngày", 30),
    ("DAYS_30_60", "30–60 ngày", 60),
    ("OVER_60", "Trên 60 ngày", None),
)


def stores_in_view(
    session: Session, *, source_namespace: str, scope: UserLocationScope, location_pk: int | None
) -> tuple[BranchStock, list[StockPlace]]:
    stock = load_branch_stock(session, source_namespace=source_namespace, scope=scope)
    return stock, [place for place in stock.stores if location_pk is None or place.pk == location_pk]


def short_product_pks(
    stock: BranchStock, places: Collection[StockPlace], products: Collection[Product]
) -> set[int]:
    """Products empty or at their minimum at one store or more: the same rule as the product list."""
    return {
        product.id
        for product in products
        if product.status == "ACTIVE"
        and any(stock.is_short(product.id, place, product_minimum=product.reorder_point) for place in places)
    }


def count_cover(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    stock: BranchStock,
    places: Collection[StockPlace],
    products: Collection[Product],
) -> tuple[list[AdvisorCoverBucketItem], int]:
    """(products at a store per stretch of days, how many of them sold nothing lately and so have no such number)."""
    # Here and not at the top: the decision rows import the advisor service, which imports this module
    from app.modules.recommendations.policy_rows import RECENT_DAYS, load_policy_data, load_store_sales

    policy = load_policy_data(session, settings=settings, current_user=current_user)
    sales = load_store_sales(policy)
    counts = {"EMPTY": 0, **{key: 0 for key, _, _ in _BUCKETS}}
    unsold = 0
    for product in products:
        if product.status != "ACTIVE":
            continue
        by_place = stock.units.get(product.id, {})
        for place in places:
            units = by_place.get(place.pk)
            if units is None:
                continue
            sold = sales.get((place.location_id, product.external_product_id), 0)
            if units <= 0:
                counts["EMPTY"] += 1
            elif sold <= 0:
                unsold += 1
            else:
                days = units * RECENT_DAYS / sold
                counts[next(key for key, _, limit in _BUCKETS if limit is None or days < limit)] += 1
    labels = {"EMPTY": "Đã hết", **{key: label for key, label, _ in _BUCKETS}}
    return (
        [AdvisorCoverBucketItem(key=key, label_vi=labels[key], count=count) for key, count in counts.items()],
        unsold,
    )
