"""W1-02: every channel prices the exact pack being sold, and never lends the base-unit price to a pack."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import secrets
import threading
from typing import Any

import pytest
from sqlalchemy import func, select, text

from app.db.session import session_scope
from app.modules.commerce.models import CommerceOrder, CommerceOrderItem, CommerceProductMedia
from app.modules.commerce.pricing_engine import VIETNAM_TZ
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.products.models import Product, ProductVariant
from tests.commerce.conftest import CommerceTestEnv
from tests.commerce.test_enterprise_concurrency_and_reconciliation import _seed_published_sku

BASE_PRICE = 120_000
CASE_PRICE = 2_700_000
SHOP = "/api/v1/storefront"


def _hdr(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": user["Authorization"]}


def _today() -> date:
    return datetime.now(timezone.utc).astimezone(VIETNAM_TZ).date()


def _set_stock(env: CommerceTestEnv, qty: int, *, product_id: int | None = None) -> None:
    with session_scope(env.settings) as s:
        for bal in s.scalars(select(StockBalance).where(StockBalance.product_id == (product_id or env.prod_id))):
            bal.opening_quantity = qty - int(bal.posted_movements_net)
            bal.on_hand_quantity = qty
        s.commit()


def _variant(
    env: CommerceTestEnv,
    name: str,
    *,
    unit: str | None,
    factor: int | str = 1,
    price: int | None = None,
    sku: str | None = None,
    **extra: Any,
) -> str:
    r = env.client.post(
        f"/api/v1/products/{env.prod_pub}/variants",
        headers=_hdr(env.admin_user),
        json={
            "variant_sku": sku or f"V-{secrets.token_hex(4)}",
            "variant_name": name,
            "selling_unit": unit,
            "unit_conversion_factor": str(factor),
            "selling_price": None if price is None else str(price),
            **extra,
        },
    )
    assert r.status_code == 201, r.text
    return str(r.json()["variant_id"])


def _price(
    env: CommerceTestEnv,
    amount: int,
    *,
    variant_id: str | None = None,
    location_id: str | None = None,
    channel: str | None = None,
    start: date | None = None,
    end: date | None = None,
) -> str:
    """Create a price list for one scope and put one price in it; returns the list name."""
    h = _hdr(env.admin_user)
    code = f"PL_{secrets.token_hex(4).upper()}"
    scope = "LOCATION" if location_id else ("CHANNEL" if channel else "GLOBAL")
    created = env.client.post(
        "/api/v1/products/price-lists",
        headers=h,
        json={
            "price_list_code": code,
            "price_list_name": f"Bảng giá {code}",
            "scope_type": scope,
            "location_id": location_id,
            "channel": channel,
        },
    )
    assert created.status_code == 201, created.text
    item = env.client.post(
        f"/api/v1/products/price-lists/{created.json()['price_list_id']}/items",
        headers=h,
        json={
            "product_id": env.prod_pub,
            "variant_id": variant_id,
            "unit_price": str(amount),
            "effective_from": (start or _today()).isoformat(),
            "effective_to": end.isoformat() if end else None,
        },
    )
    assert item.status_code == 201, item.text
    return f"Bảng giá {code}"


def _effective(env: CommerceTestEnv, variant_id: str | None = None, **params: Any) -> dict[str, Any]:
    r = env.client.get(
        f"/api/v1/products/{env.prod_pub}/effective-price",
        headers=_hdr(env.admin_user),
        params={"variant_id": variant_id, **params} if variant_id else params,
    )
    assert r.status_code == 200, r.text
    return dict(r.json())


def _counter_payload(env: CommerceTestEnv, variant_id: str | None, qty: int = 1, **extra: Any) -> dict[str, Any]:
    return {
        "location_id": extra.pop("location_id", env.loc_b_pub),
        "sale_date": extra.pop("sale_date", _today().isoformat()),
        "lines": [{"product_id": env.prod_pub, "variant_id": variant_id, "quantity_sold": qty}],
        **extra,
    }


def _counter(env: CommerceTestEnv, variant_id: str | None, qty: int = 1, **extra: Any) -> Any:
    return env.client.post(
        "/api/v1/sales/operational-orders/quote",
        headers=_hdr(env.admin_user),
        json=_counter_payload(env, variant_id, qty, **extra),
    )


def _counter_line(env: CommerceTestEnv, variant_id: str | None, qty: int = 1, **extra: Any) -> dict[str, Any]:
    r = _counter(env, variant_id, qty, **extra)
    assert r.status_code == 200, r.text
    return dict(r.json()["lines"][0])


def _choose_store(env: CommerceTestEnv, location_id: str, *, customer: dict[str, str] | None = None) -> None:
    r = env.client.patch(
        f"{SHOP}/cart/meta",
        headers=_hdr(customer or env.customer_a),
        json={"selected_location_id": location_id},
    )
    assert r.status_code == 200, r.text


def _put(env: CommerceTestEnv, variant_id: str | None, qty: int = 1, *, customer: dict[str, str] | None = None) -> Any:
    return env.client.put(
        f"{SHOP}/cart/items",
        headers=_hdr(customer or env.customer_a),
        json={"product_sku": env.prod_sku, "variant_id": variant_id, "quantity": qty},
    )


def _cart(env: CommerceTestEnv, *, customer: dict[str, str] | None = None) -> dict[str, Any]:
    r = env.client.get(f"{SHOP}/cart", headers=_hdr(customer or env.customer_a))
    assert r.status_code == 200, r.text
    return dict(r.json())


def _preview(env: CommerceTestEnv, *, location_id: str | None = None, **extra: Any) -> dict[str, Any]:
    r = env.client.post(
        f"{SHOP}/checkout/preview",
        headers=_hdr(env.customer_a),
        json={"location_id": location_id or env.loc_b_pub, "fulfillment_mode": "PICKUP_IN_STOCK", **extra},
    )
    assert r.status_code == 200, r.text
    return dict(r.json())


def _order_body(env: CommerceTestEnv, **extra: Any) -> dict[str, Any]:
    return {
        "location_id": extra.pop("location_id", env.loc_b_pub),
        "fulfillment_mode": "PICKUP_IN_STOCK",
        "payment_method": "BANK_TRANSFER_MANUAL",
        "idempotency_key": extra.pop("idempotency_key", f"w102_{secrets.token_hex(8)}"),
        **extra,
    }


def _place(env: CommerceTestEnv, *, customer: dict[str, str] | None = None, **extra: Any) -> Any:
    return env.client.post(
        f"{SHOP}/checkout/orders", headers=_hdr(customer or env.customer_a), json=_order_body(env, **extra)
    )


def _public_product(env: CommerceTestEnv, **params: Any) -> dict[str, Any]:
    r = env.client.get(f"{SHOP}/catalog/{env.prod_slug}", params=params)
    assert r.status_code == 200, r.text
    return dict(r.json())


def _add_photo(env: CommerceTestEnv, product_id: int, sha: str, *, variant_id: int | None = None) -> str:
    now = datetime.now(timezone.utc)
    media_id = f"cmed_{secrets.token_hex(8)}"
    with session_scope(env.settings) as s:
        s.add(
            CommerceProductMedia(
                public_id=media_id,
                source_namespace=env.source_namespace,
                product_id=product_id,
                variant_id=variant_id,
                storage_relpath=f"product_media/{media_id}.webp",
                thumbnail_relpath=f"product_media/{media_id}_t.webp",
                mime_type="image/webp",
                size_bytes=100,
                width=800,
                height=800,
                sha256_hex=sha,
                is_primary=True,
                sort_order=0,
                created_at=now,
            )
        )
        s.commit()
    return media_id


# ---------------------------------------------------------------------------
# 1-3. The pack being sold decides the price
# ---------------------------------------------------------------------------


def test_base_unit_list_price_never_reaches_a_case(commerce_env: CommerceTestEnv) -> None:
    """PR-01: a list price for one bag must not sell a case of 24 for the price of one bag."""
    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    list_name = _price(env, 110_000)

    base = _effective(env)
    assert (base["resolved_price"], base["price_source"]) == ("110000", "GLOBAL_PRICE_LIST")
    pack = _effective(env, case)
    assert (pack["resolved_price"], pack["price_source"]) == (str(CASE_PRICE), "VARIANT_BASE")
    assert pack["applied_price_list_name"] is None

    line = _counter_line(env, case, 2)
    assert line["unit_price_snapshot"] == str(CASE_PRICE)
    assert line["issued_base_qty"] == 48
    base_line = _counter_line(env, None)
    assert (base_line["unit_price_snapshot"], base_line["applied_price_list_name_snapshot"]) == ("110000", list_name)

    assert _put(env, case).status_code == 200
    assert _cart(env)["items"][0]["unit_price_vnd"] == CASE_PRICE

    # A price written for the case itself still wins over the case's own standing price.
    _price(env, 2_500_000, variant_id=case)
    assert _effective(env, case)["resolved_price"] == "2500000"
    assert _effective(env)["resolved_price"] == "110000"
    assert _counter_line(env, case)["unit_price_snapshot"] == "2500000"
    assert _cart(env)["items"][0]["unit_price_vnd"] == 2_500_000


def test_pack_without_a_price_is_refused_not_guessed(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24)
    six = _variant(env, "Lốc 6 gói", unit="Lốc", factor=6, price=690_000)
    _price(env, 110_000)

    unset = _effective(env, case)
    assert (unset["resolved_price"], unset["price_source"]) == (None, "UNSET")

    counter = _counter(env, case)
    assert counter.status_code == 422, counter.text
    assert "Thùng 24 gói" in counter.json()["message"] and "chưa có giá bán" in counter.json()["message"]

    added = _put(env, case)
    assert added.status_code == 409, added.text
    assert added.json()["error_code"] == "PRICE_NOT_SET"
    assert "Thùng 24 gói" in added.json()["message"]

    detail = _public_product(env)
    by_id = {v["variant_id"]: v for v in detail["variants"]}
    assert (by_id[case]["selling_price_vnd"], by_id[case]["price_status"]) == (None, "MISSING")
    assert (by_id[six]["selling_price_vnd"], by_id[six]["price_status"]) == (690_000, "OK")

    marketing = env.client.post(
        "/api/v1/marketing/preview-discount",
        headers=_hdr(env.admin_user),
        json={
            "location_id": env.loc_b_pub,
            "sale_date": _today().isoformat(),
            "lines": [{"product_id": env.prod_pub, "variant_id": case, "quantity": 1}],
        },
    )
    assert marketing.status_code == 422, marketing.text
    assert "chưa có giá bán" in marketing.json()["message"]


def test_price_removed_after_the_pack_is_in_the_cart(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    assert _put(env, case).status_code == 200
    with session_scope(env.settings) as s:
        s.scalars(select(ProductVariant).where(ProductVariant.public_id == case)).one().selling_price = None
        s.commit()

    cart = _cart(env)
    line = cart["items"][0]
    assert line["is_available"] is False
    assert line["price_status"] == "MISSING"
    assert "chưa có giá bán" in line["unavailable_reason_vi"]
    assert cart["subtotal_vnd"] == 0

    preview = _preview(env)
    assert preview["can_place_order"] is False
    assert any("chưa có giá bán" in reason for reason in preview["blocking_reasons_vi"])
    refused = _place(env)
    assert refused.status_code == 409, refused.text
    assert "chưa có giá bán" in refused.json()["message"]


def test_variants_keep_their_own_prices(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    strong = _variant(env, "Rang đậm", unit="Gói", price=135_000)
    mild = _variant(env, "Rang vừa", unit="Gói", price=128_000)
    plain = _variant(env, "Rang nhạt", unit=None)

    assert [_effective(env, v)["resolved_price"] for v in (strong, mild)] == ["135000", "128000"]
    # Same selling unit as the product and factor 1: this really is one base unit, so its price applies.
    fallback = _effective(env, plain)
    assert (fallback["resolved_price"], fallback["price_source"]) == (str(BASE_PRICE), "PRODUCT_BASE")

    for variant_id, expected in ((strong, 135_000), (mild, 128_000), (plain, BASE_PRICE)):
        assert _counter_line(env, variant_id)["unit_price_snapshot"] == str(expected)
        assert _put(env, variant_id).status_code == 200
    assert [i["unit_price_vnd"] for i in _cart(env)["items"]] == [135_000, 128_000, BASE_PRICE]


# ---------------------------------------------------------------------------
# 4-8. Branch, channel, dates, and one answer in every channel
# ---------------------------------------------------------------------------


def test_branch_then_channel_then_chain_price_online_and_at_the_counter(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    _price(env, 2_650_000, variant_id=case)
    _price(env, 2_600_000, variant_id=case, channel="ONLINE_STOREFRONT")
    _price(env, 2_550_000, variant_id=case, location_id=env.loc_a_pub)

    assert _put(env, case).status_code == 200
    expected = {env.loc_a_pub: (2_550_000, 2_550_000), env.loc_b_pub: (2_600_000, 2_650_000)}
    for location_id, (online, counter) in expected.items():
        _choose_store(env, location_id)
        assert _cart(env)["items"][0]["unit_price_vnd"] == online
        preview = _preview(env, location_id=location_id)
        assert preview["lines"][0]["unit_price_vnd"] == online
        assert _public_product(env, location_id=location_id)["variants"][0]["selling_price_vnd"] == online
        assert _counter_line(env, case, location_id=location_id)["unit_price_snapshot"] == str(counter)
        listed = env.client.get(f"{SHOP}/catalog", params={"location_id": location_id}).json()["items"]
        assert [c["selling_price_vnd"] for c in listed if c["sku"] == env.prod_sku] == [online]


def test_price_dates_are_respected(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    today = _today()
    _price(env, 90_000, start=today - timedelta(days=20), end=today - timedelta(days=1))
    _price(env, 100_000, start=today + timedelta(days=1), end=today + timedelta(days=10))
    assert _put(env, None).status_code == 200
    assert _cart(env)["items"][0]["unit_price_vnd"] == BASE_PRICE
    assert _effective(env)["effective_on"] == today.isoformat()

    for day, expected in ((-1, 90_000), (0, BASE_PRICE), (1, 100_000), (10, 100_000), (11, BASE_PRICE)):
        on = (today + timedelta(days=day)).isoformat()
        assert _effective(env, effective_on=on)["resolved_price"] == str(expected), day
        assert _counter_line(env, None, sale_date=on)["unit_price_snapshot"] == str(expected), day

    _price(env, 99_000, start=today, end=today)
    assert _cart(env)["items"][0]["unit_price_vnd"] == 99_000


def test_minimum_quantity_price_is_rejected_instead_of_ignored(commerce_env: CommerceTestEnv) -> None:
    """Quantity-break prices are not supported: the API must say so, not store a price nobody applies."""
    env = commerce_env
    h = _hdr(env.admin_user)
    created = env.client.post(
        "/api/v1/products/price-lists",
        headers=h,
        json={"price_list_code": "PL_MIN", "price_list_name": "Giá theo số lượng", "scope_type": "GLOBAL"},
    ).json()
    r = env.client.post(
        f"/api/v1/products/price-lists/{created['price_list_id']}/items",
        headers=h,
        json={
            "product_id": env.prod_pub,
            "unit_price": "100000",
            "min_quantity": 10,
            "effective_from": _today().isoformat(),
        },
    )
    assert r.status_code == 422, r.text


@pytest.mark.parametrize("kind", ["base", "variant", "pack", "pack_list", "decimal"])
def test_counter_and_online_agree(commerce_env: CommerceTestEnv, kind: str) -> None:
    env = commerce_env
    _set_stock(env, 100)
    variant_id: str | None = None
    if kind == "base":
        _price(env, 110_000)
    elif kind == "variant":
        variant_id = _variant(env, "Rang đậm", unit="Gói")
        _price(env, 111_000)
    elif kind == "pack":
        variant_id = _variant(env, "Lốc 6 gói", unit="Lốc", factor=6, price=690_000)
        _price(env, 110_000)
    elif kind == "pack_list":
        variant_id = _variant(env, "Lốc 6 gói", unit="Lốc", factor=6, price=690_000)
        _price(env, 650_000, variant_id=variant_id, location_id=env.loc_b_pub)
    else:
        with session_scope(env.settings) as s:
            s.get(Product, env.prod_id).selling_price = Decimal("120000.50")
            s.commit()
    _choose_store(env, env.loc_b_pub)
    assert _put(env, variant_id).status_code == 200
    counter = int(_counter_line(env, variant_id)["unit_price_snapshot"])
    cart = _cart(env)["items"][0]["unit_price_vnd"]
    preview = _preview(env)
    placed = _place(env, expected_total_vnd=preview["total_payable_vnd"])
    assert placed.status_code == 201, placed.text
    detail = _public_product(env, location_id=env.loc_b_pub)
    shown = detail["variants"][0]["selling_price_vnd"] if variant_id else detail["selling_price_vnd"]
    assert {counter, cart, preview["lines"][0]["unit_price_vnd"], placed.json()["items"][0]["unit_price_vnd"], shown} == {counter}


def test_order_is_refused_when_the_price_moved_after_the_quote(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    assert _put(env, case).status_code == 200
    seen = _preview(env)["total_payable_vnd"]
    assert seen == CASE_PRICE

    _price(env, 2_800_000, variant_id=case)
    refused = _place(env, expected_total_vnd=seen)
    assert refused.status_code == 409, refused.text
    assert refused.json()["error_code"] == "PRICE_CHANGED"
    assert "2.800.000" in refused.json()["message"]
    with session_scope(env.settings) as s:
        assert s.scalar(select(func.count(CommerceOrder.id))) == 0
        assert {int(b.reserved_quantity) for b in s.scalars(select(StockBalance))} == {0}

    line = _cart(env)["items"][0]
    assert (line["price_changed"], line["previous_unit_price_vnd"], line["unit_price_vnd"]) == (True, CASE_PRICE, 2_800_000)
    again = _place(env, expected_total_vnd=_preview(env)["total_payable_vnd"])
    assert again.status_code == 201, again.text
    assert again.json()["total_payable_vnd"] == 2_800_000


def test_counter_draft_keeps_the_quoted_price_and_reports_a_change(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    h = _hdr(env.admin_user)
    with session_scope(env.settings) as s:
        admin_id = s.execute(text("SELECT id FROM auth_users WHERE is_admin LIMIT 1")).scalar_one()
        s.add(
            StockCutoverRun(
                public_id=f"scut_{secrets.token_hex(8)}",
                source_namespace=env.source_namespace,
                cutover_code="CUT-W102",
                status="APPLIED",
                staged_by_user_id=admin_id,
                applied_by_user_id=admin_id,
            )
        )
        s.commit()
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    quoted = _counter(env, case).json()["grand_total_amount"]
    _price(env, 2_800_000, variant_id=case)
    body = _counter_payload(env, case, idempotency_key=f"d-{secrets.token_hex(6)}")

    stale = env.client.post(
        "/api/v1/sales/operational-orders", headers=h, json={**body, "expected_grand_total_amount": quoted}
    )
    assert stale.status_code == 409, stale.text
    assert stale.json()["error_code"] == "PRICE_CHANGED"
    fresh = _counter(env, case).json()["grand_total_amount"]
    draft = env.client.post(
        "/api/v1/sales/operational-orders", headers=h, json={**body, "expected_grand_total_amount": fresh}
    )
    assert draft.status_code == 201, draft.text
    sale_id = draft.json()["sale_id"]

    with session_scope(env.settings) as s:
        s.execute(text("UPDATE product_price_list_items SET unit_price = 1"))
        s.commit()
    confirmed = env.client.post(f"/api/v1/sales/operational-orders/{sale_id}/confirm", headers=h, json={})
    assert confirmed.status_code == 200, confirmed.text
    line = env.client.get(f"/api/v1/sales/operational-orders/{sale_id}", headers=h).json()["lines"][0]
    assert (line["unit_price_snapshot"], line["selling_unit_snapshot"], line["unit_conversion_factor_snapshot"]) == (
        "2800000",
        "Thùng",
        24,
    )
    assert (line["issued_base_qty"], line["price_source_snapshot"]) == (24, "GLOBAL_PRICE_LIST")
    receipt = env.client.get(f"/api/v1/sales/operational-orders/{sale_id}/receipt", headers=h)
    assert receipt.status_code == 200 and "2800000" in receipt.text


# ---------------------------------------------------------------------------
# 9-10. Snapshots
# ---------------------------------------------------------------------------


def test_parallel_checkouts_leave_one_correct_snapshot(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    assert _put(env, case).status_code == 200
    seen = _preview(env)["total_payable_vnd"]
    key = f"w102_{secrets.token_hex(8)}"
    gate = threading.Barrier(3)

    def _submit(expected: int) -> Any:
        gate.wait(timeout=20)
        return _place(env, idempotency_key=key, expected_total_vnd=expected)

    with ThreadPoolExecutor(3) as pool:
        results = [f.result() for f in [pool.submit(_submit, seen) for _ in range(3)]]
    assert [r.status_code for r in results] == [201, 201, 201], [r.text for r in results]
    assert len({r.json()["order_id"] for r in results}) == 1
    with session_scope(env.settings) as s:
        rows = list(s.scalars(select(CommerceOrderItem)))
        assert [(int(i.unit_price_vnd), i.quantity, i.base_quantity) for i in rows] == [(CASE_PRICE, 1, 24)]
        reserved = s.scalar(
            select(StockBalance.reserved_quantity).where(
                StockBalance.product_id == env.prod_id, StockBalance.location_id == env.loc_b_id
            )
        )
        assert reserved == 24


def test_old_orders_keep_price_pack_and_name(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE, sku="CAFE-T24")
    list_name = _price(env, 2_640_000, variant_id=case)
    assert _put(env, case, 2).status_code == 200
    placed = _place(env)
    assert placed.status_code == 201, placed.text
    order_id = placed.json()["order_id"]
    before = placed.json()["items"][0]
    assert before["quantity_label_vi"] == "2 thùng 24 gói"
    assert before["base_quantity_label_vi"] == "48 gói"

    with session_scope(env.settings) as s:
        row = s.scalars(select(CommerceOrderItem)).one()
        assert (row.variant_sku_snapshot, row.variant_name_snapshot) == ("CAFE-T24", "Thùng 24 gói")
        assert (row.price_source_snapshot, row.applied_price_list_name_snapshot) == ("GLOBAL_PRICE_LIST", list_name)
        variant = s.scalars(select(ProductVariant)).one()
        variant.variant_name, variant.selling_unit, variant.selling_price = "Thùng mới 12 gói", "Kiện", Decimal("1")
        variant.unit_conversion_factor = Decimal("12")
        product = s.get(Product, env.prod_id)
        product.product_name, product.pack_spec, product.selling_price = "Tên khác", "Hũ 1kg", Decimal("1")
        s.execute(text("UPDATE product_price_list_items SET unit_price = 1"))
        s.commit()

    after = env.client.get(f"{SHOP}/orders/{order_id}", headers=_hdr(env.customer_a)).json()
    changed = {k: (before[k], after["items"][0][k]) for k in before if before[k] != after["items"][0][k]}
    changed.pop("specifications", None)
    assert changed == {}
    assert after["total_payable_vnd"] == placed.json()["total_payable_vnd"] == 5_280_000


def test_orders_saved_before_the_new_columns_still_open(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    six = _variant(env, "Lốc 6 gói", unit="Lốc", factor=6, price=690_000)
    assert _put(env, six).status_code == 200
    order_id = _place(env).json()["order_id"]
    with session_scope(env.settings) as s:
        s.execute(
            text(
                "UPDATE commerce_order_items SET variant_sku_snapshot = NULL, variant_name_snapshot = NULL, "
                "pack_spec_snapshot = NULL, base_unit_snapshot = NULL, price_source_snapshot = NULL, "
                "applied_price_list_name_snapshot = NULL"
            )
        )
        s.commit()
    item = env.client.get(f"{SHOP}/orders/{order_id}", headers=_hdr(env.customer_a)).json()["items"][0]
    assert (item["variant_name"], item["unit_price_vnd"], item["quantity_label_vi"]) == ("Lốc 6 gói", 690_000, "1 lốc 6 gói")


# ---------------------------------------------------------------------------
# 11-12. Conversion and stock
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(("unit", "factor", "qty", "base"), [("Gói", 1, 3, 3), ("Lốc", 6, 2, 12), ("Thùng", 24, 3, 72)])
def test_conversion_reserves_the_right_base_quantity(
    commerce_env: CommerceTestEnv, unit: str, factor: int, qty: int, base: int
) -> None:
    env = commerce_env
    _set_stock(env, 100)
    variant_id = _variant(env, f"{unit} {factor}", unit=unit, factor=factor, price=100_000 * factor)
    assert _counter_line(env, variant_id, qty)["issued_base_qty"] == base
    assert _put(env, variant_id, qty).status_code == 200
    assert _cart(env)["items"][0]["base_quantity"] == base
    placed = _place(env)
    assert placed.status_code == 201, placed.text
    assert placed.json()["items"][0]["base_quantity"] == base
    with session_scope(env.settings) as s:
        assert s.scalar(select(func.sum(StockBalance.reserved_quantity))) == base


def test_packs_of_one_product_share_one_stock(commerce_env: CommerceTestEnv) -> None:
    """20 bags: one case of 24 never fits, and 1 case of 12 plus 2 packs of 6 is 24 in total."""
    env = commerce_env
    _set_stock(env, 20)
    big = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    twelve = _variant(env, "Hộp 12 gói", unit="Hộp", factor=12, price=1_380_000)
    six = _variant(env, "Lốc 6 gói", unit="Lốc", factor=6, price=690_000)
    _choose_store(env, env.loc_b_pub)
    flags = {v["variant_id"]: v["in_stock"] for v in _public_product(env, location_id=env.loc_b_pub)["variants"]}
    assert flags == {big: False, twelve: True, six: True}

    assert _put(env, twelve, 1).status_code == 200
    assert _preview(env)["can_place_order"] is True
    assert _put(env, six, 2).status_code == 200
    assert [i["can_fulfill_in_stock"] for i in _cart(env)["items"]] == [False, False]
    preview = _preview(env)
    assert preview["can_place_order"] is False
    assert {line["status"] for line in preview["lines"]} != {"OK_IN_STOCK"}
    assert _place(env).status_code == 409
    with session_scope(env.settings) as s:
        assert s.scalar(select(func.sum(StockBalance.reserved_quantity))) == 0


def test_two_buyers_cannot_both_take_the_last_case(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 30)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    buyers = (env.customer_a, env.customer_b)
    for buyer in buyers:
        assert _put(env, case, customer=buyer).status_code == 200
    gate = threading.Barrier(2)

    def _buy(buyer: dict[str, str]) -> int:
        gate.wait(timeout=20)
        return int(_place(env, customer=buyer).status_code)

    with ThreadPoolExecutor(2) as pool:
        assert sorted(f.result() for f in [pool.submit(_buy, b) for b in buyers]) == [201, 409]
    with session_scope(env.settings) as s:
        bal = s.scalar(
            select(StockBalance).where(StockBalance.product_id == env.prod_id, StockBalance.location_id == env.loc_b_id)
        )
        assert (bal.on_hand_quantity, bal.reserved_quantity) == (30, 24)


def test_pack_configuration_mistakes_are_blocked(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    h, url = _hdr(env.admin_user), f"/api/v1/products/{env.prod_pub}/variants"
    body = {"variant_sku": "BAD-1", "variant_name": "Quy cách sai", "selling_unit": "Thùng", "selling_price": "1000"}
    for factor in ("2.5", "0.5", "0"):
        assert env.client.post(url, headers=h, json={**body, "unit_conversion_factor": factor}).status_code == 422
    same_unit = env.client.post(url, headers=h, json={**body, "selling_unit": " gói ", "unit_conversion_factor": "24"})
    assert same_unit.status_code == 422, same_unit.text
    assert "Gói" in same_unit.json()["message"]

    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    renamed = env.client.patch(f"{url}/{case}", headers=h, json={"unit_conversion_factor": "12"})
    assert renamed.status_code == 200, renamed.text
    assert env.client.patch(f"{url}/{case}", headers=h, json={"unit_conversion_factor": "24"}).status_code == 200
    assert _put(env, case).status_code == 200
    assert _place(env).status_code == 201
    sold = env.client.patch(f"{url}/{case}", headers=h, json={"unit_conversion_factor": "12"})
    assert sold.status_code == 409, sold.text
    assert "quy cách mới" in sold.json()["message"]
    assert env.client.patch(f"{url}/{case}", headers=h, json={"selling_price": "2690000"}).status_code == 200


def test_pack_size_left_out_means_one_base_unit(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    h = _hdr(env.admin_user)
    variant = env.client.post(
        f"/api/v1/products/{env.prod_pub}/variants",
        headers=h,
        json={"variant_sku": "ONE-1", "variant_name": "Rang đậm", "selling_price": "135000"},
    )
    assert variant.status_code == 201, variant.text
    assert Decimal(variant.json()["unit_conversion_factor"]) == 1
    product = env.client.post(
        "/api/v1/products",
        headers=h,
        json={"product_name": "Trà lài", "category": "Đồ uống", "unit": "Gói", "purchase_unit": "Thùng"},
    )
    assert product.status_code == 201, product.text
    assert Decimal(product.json()["unit_conversion_factor"]) == 1


def test_stored_fractional_pack_is_not_rounded_online(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    odd = _variant(env, "Túi lớn", unit="Túi", factor=2, price=230_000)
    assert _put(env, odd).status_code == 200
    with session_scope(env.settings) as s:
        s.scalars(select(ProductVariant)).one().unit_conversion_factor = Decimal("2.5")
        s.commit()
    assert _put(env, odd).status_code == 409
    assert _cart(env)["items"][0]["is_available"] is False
    assert _preview(env)["can_place_order"] is False
    assert _place(env).status_code == 409


def test_pack_sku_is_received_one_for_one(commerce_env: CommerceTestEnv) -> None:
    """A case sold under its own code keeps its content (24) as information, not as a receiving multiplier."""
    env = commerce_env
    pid, pub, _slug = _seed_published_sku(env, sku="CAFE-T24", name="Cà phê thùng 24 gói", price_vnd=2_700_000, qty_loc_a=3, qty_loc_b=3)
    with session_scope(env.settings) as s:
        p = s.get(Product, pid)
        p.unit, p.pack_spec, p.unit_conversion_factor = "thùng", "Thùng 24 gói", Decimal("24")
        s.commit()
    options = {
        o["product_id"]: o
        for o in env.client.get("/api/v1/purchasing/workspace", headers=_hdr(env.admin_user)).json()["products"]
    }
    assert options[pub]["default_conversion_factor"] == 1

    h = _hdr(env.customer_a)
    assert env.client.put(f"{SHOP}/cart/items", headers=h, json={"product_sku": "CAFE-T24", "quantity": 1}).status_code == 200
    item = _place(env).json()["items"][0]
    assert (item["quantity_label_vi"], item["base_quantity"], item["unit_price_vnd"]) == ("1 thùng 24 gói", 1, 2_700_000)


# ---------------------------------------------------------------------------
# 13-15. What people see
# ---------------------------------------------------------------------------


def test_missing_and_borrowed_photos_are_flagged(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    pid, pub, slug = _seed_published_sku(env, sku="CAFE-T24", name="Cà phê thùng 24 gói", price_vnd=2_700_000, qty_loc_a=3, qty_loc_b=3)
    own_pid, own_pub, _ = _seed_published_sku(env, sku="CAFE-L6", name="Cà phê lốc 6 gói", price_vnd=690_000, qty_loc_a=3, qty_loc_b=3)
    _none_pid, none_pub, _ = _seed_published_sku(env, sku="CAFE-L3", name="Cà phê lốc 3 gói", price_vnd=350_000, qty_loc_a=3, qty_loc_b=3)
    with session_scope(env.settings) as s:
        for product_id, unit, spec, size in ((pid, "thùng", "Thùng 24 gói", 24), (own_pid, "lốc", "Lốc 6 gói", 6)):
            p = s.get(Product, product_id)
            p.unit, p.pack_spec, p.unit_conversion_factor = unit, spec, Decimal(size)
        s.commit()
    single_sha, own_sha = "a" * 64, "b" * 64
    _add_photo(env, env.prod_id, single_sha)
    _add_photo(env, pid, single_sha)
    _add_photo(env, own_pid, own_sha)
    expected = {env.prod_pub: "OK", pub: "WRONG_PACK", own_pub: "OK", none_pub: "MISSING"}

    staff = env.client.get("/api/v1/products", headers=_hdr(env.admin_user)).json()["items"]
    assert {i["product_id"]: i["photo_status"] for i in staff} == expected
    assert {i["product_id"] for i in staff if i["primary_thumbnail_url"]} == {env.prod_pub, own_pub}
    counter = env.client.get("/api/v1/sales/operational-workspace", headers=_hdr(env.admin_user)).json()["products"]
    assert {i["product_id"]: i["photo_status"] for i in counter} == expected
    assert {i["product_id"] for i in counter if i["thumbnail_url"]} == {env.prod_pub, own_pub}
    shop = env.client.get(f"{SHOP}/catalog").json()["items"]
    assert {i["product_id"]: i["photo_status"] for i in shop} == expected
    detail = env.client.get(f"{SHOP}/catalog/{slug}").json()
    assert (detail["photo_status"], detail["media"], detail["primary_image_url"]) == ("WRONG_PACK", [], None)

    # A pack of the coffee without its own photo must not borrow the picture of one bag.
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    assert _put(env, case).status_code == 200
    line = _cart(env)["items"][0]
    assert (line["image_url"], line["photo_status"]) == (None, "WRONG_PACK")
    assert _preview(env)["lines"][0]["photo_status"] == "WRONG_PACK"
    with session_scope(env.settings) as s:
        case_id = int(s.scalars(select(ProductVariant)).one().id)
    media_id = _add_photo(env, env.prod_id, "c" * 64, variant_id=case_id)
    line = _cart(env)["items"][0]
    assert line["photo_status"] == "OK" and media_id in line["image_url"]


def test_missing_price_is_shown_to_staff(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24)
    six = _variant(env, "Lốc 6 gói", unit="Lốc", factor=6, price=690_000)
    _price(env, 650_000, variant_id=six, location_id=env.loc_a_pub)
    _price(env, 105_000, location_id=env.loc_b_pub)
    workspace = env.client.get("/api/v1/sales/operational-workspace", headers=_hdr(env.admin_user)).json()
    option = next(p for p in workspace["products"] if p["product_id"] == env.prod_pub)
    assert option["base_selling_price"] == str(BASE_PRICE)
    assert option["price_by_location"] == {env.loc_b_pub: "105000"}
    variants = {v["variant_id"]: v for v in option["variants"]}
    assert (variants[case]["selling_price"], variants[case]["price_by_location"]) == (None, {})
    assert (variants[six]["selling_price"], variants[six]["price_by_location"]) == ("690000", {env.loc_a_pub: "650000"})


def test_product_list_shows_the_price_that_will_be_charged(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _price(env, 110_000)
    _price(env, 105_000, location_id=env.loc_b_pub)

    def _listed(**params: str) -> dict[str, Any]:
        r = env.client.get("/api/v1/products", params=params, headers=_hdr(env.admin_user))
        assert r.status_code == 200, r.text
        return next(i for i in r.json()["items"] if i["product_id"] == env.prod_pub)

    row = _listed()
    assert (row["selling_price"], row["current_price"]) == (str(BASE_PRICE), "110000")
    assert _listed(location_id=env.loc_b_pub)["current_price"] == "105000"
    detail = env.client.get(f"/api/v1/products/{env.prod_pub}", headers=_hdr(env.admin_user)).json()["product"]
    assert detail["current_price"] == "110000"


def test_a_pack_is_shown_with_its_own_code(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    with session_scope(env.settings) as s:
        case_code = s.execute(select(ProductVariant.product_code).where(ProductVariant.public_id == case)).scalar_one()
        base_code = s.get(Product, env.prod_id).product_code
    assert case_code != base_code
    assert _put(env, case).status_code == 200
    in_cart = _cart(env)["items"][0]["product_code"]
    placed = _place(env).json()
    workspace = env.client.get("/api/v1/sales/operational-workspace", headers=_hdr(env.admin_user)).json()
    option = next(p for p in workspace["products"] if p["product_id"] == env.prod_pub)
    assert {
        in_cart,
        placed["items"][0]["product_code"],
        _counter_line(env, case)["product_code"],
        option["variants"][0]["product_code"],
        _public_product(env)["variants"][0]["product_code"],
    } == {case_code}
    assert _counter_line(env, None)["product_code"] == base_code


def test_product_sold_only_in_packs_shows_a_pack_price(commerce_env: CommerceTestEnv) -> None:
    """When a pack must be chosen, the card shows the cheapest pack on sale, not the price of a loose bag."""
    env = commerce_env
    _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    _variant(env, "Lốc 6 gói", unit="Lốc", factor=6, price=690_000)
    _variant(env, "Hộp 12 gói", unit="Hộp", factor=12)
    card = next(i for i in env.client.get(f"{SHOP}/catalog").json()["items"] if i["sku"] == env.prod_sku)
    assert (card["selling_price_vnd"], card["price_is_from"], card["price_unit_label"]) == (690_000, True, "Lốc")
    in_range = env.client.get(f"{SHOP}/catalog", params={"price_max": 200_000}).json()["items"]
    assert env.prod_sku not in {i["sku"] for i in in_range}
    assert _public_product(env)["selling_price_vnd"] == 690_000


def test_sale_price_of_a_pack_is_the_same_on_every_page(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    now = _today()
    created = env.client.post(
        "/api/v1/commerce/admin/promotions",
        headers=_hdr(env.admin_user),
        json={
            "campaign_code": "W102SALE",
            "campaign_name": "Giảm 10%",
            "campaign_type": "PERCENT_DISCOUNT",
            "discount_value": 10,
            "start_date": now.isoformat(),
            "end_date": (now + timedelta(days=3)).isoformat(),
            "status": "ACTIVE",
        },
    )
    assert created.status_code in (200, 201), created.text
    shown = _public_product(env)["variants"][0]
    assert (shown["selling_price_vnd"], shown["original_price_vnd"]) == (2_430_000, CASE_PRICE)
    assert _put(env, case).status_code == 200
    assert _cart(env)["items"][0]["unit_price_vnd"] == 2_430_000
    assert _preview(env)["lines"][0]["unit_price_vnd"] == 2_430_000


def test_cost_price_stays_hidden(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE, cost_price="1690017")
    staff, admin = _hdr(env.staff_a_user), _hdr(env.admin_user)
    detail_url = f"/api/v1/products/{env.prod_pub}"
    assert "1690017" in env.client.get(detail_url, headers=admin).text
    seen = [
        env.client.get(detail_url, headers=staff).text,
        env.client.get("/api/v1/products", headers=staff).text,
        env.client.get("/api/v1/sales/operational-workspace", headers=staff).text,
        env.client.get(f"{detail_url}/effective-price", headers=staff, params={"location_id": env.loc_a_pub}).text,
        env.client.get(f"{SHOP}/catalog").text,
        json.dumps(_public_product(env)),
    ]
    for body in seen:
        assert "1690017" not in body and '"70000' not in body
    denied = env.client.post(f"{detail_url}/variants", headers=staff, json={"variant_sku": "X-1", "variant_name": "Thử"})
    assert denied.status_code == 403


def test_reports_and_exports_use_the_price_paid(commerce_env: CommerceTestEnv) -> None:
    from app.modules.commerce.fulfillment_service import process_commerce_outbox_batch
    from tests.commerce.test_order_money_stock_closure import _complete_pickup, _pay

    env = commerce_env
    _set_stock(env, 100)
    case = _variant(env, "Thùng 24 gói", unit="Thùng", factor=24, price=CASE_PRICE)
    assert _put(env, case).status_code == 200
    order = _place(env).json()
    btr = env.client.post(f"{SHOP}/orders/{order['order_id']}/bank-transfer", headers=_hdr(env.customer_a))
    order["btr_id"] = btr.json()["request_id"]
    _pay(env, order)
    _complete_pickup(env, order)
    with session_scope(env.settings) as s:  # the background worker copies finished orders into the sales tables
        process_commerce_outbox_batch(s, limit=25)

    h = _hdr(env.admin_user)
    sales_row = "SELECT oi.quantity, oi.line_revenue FROM sales_order_items oi"

    def _snapshot() -> tuple[Any, str, str]:
        with session_scope(env.settings) as s:
            rows = [tuple(map(int, r)) for r in s.execute(text(sales_row))]
        orders = env.client.get("/api/v1/sales/orders", headers=h).json()
        product_report = env.client.get(
            "/api/v1/reports/export.csv",
            headers=h,
            params={
                "report_type": "product_performance",
                "start_date": (_today() - timedelta(days=1)).isoformat(),
                "end_date": (_today() + timedelta(days=1)).isoformat(),
            },
        )
        return rows, json.dumps(orders["items"], sort_keys=True), f"{product_report.status_code}{product_report.text}"

    before = _snapshot()
    assert before[0] == [(24, CASE_PRICE)]
    assert str(CASE_PRICE) in before[1]
    changed = env.client.patch(
        f"/api/v1/products/{env.prod_pub}/variants/{case}", headers=h, json={"selling_price": "9999999"}
    )
    assert changed.status_code == 200, changed.text
    assert env.client.patch(f"/api/v1/products/{env.prod_pub}", headers=h, json={"selling_price": "777000"}).status_code == 200
    assert _snapshot() == before
