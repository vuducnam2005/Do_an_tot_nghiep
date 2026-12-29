"""W2-06 (PR-03): once a product has stock or transactions, its base unit can only be renamed one to one."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import select

from app.db.session import session_scope
from app.modules.audit.models import CentralAuditEvent
from app.modules.inventory.models import StockBalance
from app.modules.products.models import InventoryItem, Product
from app.modules.purchasing.models import SupplierProductTerm
from tests.commerce.conftest import CommerceTestEnv, commerce_env  # noqa: F401
from tests.commerce.test_issue_costing import _opening, _receive, shop  # noqa: F401  (shop is a fixture)
from tests.commerce.test_pack_pricing import BASE_PRICE, CASE_PRICE, _counter, _counter_line, _effective, _hdr, _today, _variant

WHY = "Gõ sai tên đơn vị"
CONFIRMED = {"confirmed_old_unit": "Gói", "unit_change_reason": WHY}


def _patch(env: CommerceTestEnv, user: dict[str, str] | None = None, **body: Any) -> Any:
    return env.client.patch(f"/api/v1/products/{env.prod_pub}", headers=_hdr(user or env.admin_user), json=body)


def _website(env: CommerceTestEnv, **body: Any) -> Any:
    return env.client.patch(
        f"/api/v1/commerce/admin/products/{env.prod_pub}/core", headers=_hdr(env.admin_user), json=body
    )


def _product(env: CommerceTestEnv) -> dict[str, Any]:
    r = env.client.get(f"/api/v1/products/{env.prod_pub}", headers=_hdr(env.admin_user))
    assert r.status_code == 200, r.text
    return dict(r.json())


def _unit(env: CommerceTestEnv) -> str | None:
    with session_scope(env.settings) as s:
        return s.scalar(select(Product.unit).where(Product.id == env.prod_id))


def _stock(env: CommerceTestEnv) -> list[int]:
    with session_scope(env.settings) as s:
        return list(
            s.scalars(
                select(StockBalance.on_hand_quantity)
                .where(StockBalance.product_id == env.prod_id)
                .order_by(StockBalance.id)
            )
        )


def _empty(env: CommerceTestEnv) -> None:
    """A product nobody has stocked, bought or sold yet."""
    with session_scope(env.settings) as s:
        for row in s.scalars(select(StockBalance).where(StockBalance.product_id == env.prod_id)):
            row.on_hand_quantity = row.opening_quantity = row.reserved_quantity = 0
        for item in s.scalars(select(InventoryItem).where(InventoryItem.product_id == env.prod_id)):
            item.on_hand_quantity = 0
        s.commit()


def _renames(env: CommerceTestEnv) -> list[CentralAuditEvent]:
    with session_scope(env.settings) as s:
        return list(
            s.scalars(select(CentralAuditEvent).where(CentralAuditEvent.event_action == "PRODUCT_BASE_UNIT_RENAMED"))
        )


def test_unit_of_an_unused_product_changes_freely(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    env = commerce_env
    _empty(env)
    assert _patch(env, unit="Hộp").status_code == 200
    assert _unit(env) == "Hộp"
    assert _website(env, unit="Túi").status_code == 200
    assert _unit(env) == "Túi"


def test_unit_with_stock_needs_a_confirmation_and_a_reason(shop: CommerceTestEnv) -> None:  # noqa: F811
    env = shop
    _opening(env, 99)
    stock = _stock(env)
    for call in (_patch, _website):
        refused = call(env, unit="Thùng", product_name="Tên không được lưu")
        assert (refused.status_code, refused.json()["error_code"]) == (409, "UNIT_CHANGE_NEEDS_CONFIRMATION"), refused.text
        assert "1 Gói bằng đúng 1 Thùng" in refused.json()["message"]
    # The confirmation names the unit the person saw; it is worthless once someone else has renamed it.
    assert _patch(env, unit="Túi", confirmed_old_unit="Hộp", unit_change_reason=WHY).status_code == 409
    for call, blank in ((_patch, {}), (_patch, {"unit_change_reason": "  "}), (_website, {})):
        r = call(env, unit="Túi", confirmed_old_unit="Gói", **blank)
        assert (r.status_code, r.json()["error_code"]) == (422, "UNIT_CHANGE_REASON_REQUIRED"), r.text
    assert _patch(env, unit=None, **CONFIRMED).status_code == 422
    assert (_unit(env), _renames(env)) == ("Gói", [])
    assert _product(env)["product"]["product_name"] != "Tên không được lưu"

    assert _patch(env, unit="Túi", **CONFIRMED).status_code == 200
    assert (_unit(env), _stock(env)) == ("Túi", stock)
    assert _website(env, unit="Bịch", confirmed_old_unit="Túi", reason=WHY).status_code == 200
    assert (_unit(env), _stock(env)) == ("Bịch", stock)
    events = _renames(env)
    assert len(events) == 2 and all(
        e.actor_user_id and WHY in json.dumps(json.loads(e.details_redacted_json), ensure_ascii=False) for e in events
    )


def test_saving_other_fields_never_asks_about_the_unit(shop: CommerceTestEnv) -> None:  # noqa: F811
    env = shop
    _opening(env, 5)
    assert _patch(env, unit="Gói", product_name="Cà phê rang xay đậm").status_code == 200
    assert _patch(env, unit=" gói ").status_code == 200
    assert _renames(env) == []


def test_a_first_unit_can_be_filled_in_without_confirmation(shop: CommerceTestEnv) -> None:  # noqa: F811
    env = shop
    _opening(env, 5)
    with session_scope(env.settings) as s:
        s.get_one(Product, env.prod_id).unit = None
        s.commit()
    assert _patch(env, unit="Gói").status_code == 200
    assert _unit(env) == "Gói"


def test_a_larger_pack_never_becomes_the_base_unit(shop: CommerceTestEnv) -> None:  # noqa: F811
    env = shop
    _opening(env, 48)
    _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    for call, reason in ((_patch, {"unit_change_reason": WHY}), (_website, {"reason": WHY})):
        r = call(env, unit="Thùng", confirmed_old_unit="Gói", **reason)
        assert r.status_code == 422, r.text
    assert _unit(env) == "Gói"


def test_rename_keeps_prices_of_one_to_one_packs_and_old_documents(shop: CommerceTestEnv) -> None:  # noqa: F811
    env = shop
    _receive(env, 60, 80_000)
    single = _variant(env, "Rang vừa", unit="Gói")
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    made = env.client.post(
        "/api/v1/sales/operational-orders",
        headers=_hdr(env.admin_user),
        json={"location_id": env.loc_b_pub, "sale_date": _today().isoformat(), "lines": [{"product_id": env.prod_pub, "quantity_sold": 1}]},
    )
    assert made.status_code == 201, made.text

    assert _patch(env, unit="Túi", **CONFIRMED).status_code == 200

    assert _effective(env, single)["resolved_price"] == str(BASE_PRICE)
    assert _effective(env, case)["resolved_price"] == str(CASE_PRICE)
    line = _counter_line(env, single)
    assert (line["selling_unit_snapshot"], line["unit_price_snapshot"], line["issued_base_qty"]) == ("Túi", str(BASE_PRICE), 1)
    assert _counter_line(env, case)["issued_base_qty"] == 24
    units = {v["variant_id"]: v["selling_unit"] for v in _product(env)["variants"]}
    assert (units[single], units[case]) == ("Túi", "Thùng")
    with session_scope(env.settings) as s:
        assert set(s.scalars(select(SupplierProductTerm.base_stock_unit).where(SupplierProductTerm.product_id == env.prod_id))) == {"Túi"}
    old = env.client.get(f"/api/v1/sales/operational-orders/{made.json()['sale_id']}", headers=_hdr(env.admin_user)).json()
    assert old["lines"][0]["selling_unit_snapshot"] == "Gói"


@pytest.mark.parametrize("who", ["staff_a_user", "bm_a_user"])
def test_branch_accounts_cannot_rename_even_with_a_confirmation(shop: CommerceTestEnv, who: str) -> None:  # noqa: F811
    assert _patch(shop, getattr(shop, who), unit="Túi", **CONFIRMED).status_code == 403
    assert _unit(shop) == "Gói"
