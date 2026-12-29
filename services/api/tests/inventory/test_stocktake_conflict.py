"""W1-08 (INV-02): stock that moved after the count is settled by a choice, never by silently undoing the sales."""

from __future__ import annotations

import json
from typing import Any

import pytest
from sqlalchemy import text

from app.db.session import session_scope
from app.modules.audit.redaction import sanitize_audit_text
from app.modules.audit.writer import verify_central_audit_chain
from tests.commerce.conftest import CommerceTestEnv, commerce_env  # noqa: F401
from tests.commerce.test_issue_costing import (  # noqa: F401  (shop is a fixture)
    _book,
    _opening,
    _receive,
    _rows,
    _sell_at_counter,
    shop,
)
from tests.commerce.test_order_money_stock_closure import _hdr, _run_together

API = "/api/v1/inventory/stocktakes"
CHANGED = "STOCKTAKE_BOOK_CHANGED"
AUDIT = "SELECT * FROM central_audit_events WHERE event_action = 'STOCKTAKE_CONFLICT_RESOLVED'"
LEDGER = "SELECT * FROM stock_ledger_entries WHERE reference_doc_type = 'STOCKTAKE' ORDER BY id"


@pytest.fixture
def store(shop: CommerceTestEnv) -> CommerceTestEnv:  # noqa: F811
    """Ten units on the shelf of the branch the counter sells from."""
    _opening(shop, 10)
    return shop


def _count(env: CommerceTestEnv, counted: int, *, note: str | None = None) -> str:
    r = env.client.post(
        API,
        headers=_hdr(env.admin_user),
        json={
            "location_id": env.loc_b_pub,
            "notes": note,
            "lines": [{"product_id": env.prod_pub, "counted_quantity": counted}],
        },
    )
    assert r.status_code == 201, r.text
    return str(r.json()["stocktake_id"])


def _detail(env: CommerceTestEnv, stk: str, user: dict[str, str] | None = None) -> Any:
    return env.client.get(f"{API}/{stk}", headers=_hdr(user or env.admin_user))


def _conflict(env: CommerceTestEnv, stk: str) -> dict[str, Any]:
    r = _detail(env, stk)
    assert r.status_code == 200, r.text
    assert r.json()["conflict"] is not None
    return dict(r.json()["conflict"])


def _post(env: CommerceTestEnv, stk: str, user: dict[str, str] | None = None, **body: Any) -> Any:
    return env.client.post(f"{API}/{stk}/post", headers=_hdr(user or env.admin_user), json=body)


def _refused(r: Any, code: str) -> None:
    assert (r.status_code, r.json()["error_code"]) == (409, code), r.text


def _untouched(env: CommerceTestEnv, stk: str, on_hand: int) -> None:
    assert _book(env)[0] == on_hand
    assert _rows(env, LEDGER) == []
    assert _rows(env, AUDIT) == []
    assert _detail(env, stk).json()["status"] == "DRAFT"


def test_no_choice_is_refused_and_changes_nothing(store: CommerceTestEnv) -> None:
    stk = _count(store, 10)
    _sell_at_counter(store, 3)
    _refused(_post(store, stk), CHANGED)
    _untouched(store, stk, 7)
    line = _detail(store, stk).json()["lines"][0]
    assert (line["book_quantity"], line["counted_quantity"], line["posted_delta"]) == (10, 10, None)


@pytest.mark.parametrize(("counted", "left"), [(10, 7), (8, 5), (12, 9)], ids=["matches", "short", "over"])
def test_keep_difference_keeps_the_sales(store: CommerceTestEnv, counted: int, left: int) -> None:
    stk = _count(store, counted)
    _sell_at_counter(store, 3)
    r = _post(store, stk, conflict_resolution="KEEP_DIFFERENCE", idempotency_key="keep-diff-1")
    assert r.status_code == 200, r.text
    line = r.json()["lines"][0]
    assert (line["book_quantity"], line["counted_quantity"], line["posted_delta"]) == (10, counted, counted - 10)
    assert _book(store)[0] == left
    rows = _rows(store, LEDGER)
    assert [(e["quantity_before"], e["quantity_delta"], e["quantity_after"]) for e in rows] == (
        [] if counted == 10 else [(7, counted - 10, left)]
    )
    assert all("giữ chênh lệch lúc đếm" in e["reason"] for e in rows)
    again = _post(store, stk, conflict_resolution="KEEP_DIFFERENCE", idempotency_key="keep-diff-1")
    assert (again.status_code, again.json()["idempotent_replay"]) == (200, True)
    _refused(_post(store, stk, conflict_resolution="KEEP_DIFFERENCE"), "STOCKTAKE_ALREADY_POSTED")
    assert _book(store)[0] == left
    assert len(_rows(store, AUDIT)) == 1


