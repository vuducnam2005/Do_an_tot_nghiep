"""W1-07 (POS-01): a counter sale is dated by the Vietnam day of the server; an earlier day needs a manager and a reason."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json
from typing import Any

import pytest

from app.db.session import session_scope
from app.modules.audit.redaction import sanitize_audit_text
from app.modules.audit.writer import verify_central_audit_chain
from app.modules.sales import operational_service
from tests.commerce.conftest import CommerceTestEnv, commerce_env  # noqa: F401
from tests.commerce.test_issue_costing import (  # noqa: F401  (shop is a fixture)
    _book,
    _opening,
    _receive,
    _rows,
    _sell_online,
    shop,
)
from tests.commerce.test_online_revenue_publication import _get, _metric, _publish, _snapshot_id, _state
from tests.commerce.test_order_money_stock_closure import _hdr, _run_together

SALES = "/api/v1/sales/operational-orders"
VN = timezone(timedelta(hours=7))
FUTURE = "Không thể xác nhận đơn cho ngày trong tương lai."
NOT_ALLOWED = "Bạn không có quyền ghi lùi ngày bán."
NEED_REASON = "Vui lòng nhập lý do ghi lùi ngày."
AUDIT = "SELECT * FROM central_audit_events WHERE event_action = 'SALE_BACKDATED'"
REASON = "Mất mạng cả chiều nên hôm sau mới nhập"


def _today() -> date:
    return datetime.now(VN).date()


def _day(offset: int) -> date:
    return _today() + timedelta(days=offset)


@pytest.fixture
def store(shop: CommerceTestEnv) -> CommerceTestEnv:  # noqa: F811
    """Branch A, where the cashier works, with ten units on the shelf."""
    _opening(shop, 10, location_id=shop.loc_a_id)
    return shop


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Set the server clock; with several moments each reading takes the next one and the last one stays."""

    def _set(*moments: datetime) -> None:
        left = list(moments)
        monkeypatch.setattr(
            operational_service, "_utc_now", lambda: (left.pop(0) if len(left) > 1 else left[0]).astimezone(timezone.utc)
        )

    return _set


def _payload(env: CommerceTestEnv, sold_on: date, qty: int = 1) -> dict[str, Any]:
    return {
        "location_id": env.loc_a_pub,
        "sale_date": sold_on.isoformat(),
        "lines": [{"product_id": env.prod_pub, "quantity_sold": qty}],
    }


def _draft(env: CommerceTestEnv, sold_on: date, user: dict[str, str] | None = None, qty: int = 1) -> str:
    r = env.client.post(SALES, headers=_hdr(user or env.bm_a_user), json=_payload(env, sold_on, qty))
    assert r.status_code == 201, r.text
    return str(r.json()["sale_id"])


def _confirm(env: CommerceTestEnv, sale_id: str, user: dict[str, str] | None = None, **body: Any) -> Any:
    return env.client.post(f"{SALES}/{sale_id}/confirm", headers=_hdr(user or env.bm_a_user), json=body)


def _world(env: CommerceTestEnv) -> dict[str, Any]:
    """Everything a sale may change: stock, cost, revenue book, publication, watermark, audit."""
    return _rows(
        env,
        """
        SELECT (SELECT sum(on_hand_quantity) FROM stock_balances) AS stock,
               (SELECT sum(verified_cost_pool_amount) FROM stock_balances) AS cost_pool,
               (SELECT count(*) FROM stock_ledger_entries) AS ledger,
               (SELECT count(*) FROM sale_line_cost_snapshots) AS costs,
               (SELECT count(*) FROM sales_orders) AS revenue_orders,
               (SELECT count(*) FROM sales_import_batches) AS batches,
               (SELECT count(*) FROM sales_import_jobs) AS jobs,
               (SELECT max(data_version) FROM sales_publish_state) AS data_version,
               (SELECT max(watermark_date) FROM namespace_ingestion_policies) AS watermark,
               (SELECT count(*) FROM central_audit_events WHERE event_action = 'SALE_BACKDATED') AS audits,
               (SELECT count(*) FROM operational_sale_orders WHERE status = 'CONFIRMED') AS confirmed
        """,
    )[0]


def _refused(r: Any, status: int, message: str) -> None:
    assert (r.status_code, r.json()["message"]) == (status, message), r.text


# --- The rule --------------------------------------------------------------------------------


@pytest.mark.parametrize("who", ["admin_user", "bm_a_user", "staff_a_user"])
@pytest.mark.parametrize("sold_on", [_day(1), date(2099, 1, 1)], ids=["tomorrow", "2099"])
def test_nobody_confirms_a_future_day(store: CommerceTestEnv, who: str, sold_on: date) -> None:
    user = getattr(store, who)
    sale_id = _draft(store, sold_on, user)
    before = _world(store)
    r = _confirm(store, sale_id, user)
    _refused(r, 422, FUTURE)
    assert r.json()["error_code"] == "SALE_DATE_IN_FUTURE"
    assert _world(store) == before
    if user is not store.staff_a_user:  # a reason does not open the future
        _refused(_confirm(store, sale_id, user, backdate_reason=REASON), 422, FUTURE)
        assert _world(store) == before


