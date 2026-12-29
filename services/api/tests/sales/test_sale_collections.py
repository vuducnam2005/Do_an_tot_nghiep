"""W2-03 (POS-02): a counter sale left unpaid is settled later by receipts; the sale itself never changes."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from typing import Any

from alembic import command
import pytest
from sqlalchemy import text

from app.db.session import session_scope
from app.modules.audit.writer import verify_central_audit_chain
from app.modules.ops.revenue_reset import _DELETE_SPECS
from app.modules.sales.models import OperationalSaleCollection
from tests.commerce.conftest import CommerceTestEnv, _make_alembic_config, commerce_env  # noqa: F401
from tests.commerce.test_issue_costing import _rows, shop  # noqa: F401  (shop is a fixture)
from tests.commerce.test_order_money_stock_closure import _hdr, _run_together
from tests.sales.test_sale_date_policy import SALES, _confirm, _draft, _payload, _today, _world, clock, store  # noqa: F401

PRICE = 120_000


def _sell(env: CommerceTestEnv, qty: int = 1, **body: Any) -> dict[str, Any]:
    r = _confirm(env, _draft(env, _today(), qty=qty), **{"payment_status": "UNPAID_MANUAL", "customer_display_label": "Chị Lan", **body})
    assert r.status_code == 200, r.text
    return r.json()


def _collect(env: CommerceTestEnv, sale: dict[str, Any], amount: Any, key: str = "k1", user: Any = None, **body: Any) -> Any:
    return env.client.post(
        f"{SALES}/{sale['sale_id']}/collections",
        headers=_hdr(user or env.staff_a_user),
        json={"amount": amount, "idempotency_key": key, **body},
    )


def _reverse(env: CommerceTestEnv, sale: dict[str, Any], receipt: dict[str, Any], user: Any = None, reason: str = "Bấm nhầm đơn") -> Any:
    return env.client.post(
        f"{SALES}/{sale['sale_id']}/collections/{receipt['collection_id']}/reverse",
        headers=_hdr(user or env.bm_a_user),
        json={"reason": reason},
    )


def _return(env: CommerceTestEnv, sale: dict[str, Any], qty: int = 1, path: str = "/returns", **body: Any) -> Any:
    lines = [{"sale_line_id": sale["lines"][0]["line_id"], "return_quantity_sold": qty}]
    return env.client.post(
        f"/api/v1/finance{path}",
        headers=_hdr(env.bm_a_user),
        json={"sale_id": sale["sale_id"], "return_reason": "Khách đổi ý", "lines": lines, **body}
        if path == "/returns"
        else {"sale_id": sale["sale_id"], "lines": lines, **body},
    )


def _detail(env: CommerceTestEnv, sale: dict[str, Any]) -> dict[str, Any]:
    r = env.client.get(f"{SALES}/{sale['sale_id']}", headers=_hdr(env.staff_a_user))
    assert r.status_code == 200, r.text
    return r.json()


def _money(sale: dict[str, Any]) -> tuple[str, str, int, int]:
    return sale["collection_status"], sale["payment_status"], int(sale["collected_amount"]), int(sale["outstanding_amount"])


def _refused(r: Any, status: int, code: str) -> str:
    assert (r.status_code, r.json()["error_code"]) == (status, code), r.text
    return r.json()["message"]


def _list(env: CommerceTestEnv, **params: Any) -> tuple[list[str], str]:
    r = env.client.get(SALES, headers=_hdr(env.staff_a_user), params=params)
    assert r.status_code == 200, r.text
    return [i["sale_code"] for i in r.json()["items"]], r.json()["total_outstanding_amount"]


def _closing(env: CommerceTestEnv) -> dict[str, Any]:
    r = env.client.post(
        "/api/v1/branch-ops/closings/preview",
        headers=_hdr(env.bm_a_user),
        json={"location_id": env.loc_a_pub, "closing_date": _today().isoformat()},
    )
    assert r.status_code == 200, r.text
    return r.json()


# --- Taking the money ------------------------------------------------------------------------


def test_paid_in_two_parts_without_touching_the_sale(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store)
    assert _money(sale) == ("UNPAID", "UNPAID_MANUAL", 0, PRICE)
    row = "SELECT * FROM operational_sale_orders"
    before, books = _rows(store, row), _world(store)
    assert _list(store, owed_only=True) == ([sale["sale_code"]], str(PRICE))

    first = _collect(store, sale, 50_000)
    assert first.status_code == 200, first.text
    assert _money(first.json()) == ("PARTIAL", "UNPAID_MANUAL", 50_000, 70_000)
    assert _list(store, owed_only=True) == ([sale["sale_code"]], "70000")
    last = _collect(store, sale, "70000", "k2", payment_method="BANK_TRANSFER_MANUAL", payment_ref=" CK-01 ", note="Khách trả nốt")
    assert _money(last.json()) == ("PAID", "PAID_MANUAL", PRICE, 0)

    newest, oldest = last.json()["collections"]
    assert (newest["amount"], newest["payment_method"], newest["payment_ref"], newest["note"]) == (
        "70000", "BANK_TRANSFER_MANUAL", "CK-01", "Khách trả nốt",
    )
    assert (oldest["amount"], oldest["payment_method"], oldest["collected_on"]) == ("50000", "CASH_MANUAL", _today().isoformat())
    assert newest["collection_code"].startswith(f"PT-{_today():%Y%m%d}-") and newest["collected_by_display_name"]
    assert (_rows(store, row), _world(store)) == (before, books)  # sale, stock, cost, revenue and reports stay

    assert _list(store, owed_only=True) == ([], "0")
    assert _list(store, payment_status="PAID_MANUAL")[0] == [sale["sale_code"]]
    assert _list(store, payment_status="UNPAID_MANUAL")[0] == []
    orders = store.client.get("/api/v1/sales/orders", headers=_hdr(store.staff_a_user)).json()["items"]
    assert [o["payment_status"] for o in orders if o["external_order_id"] == sale["sale_code"]] == ["PAID_MANUAL"]
    printed = store.client.get(f"{SALES}/{sale['sale_id']}/receipt", headers=_hdr(store.staff_a_user)).json()
    assert (printed["collected_amount"], printed["outstanding_amount"]) == (str(PRICE), "0")


def test_never_more_than_what_is_owed(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store)
    assert "120.000 ₫" in _refused(_collect(store, sale, PRICE + 1), 409, "COLLECTION_EXCEEDS_DEBT")
    assert _collect(store, sale, 100_000).status_code == 200
    assert "20.000 ₫" in _refused(_collect(store, sale, 20_001, "k2"), 409, "COLLECTION_EXCEEDS_DEBT")
    assert _collect(store, sale, 20_000, "k2").status_code == 200
    _refused(_collect(store, sale, 1, "k3"), 409, "NOTHING_TO_COLLECT")
    assert _money(_detail(store, sale)) == ("PAID", "PAID_MANUAL", PRICE, 0)


@pytest.mark.parametrize("amount", [0, -1, "1000.5", 1000.0, "abc", True, "NaN", "Infinity", None])
def test_amount_must_be_whole_and_positive(store: CommerceTestEnv, amount: Any) -> None:  # noqa: F811
    sale = _sell(store)
    assert _collect(store, sale, amount).status_code == 422
    assert _rows(store, "SELECT count(*) AS n FROM operational_sale_collections") == [{"n": 0}]


def test_sale_paid_at_the_counter_draft_and_cancelled_take_no_receipt(store: CommerceTestEnv) -> None:  # noqa: F811
    paid = _sell(store, payment_status="PAID_MANUAL")
    assert _money(paid) == ("PAID", "PAID_MANUAL", PRICE, 0)
    _refused(_collect(store, paid, 1000), 409, "NOTHING_TO_COLLECT")
    draft = _detail(store, {"sale_id": _draft(store, _today())})
    assert _money(draft)[0::3] == ("NOTHING_DUE", 0)
    _refused(_collect(store, draft, 1000), 409, "SALE_NOT_COLLECTABLE")
    store.client.post(f"{SALES}/{draft['sale_id']}/cancel", headers=_hdr(store.bm_a_user), json={"reason": "Khách không mua"})
    _refused(_collect(store, draft, 1000), 409, "SALE_NOT_COLLECTABLE")
    assert _list(store, owed_only=True) == ([], "0")


def test_sending_the_same_receipt_twice_records_it_once(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store)
    assert _collect(store, sale, 50_000).json()["idempotent_replay"] is False
    again = _collect(store, sale, 50_000)
    assert (again.status_code, again.json()["idempotent_replay"], again.json()["outstanding_amount"]) == (200, True, "70000")
    _refused(_collect(store, sale, 60_000), 409, "IDEMPOTENCY_PAYLOAD_MISMATCH")
    _refused(_collect(store, sale, 50_000, payment_method="CARD_POS_MANUAL"), 409, "IDEMPOTENCY_PAYLOAD_MISMATCH")
    assert _money(_detail(store, sale))[2:] == (50_000, 70_000)


def test_two_cashiers_cannot_collect_the_same_debt(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store)
    results = _run_together(*(lambda k=k: _collect(store, sale, 80_000, k) for k in ("a", "b", "c")))
    assert sorted(r.status_code for r in results) == [200, 409, 409]
    assert _money(_detail(store, sale))[2:] == (80_000, 40_000)


# --- Undoing a wrong receipt -----------------------------------------------------------------


def test_wrong_receipt_is_undone_by_a_new_one(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store)
    receipt = _collect(store, sale, PRICE).json()["collections"][0]
    undone = _reverse(store, sale, receipt)
    assert undone.status_code == 200, undone.text
    assert _money(undone.json()) == ("UNPAID", "UNPAID_MANUAL", 0, PRICE)
    minus, plus = undone.json()["collections"]
    assert (minus["amount"], minus["reverses_code"], minus["note"]) == (str(-PRICE), receipt["collection_code"], "Bấm nhầm đơn")
    assert (plus["amount"], plus["is_reversed"], minus["is_reversed"]) == (str(PRICE), True, False)
    _refused(_reverse(store, sale, receipt), 409, "COLLECTION_ALREADY_REVERSED")
    _refused(_reverse(store, sale, minus), 409, "COLLECTION_IS_REVERSAL")
    assert _money(_collect(store, sale, PRICE, "k2").json())[0] == "PAID"  # and the right one can follow


def test_undoing_at_the_same_time_counts_once(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store)
    receipt = _collect(store, sale, 50_000).json()["collections"][0]
    results = _run_together(*(lambda: _reverse(store, sale, receipt) for _ in range(3)))
    assert sorted(r.status_code for r in results) == [200, 409, 409]
    assert _money(_detail(store, sale))[2:] == (0, PRICE)


def test_who_may_collect_and_who_may_undo(store: CommerceTestEnv) -> None:  # noqa: F811
    sale, other = _sell(store), _sell(store)
    _refused(_collect(store, sale, 1000, user=store.bm_b_user), 403, "LOCATION_ACCESS_DENIED")
    assert store.client.post(f"{SALES}/{sale['sale_id']}/collections", json={}).status_code == 401
    receipt = _collect(store, sale, 50_000).json()["collections"][0]
    assert _reverse(store, sale, receipt, store.staff_a_user).status_code == 403  # the cashier cannot undo it alone
    _refused(_reverse(store, sale, receipt, store.bm_b_user), 403, "LOCATION_ACCESS_DENIED")
    assert _reverse(store, sale, receipt, reason="  ").status_code == 422
    assert _reverse(store, other, receipt).status_code == 404  # a receipt of another sale
    assert _money(_detail(store, sale))[2:] == (50_000, 70_000)
    assert _reverse(store, sale, receipt, store.admin_user).status_code == 200


def test_audit_says_who_took_and_who_undid(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store)
    receipt = _collect(store, sale, 50_000).json()["collections"][0]
    done = _reverse(store, sale, receipt, reason="Khách an.nguyen@example.test, số 0901234567 trả nhầm đơn").json()
    rows = _rows(store, "SELECT * FROM central_audit_events WHERE event_action LIKE 'SALE_PAYMENT%' ORDER BY id")
    assert [(r["event_action"], r["severity"], r["target_id"], r["location_id"]) for r in rows] == [
        ("SALE_PAYMENT_COLLECTED", "INFO", sale["sale_code"], store.loc_a_id),
        ("SALE_PAYMENT_REVERSED", "WARNING", sale["sale_code"], store.loc_a_id),
    ]
    names = {u["id"]: u["username"] for u in _rows(store, "SELECT id, username FROM auth_users")}
    assert [names[r["actor_user_id"]] for r in rows] == [store.staff_a_user["username"], store.bm_a_user["username"]]
    assert json.loads(rows[0]["details_redacted_json"])["outstanding_after_vnd"] == "70000"
    for shown in (rows[1]["details_redacted_json"], done["collections"][0]["note"]):
        assert "0901234567" not in shown and "an.nguyen@" not in shown and "trả nhầm đơn" in shown
    with session_scope(store.settings) as s:
        assert verify_central_audit_chain(s, source_namespace=store.source_namespace)[::2] == (True, None)


# --- Goods brought back ----------------------------------------------------------------------


def test_goods_brought_back_lower_the_debt_first(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store, 3)  # 360,000
    quote = _return(store, sale, 1, "/returns/quote")
    assert quote.status_code == 200, quote.text
    assert (quote.json()["debt_reduction_amount"], quote.json()["outstanding_after_amount"]) == (str(PRICE), str(2 * PRICE))
    back = _return(store, sale)
    assert (back.status_code, back.json()["refund_amount"], back.json()["refund_status"]) == (201, "0", "NO_REFUND_UNPAID_ORDER")
    assert _money(_detail(store, sale)) == ("UNPAID", "UNPAID_MANUAL", 0, 2 * PRICE)
    _refused(_collect(store, sale, 2 * PRICE + 1), 409, "COLLECTION_EXCEEDS_DEBT")

    # 200,000 of 240,000 paid, then goods worth 120,000 come back: 40,000 clears the debt, 80,000 goes back.
    assert _collect(store, sale, 200_000).status_code == 200
    quote = _return(store, sale, 1, "/returns/quote").json()
    assert (quote["debt_reduction_amount"], quote["effective_refund_amount"], quote["outstanding_after_amount"]) == ("40000", "80000", "0")
    _refused(_return(store, sale, refund_amount="80001"), 409, "OVER_REFUND_BLOCKED")
    back = _return(store, sale)
    assert (back.json()["refund_amount"], back.json()["refund_status"]) == ("80000", "REFUNDED_MANUAL")
    assert _money(_detail(store, sale)) == ("PAID", "PAID_MANUAL", 200_000, 0)
    _refused(_collect(store, sale, 1, "k2"), 409, "NOTHING_TO_COLLECT")
    assert _return(store, sale).json()["refund_amount"] == str(PRICE)  # everything back, everything refunded


def test_part_payment_below_the_goods_kept_gives_no_refund(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store, 2)
    _collect(store, sale, 50_000)
    assert "nợ" in _refused(_return(store, sale, refund_amount="1"), 409, "OVER_REFUND_BLOCKED")
    back = _return(store, sale, refund_status="REFUNDED_MANUAL", refund_method="CASH_MANUAL")
    assert (back.status_code, back.json()["refund_amount"], back.json()["refund_status"]) == (201, "0", "NO_REFUND_UNPAID_ORDER")
    assert _money(_detail(store, sale))[2:] == (50_000, 70_000)


def test_everything_brought_back_unpaid_leaves_nothing_due(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store)
    assert _return(store, sale).status_code == 201
    assert _money(_detail(store, sale)) == ("NOTHING_DUE", "UNPAID_MANUAL", 0, 0)
    _refused(_collect(store, sale, 1000), 409, "NOTHING_TO_COLLECT")
    assert _list(store, owed_only=True) == ([], "0")


def test_sale_paid_later_is_refunded_like_any_other(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store, 2)
    _collect(store, sale, 2 * PRICE)
    r = store.client.get("/api/v1/finance/returnable-sales", headers=_hdr(store.bm_a_user))
    item = next(i for i in r.json()["items"] if i["sale_id"] == sale["sale_id"])
    assert (item["payment_status"], item["remaining_order_refundable_amount"], item["outstanding_amount"]) == (
        "PAID_MANUAL", str(2 * PRICE), "0",
    )
    back = _return(store, sale, refund_status="PENDING_MANUAL").json()
    assert back["refund_amount"] == str(PRICE)
    receipt = _detail(store, sale)["collections"][0]
    _refused(_reverse(store, sale, receipt), 409, "REFUND_PENDING")
    path = f"/api/v1/finance/returns/{back['return_id']}/refund"
    assert _refused(
        store.client.patch(path, headers=_hdr(store.bm_a_user), json={"refund_status": "REFUNDED_MANUAL", "refund_amount": str(PRICE + 1)}),
        409, "OVER_REFUND_BLOCKED",
    )
    assert store.client.patch(path, headers=_hdr(store.bm_a_user), json={"refund_status": "REFUNDED_MANUAL"}).status_code == 200
    _refused(_reverse(store, sale, receipt), 409, "REFUND_ALREADY_PAID")
    assert _money(_detail(store, sale)) == ("PAID", "PAID_MANUAL", 2 * PRICE, 0)


def test_collecting_while_goods_come_back_never_takes_too_much(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store, 2)
    paid, back = _run_together(lambda: _collect(store, sale, 2 * PRICE), lambda: _return(store, sale))
    assert back.status_code == 201, back.text
    refund = int(back.json()["refund_amount"])
    assert (paid.status_code, refund) in ((200, PRICE), (409, 0))
    money = _money(_detail(store, sale))
    assert money[2] - refund + money[3] == PRICE  # paid and kept, or still owed: the price of what the customer kept


# --- End of the day --------------------------------------------------------------------------


def test_closing_expects_only_money_that_came_in(store: CommerceTestEnv) -> None:  # noqa: F811
    _sell(store, payment_status="PAID_MANUAL")
    sale = _sell(store, 2)
    day = _closing(store)
    assert (day["system_net_revenue_vnd"], day["pos_cash_revenue_vnd"], day["pos_unpaid_revenue_vnd"]) == ("360000", "120000", "240000")
    assert day["expected_receipts_vnd"] == "120000"

    _collect(store, sale, 50_000)
    wrong = _collect(store, sale, 30_000, "k2", payment_method="BANK_TRANSFER_MANUAL").json()["collections"][0]
    day = _closing(store)
    assert (day["debt_collected_cash_vnd"], day["debt_collected_non_cash_vnd"], day["expected_receipts_vnd"]) == ("50000", "30000", "200000")
    _reverse(store, sale, wrong)
    _return(store, sale)
    day = _closing(store)
    assert (day["debt_collected_non_cash_vnd"], day["debt_returns_vnd"], day["system_net_revenue_vnd"]) == ("0", "120000", "240000")
    assert day["expected_receipts_vnd"] == "170000"  # 120,000 paid at the counter and 50,000 of the debt

    saved = store.client.post(
        "/api/v1/branch-ops/closings",
        headers=_hdr(store.bm_a_user),
        json={
            "location_id": store.loc_a_pub, "closing_date": _today().isoformat(),
            "declared_cash_vnd": "170000", "declared_transfer_vnd": "0",
        },
    )
    assert saved.status_code in (200, 201), saved.text
    assert (saved.json()["variance_vnd"], saved.json()["expected_receipts_vnd"]) == ("0", "170000")


def test_debt_paid_on_a_later_day_belongs_to_that_day(store: CommerceTestEnv) -> None:  # noqa: F811
    sale = _sell(store)
    _collect(store, sale, PRICE)
    with session_scope(store.settings) as s:  # as if the sale had been made two days ago
        for table, column in (("operational_sale_orders", "sale_date"), ("sales_orders", "order_date")):
            s.execute(text(f"UPDATE {table} SET {column} = :d"), {"d": _today() - timedelta(days=2)})
        s.commit()
    day = _closing(store)
    assert (day["system_net_revenue_vnd"], day["pos_unpaid_revenue_vnd"], day["expected_receipts_vnd"]) == ("0", "0", str(PRICE))


def test_closing_saved_before_receipts_existed_keeps_its_figures(store: CommerceTestEnv) -> None:  # noqa: F811
    _sell(store, payment_status="PAID_MANUAL")
    body = {"location_id": store.loc_a_pub, "closing_date": _today().isoformat(), "declared_cash_vnd": "100000", "declared_transfer_vnd": "0"}
    assert store.client.post("/api/v1/branch-ops/closings", headers=_hdr(store.bm_a_user), json=body).status_code in (200, 201)
    with session_scope(store.settings) as s:
        s.execute(text("UPDATE branch_daily_closings SET expected_receipts_vnd = NULL"))
        s.commit()
    (item,) = store.client.get("/api/v1/branch-ops/closings", headers=_hdr(store.bm_a_user)).json()["items"]
    assert (item["expected_receipts_vnd"], item["variance_vnd"]) == ("120000", "-20000")


# --- The table -------------------------------------------------------------------------------


def test_receipt_day_is_the_vietnam_day(store: CommerceTestEnv, clock: Any) -> None:  # noqa: F811
    sale = _sell(store)
    clock(datetime(2027, 1, 4, 17, 30, tzinfo=timezone.utc))  # 00:30 on the 5th in Vietnam
    assert _collect(store, sale, 1000).json()["collections"][0]["collected_on"] == "2027-01-05"


def test_revenue_reset_knows_the_receipts() -> None:
    order = [spec.table for spec in _DELETE_SPECS]
    assert order.index(OperationalSaleCollection.__tablename__) < order.index("operational_sale_orders")


def test_going_back_one_release_keeps_recorded_money(store: CommerceTestEnv) -> None:  # noqa: F811
    def _to(step: str, revision: str) -> None:
        dsn = store.engine.url.render_as_string(hide_password=False)
        with store.engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{store.schema_name}"'))
            getattr(command, step)(_make_alembic_config(conn, store.schema_name, dsn), revision)
            conn.commit()

    sale = _sell(store)
    _collect(store, sale, 50_000)
    _to("downgrade", "20270104_0068")
    assert _rows(store, "SELECT sum(amount) AS paid FROM operational_sale_collections") == [{"paid": 50_000}]
    _to("upgrade", "head")
    assert _money(_detail(store, sale))[2:] == (50_000, 70_000)


@pytest.mark.parametrize("name", [None, "", "   ", "Khách lẻ", " KHÁCH LẺ TẠI QUẦY ", "Khách mã KH-01", "---", "0901234567"])
def test_unpaid_sale_without_a_customer_name_is_refused_and_leaves_no_trace(store: CommerceTestEnv, name: str | None) -> None:
    sale_id = _draft(store, _today())
    before = _world(store)
    r = _confirm(store, sale_id, payment_status="UNPAID_MANUAL", customer_display_label=name)
    assert (r.status_code, r.json()["error_code"]) == (422, "CUSTOMER_NAME_REQUIRED"), r.text
    assert _world(store) == before
    kept = _detail(store, {"sale_id": sale_id})
    assert (kept["status"], kept["customer_display_label"]) == ("DRAFT", "Khách lẻ tại quầy")

    ok = _confirm(store, sale_id, payment_status="UNPAID_MANUAL", customer_display_label=" Chị Lan ")
    assert ok.status_code == 200, ok.text
    assert ok.json()["customer_display_label"] == "Chị Lan"


def test_the_name_may_come_from_the_draft_and_a_customer_code_alone_is_not_a_name(store: CommerceTestEnv) -> None:
    def draft(**body: Any) -> str:
        r = store.client.post(
            SALES, headers=_hdr(store.staff_a_user), json={**_payload(store, _today()), "payment_status": "UNPAID_MANUAL", **body}
        )
        assert r.status_code == 201, r.text  # a draft owes nothing yet, so it may still be nameless
        return str(r.json()["sale_id"])

    coded = {"customer_mode": "EXTERNAL_REF", "external_customer_ref": "KH-01"}
    refused = _confirm(store, draft(**coded))
    assert (refused.status_code, refused.json()["error_code"]) == (422, "CUSTOMER_NAME_REQUIRED")
    named = _confirm(store, draft(**coded, customer_display_label="Anh Minh"))
    assert (named.status_code, named.json()["customer_display_label"]) == (200, "Anh Minh")


def test_a_paid_sale_still_needs_no_name(store: CommerceTestEnv) -> None:
    r = _confirm(store, _draft(store, _today()))
    assert (r.status_code, r.json()["customer_display_label"]) == (200, "Khách lẻ tại quầy")
