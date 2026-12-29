"""W3-01 (INV-07): a daily check reports stock figures that no longer agree, and never corrects them."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
import json
from types import SimpleNamespace
from typing import Any

from alembic import command
import pytest
from sqlalchemy import select, text

from app.core.errors import DatabaseUnavailableError
from app.db.session import session_scope
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockLedgerEntry
from app.modules.jobs.models import PlatformJob
from app.modules.jobs.worker import PlatformJobWorker
from app.modules.ops import stock_reconciliation as checks
from tests.commerce.conftest import CommerceTestEnv, _make_alembic_config, commerce_env  # noqa: F401
from tests.commerce.test_issue_costing import (  # noqa: F401  (shop is a fixture)
    _finish,
    _order_online,
    _receive,
    _rows,
    _sell_at_counter,
    _sell_online,
    _take_back,
    shop,
)
from tests.commerce.test_pack_pricing import _hdr

URL = "/api/v1/ops/stock-reconciliation"
# 02:30 in Vietnam on 25 December is still 24 December in UTC.
NIGHT = datetime(2026, 12, 24, 19, 30, tzinfo=timezone.utc)
FIGURES = """
    SELECT (SELECT md5(string_agg(t::text, '|' ORDER BY id)) FROM stock_balances t) AS stock,
           (SELECT md5(string_agg(t::text, '|' ORDER BY id)) FROM stock_ledger_entries t) AS ledger,
           (SELECT md5(string_agg(t::text, '|' ORDER BY id)) FROM inventory_items t) AS totals,
           (SELECT md5(string_agg(t::text, '|' ORDER BY id)) FROM inventory_lots t) AS lots,
           (SELECT md5(string_agg(t::text, '|' ORDER BY id)) FROM commerce_orders t) AS orders