def test_keep_count_takes_the_counted_number(store: CommerceTestEnv) -> None:
    stk = _count(store, 10)
    _sell_at_counter(store, 3)
    r = _post(store, stk, conflict_resolution="KEEP_COUNT", conflict_token=_conflict(store, stk)["token"])
    assert r.status_code == 200, r.text
    assert r.json()["lines"][0]["posted_delta"] == 3
    assert _book(store)[0] == 10
    assert [e["movement_type"] for e in _rows(store, LEDGER)] == ["STOCKTAKE_GAIN"]


def test_a_sale_after_the_preview_needs_a_new_look_before_the_count_wins(store: CommerceTestEnv) -> None:
    stk = _count(store, 10)
    _sell_at_counter(store, 3)
    old = _conflict(store, stk)["token"]
    _sell_at_counter(store, 1)
    _refused(_post(store, stk, conflict_resolution="KEEP_COUNT", conflict_token=old), CHANGED)
    _refused(_post(store, stk, conflict_resolution="KEEP_COUNT"), CHANGED)
    _untouched(store, stk, 6)
    # The difference stays right whatever is sold meanwhile, so it needs no second look.
    assert _post(store, stk, conflict_resolution="KEEP_DIFFERENCE", conflict_token=old).status_code == 200
    assert _book(store)[0] == 6


def test_the_conflict_shows_count_book_stock_and_what_moved(store: CommerceTestEnv) -> None:
    stk = _count(store, 9)
    assert _detail(store, stk).json()["conflict"] is None
    first, second = _sell_at_counter(store, 2), _sell_at_counter(store, 1)
    c = _conflict(store, stk)
    assert c["can_keep_difference"] is True
    line = c["lines"][0]
    assert {k: line[k] for k in ("counted_quantity", "book_quantity", "current_quantity")} == {
        "counted_quantity": 9,
        "book_quantity": 10,
        "current_quantity": 7,
    }
    assert (line["quantity_if_keep_difference"], line["quantity_if_keep_count"]) == (6, 9)
    assert [(m["reference_code"], m["quantity_delta"]) for m in line["movements"]] == [
        (second["sale_code"], -1),
        (first["sale_code"], -2),
    ]
    assert (line["movements_total"], line["unexplained_delta"]) == (2, 0)
    assert "cost" not in json.dumps(c)
    listed = store.client.get(API, headers=_hdr(store.admin_user)).json()["items"]
    assert [i["conflict"] for i in listed] == [None]
    assert _post(store, stk, conflict_resolution="KEEP_DIFFERENCE").status_code == 200
    assert _detail(store, stk).json()["conflict"] is None


def test_a_change_the_ledger_does_not_explain_is_reported(store: CommerceTestEnv) -> None:
    stk = _count(store, 10)
    _sell_at_counter(store, 3)
    with session_scope(store.settings) as s:
        s.execute(
            text("UPDATE stocktake_sessions SET freeze_book_at = now() + interval '1 minute' WHERE public_id = :i"), {"i": stk}
        )
        s.commit()
    line = _conflict(store, stk)["lines"][0]
    assert (line["movements"], line["movements_total"], line["unexplained_delta"]) == ([], 0, -3)


