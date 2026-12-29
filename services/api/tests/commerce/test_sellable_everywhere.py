"""W1-10 (INV-04): "how many can be sold" has one answer, on every screen and in every check.

A lot can be sold until the end of the day printed on it, counted in Vietnam time.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import select, text

from app.core import business_time
from app.core.business_time import VIETNAM_TZ
from app.core.errors import AppServiceError
from app.db.session import session_scope
from app.modules.commerce import reservation_service
from app.modules.commerce.reservation_service import compute_online_sellable_qty, lock_and_verify_sellable_stock_in_tx
from app.modules.inventory import lot_service
from app.modules.inventory import service as inventory_service
from app.modules.inventory.lot_service import business_today_vn
from app.modules.auth.models import AuthUser
from app.modules.auth.service import build_auth_user_public
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.product_recommender.service import _load_catalog_metadata
from app.modules.products.models import Product
from app.modules.recommendations.repository import load_inventory_decision_context
from app.modules.sales import operational_service
from app.modules.simulation.engine import _resolve_verified_cost_and_stock_summary
from app.modules.simulation.schemas import ScenarioScopeFilters
from tests.commerce.conftest import CommerceTestEnv
from tests.commerce.test_issue_costing import _book, _counter_payload, _receive, shop  # noqa: F401  (fixture)
from tests.commerce.test_lot_traceability import INV, _buy, _dispatch, _draft, _find_stock, _lot
from tests.commerce.test_order_money_stock_closure import _hdr

TODAY = business_today_vn()
YESTERDAY, TOMORROW, LATER = TODAY - timedelta(days=1), TODAY + timedelta(days=1), TODAY + timedelta(days=90)
SALES = "/api/v1/sales/operational-orders"


# --- Helpers ---------------------------------------------------------------------------------


@pytest.fixture(params=["now", "00:30", "23:30"])
def clock(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> str:
    """The same goods at any hour of the day. At 00:30 in Vietnam the UTC calendar still shows yesterday."""
    if request.param != "now":
        moment = datetime.combine(TODAY, time.fromisoformat(request.param), VIETNAM_TZ).astimezone(timezone.utc)

        class _Clock(datetime):
            @classmethod
            def now(cls, tz: Any = None) -> datetime:  # type: ignore[override]
                return moment.astimezone(tz) if tz else moment.replace(tzinfo=None)

        for module in (business_time, reservation_service, lot_service, inventory_service, operational_service):
            monkeypatch.setattr(module, "datetime", _Clock)
    return str(request.param)


Lots = list[tuple[str, int, date | None, int]]  # code, units, expiry, units in quarantine


def _stock(env: CommerceTestEnv, lots: Lots, *, loose: int = 0, reserved: int = 0) -> None:
    for code, qty, _, _ in lots:
        _buy(env, qty, [_lot(code, qty, LATER)])
    if loose:
        _receive(env, loose, 10_000)
    with session_scope(env.settings) as s:
        for code, _, expiry, held in lots:
            s.execute(
                text(
                    "UPDATE inventory_lots SET expiry_date = :e, expiry_date_type = :t, quarantined_quantity = :q,"
                    " status = CASE WHEN CAST(:q AS int) = remaining_quantity THEN 'QUARANTINED' ELSE 'ACTIVE' END WHERE lot_code = :c"
                ),
                {"e": expiry, "t": "EXPIRY" if expiry else "NONE", "q": held, "c": code},
            )
        s.execute(
            text("UPDATE stock_balances SET reserved_quantity = :r, reorder_level = 1 WHERE location_id = :l AND product_id = :p"),
            {"r": reserved, "l": env.loc_b_id, "p": env.prod_id},
        )
        s.commit()


def _get(env: CommerceTestEnv, path: str, **params: Any) -> Any:
    r = env.client.get(path, headers=_hdr(env.admin_user), params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _find_sku(node: Any, sku: str) -> dict[str, Any]:
    if isinstance(node, dict):
        if sku in node.values() and any("sellable" in k for k in node):
            return node
        node = list(node.values())
    for child in node if isinstance(node, list) else []:
        if found := _find_sku(child, sku):
            return found
    return {}


def _elsewhere(env: CommerceTestEnv) -> int:
    """The stock total covers every branch and product; only this product at branch B has lots here."""
    with session_scope(env.settings) as s:
        return int(
            s.execute(
                text("SELECT coalesce(sum(on_hand_quantity - reserved_quantity), 0) FROM stock_balances WHERE NOT (location_id = :l AND product_id = :p)"),
                {"l": env.loc_b_id, "p": env.prod_id},
            ).scalar_one()
        )


def _said_by_screens(env: CommerceTestEnv) -> dict[str, int]:
    """Every place that tells a person, or another part of the system, how many can be sold at branch B."""
    out: dict[str, int] = {}
    [row] = [x for x in _get(env, f"{INV}/balances", location_id=env.loc_b_pub)["items"] if x["product_id"] == env.prod_pub]
    out["stock list"] = row["sellable_quantity"]
    out["stock detail"] = _get(env, f"{INV}/balances/{env.loc_b_pub}/{env.prod_pub}")["balance"]["sellable_quantity"]
    out["overview"] = _get(env, f"{INV}/overview-summary", location_id=env.loc_b_pub)["total_sellable_units"]
    out["stock total"] = _get(env, f"{INV}/workspace")["total_sellable_units"] - _elsewhere(env)
    [option] = [x for x in _get(env, "/api/v1/sales/operational-workspace")["products"] if x["product_id"] == env.prod_pub]
    out["counter"] = option["sellable_by_location"][env.loc_b_pub]
    [place] = [
        x for x in _get(env, f"/api/v1/products/{env.prod_pub}")["location_stocks"] if x["location_id"] == env.loc_b_pub
    ]
    out["product page"] = place["available_quantity"]
    out["advisor"] = _find_stock(_get(env, "/api/v1/advisor/inventory-expiry"))["sellable_quantity"]
    transfer = _draft(env, 1)
    out["transfer"] = _get(env, f"{INV}/transfers/{transfer}/lot-options")["lines"][0]["sellable_qty"]
    ns = env.source_namespace
    with session_scope(env.settings) as s:
        product = s.scalar(select(Product).where(Product.id == env.prod_id))
        assert product is not None
        code, admin = product.external_product_id, s.scalar(select(AuthUser).where(AuthUser.is_admin.is_(True)).limit(1))
        out["online"] = compute_online_sellable_qty(s, source_namespace=ns, location_id=env.loc_b_id, product_id=env.prod_id)
        out["suggested products"] = int(
            _load_catalog_metadata(s, source_namespace=ns, allowed_location_ids=[env.loc_b_id], as_of_date=TODAY)[code].sellable_qty or 0
        )
        scope = resolve_user_location_scope_from_session(s, current_user=build_auth_user_public(s, admin), source_namespace=ns)
        out["scenario"] = int(
            _resolve_verified_cost_and_stock_summary(
                s, source_namespace=ns, scope=scope, filters=ScenarioScopeFilters(location_id=env.loc_b_pub, product_id=code)
            )[2]
            or 0
        )
        [record] = [
            x for x in load_inventory_decision_context(s, source_namespace=ns).products if x.public_id == env.prod_pub
        ]
        out["decisions"] = int(record.sellable_quantity or 0)
    return out


def _largest_reservable(env: CommerceTestEnv, limit: int) -> int:
    """How many an online order may really hold, asked from the check that runs under the stock lock."""
    for qty in range(limit, 0, -1):
        with session_scope(env.settings) as s:
            try:
                lock_and_verify_sellable_stock_in_tx(
                    s, source_namespace=env.source_namespace, location_id=env.loc_b_id, needed_by_product={env.prod_id: qty}
                )
            except AppServiceError:
                continue
            finally:
                s.rollback()
            return qty
    return 0


def _sell(env: CommerceTestEnv, qty: int) -> Any:
    draft = env.client.post(SALES, headers=_hdr(env.admin_user), json=_counter_payload(env, None, qty))
    if draft.status_code != 201:
        return draft
    return env.client.post(
        f"{SALES}/{draft.json()['sale_id']}/confirm",
        headers=_hdr(env.admin_user),
        json={"payment_method": "CASH_MANUAL", "payment_status": "PAID_MANUAL"},
    )


# --- One answer everywhere -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("lots", "loose", "reserved", "expected"),
    [
        pytest.param([], 5, 0, 5, id="goods-without-a-lot"),
        pytest.param([("LO", 5, TODAY, 0)], 0, 0, 5, id="last-day"),
        pytest.param([("LO", 20, YESTERDAY, 0)], 0, 0, 0, id="expired-yesterday"),
        pytest.param([("LO", 5, TOMORROW, 0)], 0, 2, 3, id="tomorrow-and-reserved"),
        pytest.param([("LO", 5, None, 0)], 0, 0, 5, id="lot-without-expiry"),
        pytest.param([("LO", 5, LATER, 5)], 0, 0, 0, id="all-in-quarantine"),
        pytest.param([("OLD", 4, YESTERDAY, 0), ("DAY", 3, TODAY, 0), ("NEW", 5, LATER, 2)], 1, 2, 5, id="everything-at-once"),
    ],
)
def test_every_place_gives_the_same_number(
    shop: CommerceTestEnv, clock: str, lots: Lots, loose: int, reserved: int, expected: int
) -> None:
    _stock(shop, lots, loose=loose, reserved=reserved)
    said = _said_by_screens(shop)
    said["order check"] = _largest_reservable(shop, _book(shop)[0])
    assert said == dict.fromkeys(said, expected)

    refused = _sell(shop, expected + 1)
    assert refused.status_code == 409, refused.text
    if expected:
        sold = _sell(shop, expected)
        assert sold.status_code == 200, sold.text
        assert _said_by_screens(shop) == dict.fromkeys(_said_by_screens(shop), 0)


def test_goods_can_be_sent_on_their_last_day_but_not_after(shop: CommerceTestEnv, clock: str) -> None:
    _stock(shop, [("OLD", 4, YESTERDAY, 0), ("DAY", 3, TODAY, 0)])
    assert _dispatch(shop, _draft(shop, 4)).status_code == 409
    assert _dispatch(shop, _draft(shop, 3)).status_code == 200


def test_minimum_shelf_life_online_still_counts_from_today(shop: CommerceTestEnv) -> None:
    """The shop can ask for more days for online orders; that never changes the counter."""
    _stock(shop, [("DAY", 3, TODAY, 0), ("TWO", 4, TODAY + timedelta(days=2), 0)])
    with session_scope(shop.settings) as s:
        found = {
            days: compute_online_sellable_qty(
                s, source_namespace=shop.source_namespace, location_id=shop.loc_b_id, product_id=shop.prod_id, min_shelf_life_days=days
            )
            for days in (0, 1, 2, 3)
        }
    assert found == {0: 7, 1: 4, 2: 4, 3: 0}


# --- "Out of stock" and "running low" follow the same number ---------------------------------


def test_goods_nobody_can_buy_count_as_out_of_stock(shop: CommerceTestEnv, clock: str) -> None:
    _stock(shop, [("OLD", 20, YESTERDAY, 0)])
    [row] = [x for x in _get(shop, f"{INV}/balances", location_id=shop.loc_b_pub)["items"] if x["product_id"] == shop.prod_pub]
    assert row["stock_status"] == "OUT_OF_STOCK"
    [alert] = [
        x for x in _get(shop, f"{INV}/overview-summary", location_id=shop.loc_b_pub)["low_stock_items"] if x["product_id"] == shop.prod_pub
    ]
    assert (alert["stock_status"], alert["on_hand_quantity"], alert["sellable_quantity"]) == ("OUT_OF_STOCK", 20, 0)


def test_overview_counts_agree_with_the_stock_screen(shop: CommerceTestEnv) -> None:
    _stock(shop, [("OLD", 20, YESTERDAY, 0), ("DAY", 1, TODAY, 0)])
    stock = _get(shop, f"{INV}/balances", location_id=shop.loc_b_pub)["items"]
    empty, low = (sum(x["stock_status"] == s for x in stock) for s in ("OUT_OF_STOCK", "LOW_STOCK"))
    overview = _get(shop, f"{INV}/overview-summary", location_id=shop.loc_b_pub)
    assert (overview["out_of_stock_count"], overview["low_stock_count"]) == (empty, low)
    workspace = _get(shop, "/api/v1/branch-ops/manager-workspace")
    assert workspace["low_stock_count"] == sum(x["low_stock_count"] for x in workspace["store_attention_board"])
    [board] = [x for x in workspace["store_attention_board"] if x["location_id"] == shop.loc_b_pub]
    assert board["low_stock_count"] == empty + low