"""


def _run(env: CommerceTestEnv) -> dict[str, dict[str, Any]]:
    report = checks.run_stock_checks_read_only(env.settings, source_namespace=env.source_namespace)
    assert report["issue_count"] == sum(c["issue_count"] for c in report["checks"])
    return {c["key"]: c for c in report["checks"]}


def _found(env: CommerceTestEnv) -> list[tuple[str, str, int, int]]:
    return [(k, e["problem"], e["expected"], e["actual"]) for k, c in _run(env).items() for e in c["examples"]]


def _sql(env: CommerceTestEnv, statement: str, **params: Any) -> None:
    with session_scope(env.settings) as s:
        s.execute(text(statement), {"ns": env.source_namespace, "p": env.prod_id, "l": env.loc_b_id, **params})
        s.commit()


def _worker(env: CommerceTestEnv) -> PlatformJobWorker:
    return PlatformJobWorker(lambda: env.settings)


def _jobs(env: CommerceTestEnv) -> list[dict[str, Any]]:
    return _rows(env, "SELECT * FROM platform_jobs WHERE job_type = 'STOCK_RECONCILIATION' ORDER BY id")


def _add(env: CommerceTestEnv, row: Any) -> None:
    with session_scope(env.settings) as s:
        s.add(row)
        s.commit()


def _ledger_row(env: CommerceTestEnv, code: str, movement: str, delta: int, doc_type: str, doc: str) -> None:
    now = datetime.now(timezone.utc)
    before = 0 if delta > 0 else -delta
    _add(
        env,
        StockLedgerEntry(
            public_id=code, source_namespace=env.source_namespace, location_id=env.loc_b_id, product_id=env.prod_id,
            movement_type=movement, quantity_before=before, quantity_delta=delta, quantity_after=before + delta,
            cost_basis_status="UNVERIFIED_OPENING_COST", reference_doc_type=doc_type, reference_doc_id=doc, reference_code=code,
            reason="Dữ liệu kiểm tra", occurred_at=now, created_at=now,
        ),
    )  # fmt: skip


@pytest.fixture
def stocked(shop: CommerceTestEnv) -> CommerceTestEnv:  # noqa: F811
    _receive(shop, 20, 50_000)
    return shop


# --- What it finds -------------------------------------------------------------------------------


def test_real_sales_returns_and_receipts_raise_no_alarm(stocked: CommerceTestEnv) -> None:
    order = _sell_online(stocked, 3)
    _finish(stocked, order)
    _take_back(stocked, order, 1)
    _sell_at_counter(stocked, 2)
    _sell_online(stocked, 1)  # paid, still being prepared
    _order_online(stocked, 1)  # not paid yet
    assert _found(stocked) == []


def test_stock_changed_without_a_ledger_row(stocked: CommerceTestEnv) -> None:
    _sql(
        stocked,
        """UPDATE stock_balances SET on_hand_quantity = on_hand_quantity + 5, posted_movements_net = posted_movements_net + 5
           WHERE product_id = :p AND location_id = :l""",
    )
    _sql(stocked, "UPDATE inventory_items SET on_hand_quantity = on_hand_quantity + 5 WHERE product_id = :p")
    assert _found(stocked) == [("LEDGER_VS_STOCK", "LEDGER_DIFFERS", 20, 25)]


def test_ledger_row_of_a_store_that_has_no_stock_row(stocked: CommerceTestEnv) -> None:
    _sql(stocked, "UPDATE inventory_items SET on_hand_quantity = 0 WHERE product_id = :p")
    _sql(stocked, "DELETE FROM stock_balances WHERE product_id = :p AND location_id = :l")
    assert _found(stocked) == [("LEDGER_VS_STOCK", "LEDGER_DIFFERS", 20, 0)]


def test_opening_quantity_counts_once(stocked: CommerceTestEnv) -> None:
    """Older stock has only an opening figure; opened ledgers repeat that figure as their first row."""
    _sql(stocked, "UPDATE stock_balances SET opening_quantity = 7, on_hand_quantity = on_hand_quantity + 7 WHERE product_id = :p AND location_id = :l")
    _sql(stocked, "UPDATE inventory_items SET on_hand_quantity = on_hand_quantity + 7 WHERE product_id = :p")
    assert _found(stocked) == []
    _ledger_row(stocked, "sled_open", "OPENING_CUTOVER", 7, "CUTOVER", "scut_open")
    assert _found(stocked) == []


def test_product_total_that_no_longer_follows_the_stores(stocked: CommerceTestEnv) -> None:
    _sql(stocked, "UPDATE inventory_items SET on_hand_quantity = 99 WHERE product_id = :p")
    assert _found(stocked) == [("PRODUCT_TOTAL_VS_STOCK", "TOTAL_DIFFERS", 20, 99)]


def test_finished_order_that_never_left_the_stock(stocked: CommerceTestEnv) -> None:
    """The fault of ON-03, which the older check could not see."""
    order = _order_online(stocked, 2)
    _sql(stocked, "UPDATE commerce_orders SET order_status = 'COMPLETED' WHERE public_id = :o", o=order["order_id"])
    assert _found(stocked) == [("ORDERS_VS_ISSUES", "ISSUED_TOO_LITTLE", 2, 0)]
    example = _run(stocked)["ORDERS_VS_ISSUES"]["examples"][0]
    assert example["code"] == order["order_code"] and example["location"]


def test_orders_loaded_as_past_sales_are_not_reported(stocked: CommerceTestEnv) -> None:
    order = _order_online(stocked, 2)
    _sql(stocked, "UPDATE commerce_orders SET order_status = 'COMPLETED' WHERE public_id = :o", o=order["order_id"])
    _sql(
        stocked,
        """INSERT INTO commerce_order_events (order_id, event_type, actor_type, summary_vi, created_at)
           SELECT id, 'SYNTHETIC_PAYMENT_RECORDED', 'SYSTEM', 'Đơn nạp từ trước', now()
           FROM commerce_orders WHERE public_id = :o""",
        o=order["order_id"],
    )
    assert _found(stocked) == []


def test_goods_issued_twice_or_for_no_order(stocked: CommerceTestEnv) -> None:
    sale = _sell_at_counter(stocked, 3)
    _ledger_row(stocked, "sled_twice", "SALE_ISSUE", -3, "OPERATIONAL_SALE", sale["sale_id"])
    assert ("ORDERS_VS_ISSUES", "ISSUED_TOO_MUCH", 3, 6) in _found(stocked)
    _ledger_row(stocked, "sled_lost", "SALE_ISSUE", -3, "OPERATIONAL_SALE", "opso_missing")
    assert ("ORDERS_VS_ISSUES", "ISSUE_WITHOUT_ORDER", 0, 3) in _found(stocked)


def test_lots_against_stock(stocked: CommerceTestEnv) -> None:
    _add(
        stocked,
        InventoryLot(
            public_id="ilot_check", source_namespace=stocked.source_namespace, location_id=stocked.loc_b_id,
            product_id=stocked.prod_id, lot_code="LO-01", received_date=date(2026, 12, 1), remaining_quantity=12,
        ),
    )  # fmt: skip
    # part of the shelf has a lot: normal
    assert _found(stocked) == []
    _sql(stocked, "UPDATE products SET expiry_required = true WHERE id = :p")
    assert _found(stocked) == [("LOTS_VS_STOCK", "EXPIRY_MISSING", 20, 0)]
    _sql(stocked, "UPDATE inventory_lots SET expiry_date = DATE '2027-06-30', remaining_quantity = 20")
    assert _found(stocked) == []
    _sql(stocked, "UPDATE inventory_lots SET remaining_quantity = 23")
    assert _found(stocked) == [("LOTS_VS_STOCK", "LOTS_EXCEED_STOCK", 20, 23)]


def test_long_lists_are_counted_in_full_and_shown_in_part(stocked: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(checks, "EXAMPLES_PER_CHECK", 2)
    many = "SELECT 'SP' || n AS code, 'Hàng' AS name, NULL AS location, 0 AS expected, n AS actual, 'TOTAL_DIFFERS' AS problem FROM generate_series(1, 9) n WHERE :ns <> ''"
    monkeypatch.setattr(checks, "STOCK_CHECKS", (checks.StockCheck("X", "X", many),))
    found = _run(stocked)["X"]
    assert found["issue_count"] == 9 and [e["actual"] for e in found["examples"]] == [9, 8]


# --- Once a day, by itself -----------------------------------------------------------------------


def test_runs_once_per_vietnam_day(stocked: CommerceTestEnv) -> None:
    worker = _worker(stocked)
    assert worker.enqueue_daily_stock_check(stocked.settings, now=NIGHT - timedelta(hours=1)) is False  # 01:30
    assert worker.enqueue_daily_stock_check(stocked.settings, now=NIGHT) is True
    assert worker.enqueue_daily_stock_check(stocked.settings, now=NIGHT + timedelta(hours=5)) is False
    # A second process, or the same one after a restart, finds today's check already there.
    assert _worker(stocked).enqueue_daily_stock_check(stocked.settings, now=NIGHT + timedelta(hours=9)) is False
    assert [j["idempotency_key"] for j in _jobs(stocked)] == ["stock-check:2026-12-25"]
    assert worker.enqueue_daily_stock_check(stocked.settings, now=NIGHT + timedelta(days=1)) is True


def test_cancelled_check_stays_cancelled_for_the_day(stocked: CommerceTestEnv) -> None:
    _worker(stocked).enqueue_daily_stock_check(stocked.settings, now=NIGHT)
    _sql(stocked, "UPDATE platform_jobs SET status = 'CANCELLED'")
    assert _worker(stocked).enqueue_daily_stock_check(stocked.settings, now=NIGHT) is False


def test_nothing_to_check_before_the_ledger_is_opened(commerce_env: CommerceTestEnv) -> None:  # noqa: F811
    assert _worker(commerce_env).enqueue_daily_stock_check(commerce_env.settings, now=NIGHT) is False
    assert _jobs(commerce_env) == []


# --- What people see -----------------------------------------------------------------------------


def _read(env: CommerceTestEnv, user: dict[str, str] | None = None) -> Any:
    return env.client.get(URL, headers=_hdr(user or env.admin_user))


def test_result_is_shown_and_nothing_is_corrected(stocked: CommerceTestEnv) -> None:
    assert _read(stocked).json() == {
        "checked_at": None, "issue_count": 0, "checks": [], "is_running": False,
        "last_run_failed": False, "is_overdue": False, "can_run": True,
    }  # fmt: skip
    _sql(stocked, "UPDATE inventory_items SET on_hand_quantity = 99 WHERE product_id = :p")
    before = _rows(stocked, FIGURES)
    assert _worker(stocked).enqueue_daily_stock_check(stocked.settings, now=NIGHT)
    assert _read(stocked).json()["is_running"] is True
    assert _worker(stocked).run_once(stocked.settings) is True

    r = _read(stocked)
    assert r.status_code == 200 and "no-store" in r.headers["cache-control"]
    body = r.json()
    assert body["checked_at"] and body["issue_count"] == 1 and not body["is_running"] and not body["is_overdue"]
    assert [c["issue_count"] for c in body["checks"]] == [0, 1, 0, 0]
    example = body["checks"][1]["examples"][0]
    assert (example["expected"], example["actual"]) == (20, 99) and "Tổng tồn" in example["problem_vi"]
    assert _rows(stocked, FIGURES) == before

    # Old results are marked, and a later failure does not hide behind them.
    _sql(stocked, "UPDATE platform_jobs SET finished_at = finished_at - interval '2 days'")
    _sql(
        stocked,
        "INSERT INTO platform_jobs (public_id, source_namespace, job_type, trigger_type, status, checkpoint, attempt_count, max_attempts) "
        "VALUES ('pjob_failed', :ns, 'STOCK_RECONCILIATION', 'SCHEDULED', 'FAILED', 'EXECUTING', 3, 3)",
    )
    body = _read(stocked).json()
    assert body["is_overdue"] and body["last_run_failed"] and body["issue_count"] == 1


def test_run_now_uses_the_same_job(stocked: CommerceTestEnv) -> None:
    r = stocked.client.post("/api/v1/jobs", headers=_hdr(stocked.admin_user), json={"job_type": "STOCK_RECONCILIATION"})
    assert r.status_code in (200, 201, 202), r.text
    assert _worker(stocked).run_once(stocked.settings) is True
    assert [j["status"] for j in _jobs(stocked)] == ["SUCCEEDED"]
    listed = stocked.client.get("/api/v1/jobs", headers=_hdr(stocked.admin_user))
    assert listed.status_code == 200 and "STOCK_RECONCILIATION" in listed.text


def test_it_cannot_be_put_on_a_second_schedule(stocked: CommerceTestEnv) -> None:
    r = stocked.client.post(
        "/api/v1/jobs/schedules",
        headers=_hdr(stocked.admin_user),
        json={"name": "Đối soát", "job_type": "STOCK_RECONCILIATION", "interval_minutes": 60},
    )
    assert r.status_code == 422, r.text


def test_people_limited_to_a_store_cannot_read_or_start_it(stocked: CommerceTestEnv) -> None:
    for user in (stocked.bm_a_user, stocked.staff_a_user):
        assert _read(stocked, user).status_code == 403
        r = stocked.client.post("/api/v1/jobs", headers=_hdr(user), json={"job_type": "STOCK_RECONCILIATION"})
        assert r.status_code == 403, r.text
    assert stocked.client.get(URL).status_code == 401
    assert _jobs(stocked) == []


# --- Safety --------------------------------------------------------------------------------------


def test_the_database_refuses_a_write_during_the_check(stocked: CommerceTestEnv, monkeypatch: pytest.MonkeyPatch) -> None:
    def _write(session: Any, **_: Any) -> None:
        session.execute(text("UPDATE stock_balances SET on_hand_quantity = 0"))

    monkeypatch.setattr(checks, "run_stock_checks", _write)
    with pytest.raises(DatabaseUnavailableError) as refused:
        checks.run_stock_checks_read_only(stocked.settings, source_namespace=stocked.source_namespace)
    assert "read-only" in str(refused.value.__cause__)


def test_going_back_to_the_previous_release_removes_only_check_results(stocked: CommerceTestEnv) -> None:
    _worker(stocked).enqueue_daily_stock_check(stocked.settings, now=NIGHT)
    with session_scope(stocked.settings) as s:
        s.add(PlatformJob(public_id="pjob_other", source_namespace=stocked.source_namespace, job_type="ALERT_EVALUATION"))
        s.commit()
    before = _rows(stocked, FIGURES)
    steps: tuple[tuple[Callable[..., Any], str], ...] = ((command.downgrade, "20270105_0069"), (command.upgrade, "head"))
    for step, revision in steps:
        with stocked.engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{stocked.schema_name}"'))
            conn.commit()
            step(_make_alembic_config(conn, stocked.schema_name, stocked.engine.url.render_as_string(hide_password=False)), revision)
            conn.commit()
        assert [r["public_id"] for r in _rows(stocked, "SELECT public_id FROM platform_jobs")] == ["pjob_other"]
    assert _rows(stocked, FIGURES) == before


def test_forecast_refresh_runs_once_a_day_and_only_after_new_sales(stocked, monkeypatch) -> None:  # noqa: F811
    import app.modules.jobs.worker as worker_module

    in_use = {"fingerprint": "old"}
    monkeypatch.setattr(
        worker_module, "pin_active_snapshot", lambda _s: SimpleNamespace(manifest=SimpleNamespace(data_fingerprint="new"))
    )
    monkeypatch.setattr(
        worker_module.ScopedForecastRepository, "active_data_fingerprint", lambda _self: in_use["fingerprint"]
    )
    morning = NIGHT + timedelta(hours=1)
    assert _worker(stocked).enqueue_forecast_refresh(stocked.settings, now=NIGHT - timedelta(hours=1)) is False
    worker = _worker(stocked)
    assert worker.enqueue_forecast_refresh(stocked.settings, now=morning) is True
    assert worker.enqueue_forecast_refresh(stocked.settings, now=morning + timedelta(hours=5)) is False
    assert _worker(stocked).enqueue_forecast_refresh(stocked.settings, now=morning) is False, "another process, same day"
    in_use["fingerprint"] = "new"
    assert worker.enqueue_forecast_refresh(stocked.settings, now=morning + timedelta(days=1)) is False, "nothing new to learn"
    with session_scope(stocked.settings) as session:
        jobs = list(session.scalars(select(PlatformJob).where(PlatformJob.job_type == "ML_FORECAST_RETRAIN")))
    assert len(jobs) == 1
    params = json.loads(jobs[0].params_json)
    assert params["scopes"] == ["overall", "category", "product", "location"] and params["products_limit"] == 100