def test_a_difference_larger_than_the_stock_left_is_refused(store: CommerceTestEnv) -> None:
    stk = _count(store, 2)
    _sell_at_counter(store, 3)
    assert _conflict(store, stk)["can_keep_difference"] is False
    _refused(_post(store, stk, conflict_resolution="KEEP_DIFFERENCE"), "STOCKTAKE_DIFFERENCE_NOT_APPLICABLE")
    _untouched(store, stk, 7)


def test_goods_that_came_and_went_leave_no_conflict(store: CommerceTestEnv) -> None:
    stk = _count(store, 9)
    _sell_at_counter(store, 3)
    _receive(store, 3, 20_000)
    assert _detail(store, stk).json()["conflict"] is None
    assert _post(store, stk).status_code == 200
    assert _book(store)[0] == 9
    assert _rows(store, AUDIT) == []


def test_keeping_a_zero_difference_leaves_the_proven_cost_alone(store: CommerceTestEnv) -> None:
    _receive(store, 10, 20_000)
    stk = _count(store, 20)
    _sell_at_counter(store, 4)
    before = _book(store)
    assert _post(store, stk, conflict_resolution="KEEP_DIFFERENCE").status_code == 200
    assert _book(store) == before


def test_the_old_way_to_overwrite_later_sales_is_gone(store: CommerceTestEnv) -> None:
    stk = _count(store, 10)
    _sell_at_counter(store, 3)
    assert _post(store, stk, refresh_book_if_changed=True).status_code == 422
    _untouched(store, stk, 7)


def test_the_choice_is_audited(store: CommerceTestEnv) -> None:
    stk = _count(store, 8, note="n" * 500)
    _sell_at_counter(store, 3)
    assert _post(store, stk, conflict_resolution="KEEP_DIFFERENCE").status_code == 200
    (event,) = _rows(store, AUDIT)
    details = json.loads(event["details_redacted_json"])
    assert (event["target_id"], event["severity"], event["location_id"]) == (stk, "WARNING", store.loc_b_id)
    assert details["resolution"] == "KEEP_DIFFERENCE"
    assert details["lines"] == [
        {"product": store.prod_pub, "counted": 8, "book_at_count": 10, "stock_before": 7, "stock_after": 5}
    ]
    code = _detail(store, stk).json()["stocktake_code"]
    assert code in event["summary_vi"]
    reason = _rows(store, LEDGER)[0]["reason"]
    assert len(reason) <= 500 and reason.endswith("giữ chênh lệch lúc đếm")
    with session_scope(store.settings) as s:
        assert verify_central_audit_chain(s, source_namespace=store.source_namespace)[::2] == (True, None)


def test_stocktake_codes_are_not_masked_as_phone_numbers() -> None:
    assert sanitize_audit_text("Phiếu KK-20261223-123456 xong") == ("Phiếu KK-20261223-123456 xong", False)
    assert sanitize_audit_text("Gọi 0912 345 678")[1] is True


def test_other_branches_and_staff_without_the_right_are_kept_out(store: CommerceTestEnv) -> None:
    stk = _count(store, 10)
    _sell_at_counter(store, 3)
    assert _detail(store, stk, store.bm_a_user).status_code == 403
    for user in (store.bm_a_user, store.staff_a_user):
        assert _post(store, stk, user, conflict_resolution="KEEP_DIFFERENCE").status_code == 403
    _untouched(store, stk, 7)


@pytest.mark.parametrize("body", [{"conflict_resolution": "KEEP_ALL"}, {"conflict_token": "xyz"}])
def test_unknown_choices_are_refused(store: CommerceTestEnv, body: dict[str, str]) -> None:
    stk = _count(store, 10)
    assert _post(store, stk, **body).status_code == 422


def test_a_sale_racing_with_the_posting_is_never_lost(store: CommerceTestEnv) -> None:
    stk = _count(store, 8)
    _sell_at_counter(store, 3)
    results = _run_together(
        lambda: _post(store, stk, conflict_resolution="KEEP_DIFFERENCE").status_code,
        lambda: _sell_at_counter(store, 1)["status"],
    )
    assert sorted(map(str, results)) == ["200", "CONFIRMED"]
    assert _book(store)[0] == 4  # 10 - 3 - 1 sold, 2 missing at the count