@pytest.mark.parametrize(
    ("moment", "sold_on"),
    [
        (datetime(2026, 12, 22, 17, 30, tzinfo=timezone.utc), date(2026, 12, 23)),  # 00:30 in Vietnam, still the 22nd in UTC
        (datetime(2026, 12, 23, 16, 59, tzinfo=timezone.utc), date(2026, 12, 23)),  # 23:59 in Vietnam
        (datetime(2026, 12, 31, 17, 0, tzinfo=timezone.utc), date(2027, 1, 1)),  # new year starts in Vietnam first
    ],
    ids=["00:30", "23:59", "new-year"],
)
def test_the_whole_vietnam_day_is_today(store: CommerceTestEnv, clock: Any, moment: datetime, sold_on: date) -> None:
    clock(moment)
    staff = store.staff_a_user
    done = _confirm(store, _draft(store, sold_on, staff), staff)
    assert done.status_code == 200, done.text
    assert (done.json()["status"], done.json()["sale_date"]) == ("CONFIRMED", sold_on.isoformat())
    _refused(_confirm(store, _draft(store, sold_on + timedelta(days=1), staff), staff), 422, FUTURE)
    _refused(_confirm(store, _draft(store, sold_on - timedelta(days=1), staff), staff), 403, NOT_ALLOWED)
    booked = _rows(store, "SELECT order_date FROM sales_orders")
    assert [r["order_date"] for r in booked] == [sold_on]
    assert _world(store)["audits"] == 0  # an ordinary sale is not an exception


def test_the_same_day_does_not_follow_the_utc_date(store: CommerceTestEnv, clock: Any) -> None:
    """One order day, two sides of UTC midnight: Vietnam is on the 23rd both times."""
    for moment in (datetime(2026, 12, 22, 23, 59, tzinfo=timezone.utc), datetime(2026, 12, 23, 0, 1, tzinfo=timezone.utc)):
        clock(moment)
        r = _confirm(store, _draft(store, date(2026, 12, 23), store.staff_a_user), store.staff_a_user)
        assert r.status_code == 200, r.text


def test_cashier_cannot_backdate_even_with_a_reason(store: CommerceTestEnv) -> None:
    sale_id = _draft(store, _day(-1), store.staff_a_user)
    before = _world(store)
    r = _confirm(store, sale_id, store.staff_a_user)
    _refused(r, 403, NOT_ALLOWED)
    assert r.json()["error_code"] == "BACKDATE_NOT_ALLOWED"
    _refused(_confirm(store, sale_id, store.staff_a_user, backdate_reason=REASON), 403, NOT_ALLOWED)
    assert _world(store) == before
    assert _rows(store, "SELECT status FROM operational_sale_orders") == [{"status": "DRAFT"}]
    # The cashier can put the draft back on today and sell.
    fixed = store.client.patch(f"{SALES}/{sale_id}", headers=_hdr(store.staff_a_user), json=_payload(store, _today()))
    assert fixed.status_code == 200, fixed.text
    assert _confirm(store, sale_id, store.staff_a_user).status_code == 200


@pytest.mark.parametrize("body", [{}, {"backdate_reason": None}, {"backdate_reason": "   "}], ids=["absent", "null", "blank"])
def test_manager_must_give_a_reason(store: CommerceTestEnv, body: dict[str, Any]) -> None:
    sale_id = _draft(store, _day(-1))
    before = _world(store)
    r = _confirm(store, sale_id, **body)
    _refused(r, 422, NEED_REASON)
    assert r.json()["error_code"] == "BACKDATE_REASON_REQUIRED"
    assert _world(store) == before


