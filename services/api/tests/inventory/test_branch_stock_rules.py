"""When a store counts as short of a product, and how its name is shortened in narrow cells."""

from __future__ import annotations

import pytest

from app.modules.inventory.branch_stock import BranchStock, StockPlace, short_place_name

STORE = StockPlace(pk=1, location_id="loc_1", code="CN1", name="Cơ sở Phố Xốm")
OTHER = StockPlace(pk=2, location_id="loc_2", code="CN2", name="Cơ sở Đại Mỗ")
CENTRAL = StockPlace(pk=9, location_id="loc_9", code="KHO", name="Kho trung tâm")


def test_short_means_empty_or_at_the_minimum_and_never_a_product_the_store_does_not_stock() -> None:
    stock = BranchStock(stores=[STORE, OTHER], central=[CENTRAL], units={7: {1: 10, 9: 500}}, minimums={(7, 1): 12})
    assert stock.is_short(7, STORE, product_minimum=None)
    assert stock.is_short(7, STORE, product_minimum=5)  # the store's own minimum is higher
    assert not stock.is_short(7, OTHER, product_minimum=50)
    del stock.minimums[(7, 1)]
    assert stock.is_short(7, STORE, product_minimum=10)
    assert not stock.is_short(7, STORE, product_minimum=9)
    stock.units[7][1] = 0
    assert stock.is_short(7, STORE, product_minimum=None)


def test_the_central_warehouse_is_kept_apart_from_the_stores() -> None:
    stock = BranchStock(stores=[STORE, OTHER], central=[CENTRAL], units={7: {1: 10, 2: 4, 9: 500}})
    assert stock.in_stores(7) == 14
    assert stock.at_central(7) == 500
    assert stock.at_central(8) == 0
    assert BranchStock(stores=[STORE]).at_central(7) is None  # no warehouse is not an empty warehouse


@pytest.mark.parametrize(
    ("name", "short"),
    [("Cơ sở Phố Xốm", "PX"), ("Chi nhánh Đại Mỗ", "DM"), ("Kho trung tâm", "KTT"), ("Cơ sở Hà Đông", "HD")],
)
def test_store_initials(name: str, short: str) -> None:
    assert short_place_name(name) == short