@pytest.mark.parametrize("who", ["admin_user", "bm_a_user"])
def test_backdating_is_recorded_with_who_when_where_and_why(store: CommerceTestEnv, who: str) -> None:
    user, sold_on = getattr(store, who), _day(-3)
    sale_id = _draft(store, sold_on, user)
    done = _confirm(store, sale_id, user, backdate_reason=f"  {REASON}  ")
    assert done.status_code == 200, done.text
    sale = done.json()
    assert (sale["status"], sale["sale_date"]) == ("CONFIRMED", sold_on.isoformat())
    assert datetime.fromisoformat(sale["confirmed_at"]).astimezone(VN).date() == _today()
    event = next(e for e in sale["events"] if e["event_type"] == "CONFIRMED_AND_ISSUED")
    assert (event["from_status"], event["to_status"]) == ("DRAFT", "CONFIRMED")
    assert REASON in event["summary_vi"] and sold_on.strftime("%d/%m/%Y") in event["summary_vi"]

    (row,) = _rows(store, AUDIT)
    (actor,) = _rows(store, "SELECT id, role FROM auth_users WHERE username = :u", u=user["username"])
    assert (row["event_action"], row["outcome"], row["target_id"]) == ("SALE_BACKDATED", "SUCCEEDED", sale["sale_code"])
    assert (row["actor_user_id"], row["actor_role"], row["location_id"]) == (actor["id"], actor["role"], store.loc_a_id)
    details = json.loads(row["details_redacted_json"])
    assert details == {
        "business_date": _today().isoformat(),
        "business_timezone": "Asia/Ho_Chi_Minh",
        "confirmed_at": details["confirmed_at"],
        "from_status": "DRAFT",
        "reason": REASON,
        "sale_date": sold_on.isoformat(),
        "to_status": "CONFIRMED",
    }
    assert datetime.fromisoformat(details["confirmed_at"]) == datetime.fromisoformat(sale["confirmed_at"]) == row["created_at"]
    with session_scope(store.settings) as s:
        assert verify_central_audit_chain(s, source_namespace=store.source_namespace) [::2] == (True, None)


def test_reason_is_kept_clean(store: CommerceTestEnv) -> None:
    sale_id = _draft(store, _day(-1))
    assert _confirm(store, sale_id, backdate_reason="x" * 201).status_code == 422
    assert _confirm(store, sale_id, backdate_reason="dòng\x00lạ").status_code == 422
    done = _confirm(store, sale_id, backdate_reason="Khách an.nguyen@example.test, số 0901234567 mua hôm qua")
    assert done.status_code == 200, done.text
    stored = _rows(store, AUDIT)[0]["details_redacted_json"]
    shown = done.json()["events"][0]["summary_vi"]
    for text_ in (stored, shown):
        assert "0901234567" not in text_ and "an.nguyen@" not in text_ and "mua hôm qua" in text_


def test_sale_code_survives_phone_masking() -> None:
    kept = "Đơn HDB-20261222-712882 nhập bù"
    assert sanitize_audit_text(kept) == (kept, False)
    assert sanitize_audit_text("HDB 0901234567, SĐT-0901234567") == ("HDB ***4567, SĐT-***4567", True)


# --- The check that counts is the one at confirmation -----------------------------------------


def test_day_that_became_future_while_the_order_was_open(store: CommerceTestEnv, clock: Any) -> None:
    morning = datetime(2026, 12, 23, 8, 0, tzinfo=VN)
    clock(morning)
    sale_id = _draft(store, morning.date())
    before = _world(store)
    clock(morning - timedelta(days=1))  # the server clock was corrected
    _refused(_confirm(store, sale_id), 422, FUTURE)
    clock(morning, morning - timedelta(days=1))  # and once more while waiting for the stock rows
    _refused(_confirm(store, sale_id), 422, FUTURE)
    assert _world(store) == before


def test_midnight_passes_while_waiting_for_stock(store: CommerceTestEnv, clock: Any) -> None:
    late = datetime(2026, 12, 23, 23, 59, 59, tzinfo=VN)
    clock(late)
    sale_id = _draft(store, late.date(), store.staff_a_user)
    before = _world(store)
    clock(late, late + timedelta(seconds=2))
    _refused(_confirm(store, sale_id, store.staff_a_user), 403, NOT_ALLOWED)
    assert _world(store) == before


def test_confirming_twice_at_once_sells_once(store: CommerceTestEnv) -> None:
    sale_id = _draft(store, _day(-1), qty=2)
    stock = _world(store)["stock"]
    answers: list[Any] = []
    call = lambda: answers.append(_confirm(store, sale_id, idempotency_key="confirm-w107", backdate_reason=REASON))  # noqa: E731
    _run_together(call, call)
    assert [r.status_code for r in answers] == [200, 200], [r.text for r in answers]
    assert sorted(r.json()["idempotent_replay"] for r in answers) == [False, True]
    after = _world(store)
    assert (after["stock"], after["revenue_orders"], after["audits"]) == (stock - 2, 1, 1)


def test_a_repeated_answer_still_works_after_midnight(store: CommerceTestEnv, clock: Any) -> None:
    evening = datetime(2026, 12, 23, 23, 50, tzinfo=VN)
    clock(evening)
    staff = store.staff_a_user
    sale_id = _draft(store, evening.date(), staff)
    assert _confirm(store, sale_id, staff, idempotency_key="late-1").status_code == 200
    clock(evening + timedelta(hours=1))
    again = _confirm(store, sale_id, staff, idempotency_key="late-1")
    assert again.status_code == 200 and again.json()["idempotent_replay"] is True, again.text


def test_date_of_a_confirmed_sale_is_final(store: CommerceTestEnv) -> None:
    sale_id = _draft(store, _today())
    assert _confirm(store, sale_id).status_code == 200
    before = _world(store)
    for user in (store.admin_user, store.bm_a_user, store.staff_a_user):
        r = store.client.patch(f"{SALES}/{sale_id}", headers=_hdr(user), json=_payload(store, _day(-1)))
        assert (r.status_code, r.json()["error_code"]) == (409, "OPERATIONAL_SALE_IMMUTABLE")
        r = _confirm(store, sale_id, user, backdate_reason=REASON)
        assert (r.status_code, r.json()["error_code"]) == (409, "OPERATIONAL_SALE_IMMUTABLE")
    assert _world(store) == before
    assert _rows(store, "SELECT sale_date FROM operational_sale_orders") == [{"sale_date": _today()}]


def test_other_branch_and_other_business_stay_out(store: CommerceTestEnv) -> None:
    sale_id = _draft(store, _day(-1))
    before = _world(store)
    r = _confirm(store, sale_id, store.bm_b_user, backdate_reason=REASON)
    assert (r.status_code, r.json()["error_code"]) == (403, "LOCATION_ACCESS_DENIED")
    assert store.client.post(f"{SALES}/{sale_id}/confirm", json={"backdate_reason": REASON}).status_code == 401
    _rows_update(store, "UPDATE operational_sale_orders SET source_namespace = 'another_business'")
    assert _confirm(store, sale_id, store.admin_user, backdate_reason=REASON).status_code == 404
    assert _world(store) == before


def _rows_update(env: CommerceTestEnv, sql: str) -> None:
    from sqlalchemy import text

    with session_scope(env.settings) as s:
        s.execute(text(sql))
        s.commit()


# --- Drafts, reports and the packages before this one -----------------------------------------


def test_drafts_never_reach_stock_or_reports(store: CommerceTestEnv) -> None:
    assert _confirm(store, _draft(store, _today())).status_code == 200
    _publish(store)
    before, figures, snapshot = _world(store), _metric(store, "gross_revenue", "distinct_orders"), _snapshot_id(store)
    drafts = [_draft(store, d, qty=3) for d in (_day(1), date(2099, 1, 1), _today(), _day(-1))]
    _refused(_confirm(store, drafts[0]), 422, FUTURE)
    assert _publish(store) == 0
    assert _world(store) == before
    assert _metric(store, "gross_revenue", "distinct_orders") == figures and figures["distinct_orders"] == 1
    assert _snapshot_id(store) == snapshot
    status = _get(store, "/api/v1/dashboard/data-status")
    assert (status["state"], status["pending_orders_count"]) == ("UP_TO_DATE", 0)
    options = _get(store, "/api/v1/sales/operational-workspace")
    assert (options["draft_orders_count"], options["confirmed_orders_count"]) == (4, 1)


def test_backdated_sale_is_reported_on_its_own_day(store: CommerceTestEnv) -> None:
    assert _confirm(store, _draft(store, _today())).status_code == 200
    past = _day(-2)
    assert _confirm(store, _draft(store, past, qty=2), backdate_reason=REASON).status_code == 200
    _publish(store)
    assert _state(store) == (2, 2)
    on = lambda d: _metric(store, "gross_revenue", start_date=d.isoformat(), end_date=d.isoformat())["gross_revenue"]  # noqa: E731
    assert (on(past), on(_day(-1)), on(_today())) == (2 * on(_today()), 0, on(_today()))
    assert _world(store)["watermark"] == _today()  # an earlier sale never moves the data day


def test_cost_lots_and_online_orders_are_untouched(store: CommerceTestEnv) -> None:
    """W1-03 cost and an online order next to a backdated counter sale."""
    _receive(store, 5, 10_000)  # branch B
    _sell_online(store, 1)
    payload = {**_payload(store, _day(-1)), "location_id": store.loc_b_pub}
    draft = store.client.post(SALES, headers=_hdr(store.admin_user), json=payload)
    done = _confirm(store, draft.json()["sale_id"], store.admin_user, backdate_reason=REASON)
    assert done.status_code == 200, done.text
    line = done.json()["lines"][0]
    assert (line["cost_basis_status_at_issue"], line["verified_unit_cost_at_issue"]) == ("VERIFIED_WEIGHTED_AVG", "10000")
    assert _book(store)[:2] == (3, 3)


def test_screen_is_told_the_server_day(store: CommerceTestEnv, clock: Any) -> None:
    clock(datetime(2026, 12, 22, 17, 30, tzinfo=timezone.utc))
    sale_id = _draft(store, date(2026, 12, 20), store.staff_a_user)
    for path in ("/api/v1/sales/operational-workspace", f"{SALES}/{sale_id}"):
        assert _get(store, path, store.staff_a_user)["business_date"] == "2026-12-23"
