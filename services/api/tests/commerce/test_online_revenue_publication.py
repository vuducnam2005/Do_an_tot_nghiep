"""W1-04: a completed online order and its returns reach the published reports exactly once, on the Vietnam date."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

import pytest
from sqlalchemy import func, select, update

from app.ai.context_builder import build_ai_context_from_analytics
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.db.session import session_scope
from app.ml.source import pin_active_snapshot
from app.modules.analytics.schemas import BusinessAnalyticsResponse
from app.modules.commerce.fulfillment_service import process_commerce_outbox_batch
from app.modules.commerce.models import CommerceOrder, CommerceOrderItem, CommerceOutboxEvent
from app.modules.finance.models import SaleLineCostSnapshot, SalesCustomerReturn, SalesCustomerReturnLine
from app.modules.sales.models import SalesImportBatch, SalesImportJob, SalesOrder, SalesOrderItem, SalesPublishState
from app.modules.sales.worker import SalesImportWorker
from tests.commerce.conftest import CommerceTestEnv
from tests.test_executive_dashboard_excel import (
    BRANCH_SHEETS,
    CHAIN_SHEETS,
    check_look,
    column_of,
    export_workbook,
    header_row,
)
from tests.commerce.test_order_money_stock_closure import (
    PRICE,
    _complete_pickup,
    _hdr,
    _pay,
    _place,
    _qc,
    _reconciliation_report,
    _return_request,
    _returns,
    _run_together,
)


def _sync(env: CommerceTestEnv) -> dict[str, int]:
    with session_scope(env.settings) as s:
        return process_commerce_outbox_batch(s, limit=50)


def _publish(env: CommerceTestEnv, **options: Any) -> int:
    worker = SalesImportWorker(lambda: env.settings)
    done = 0
    while worker.run_once(env.settings, **options):
        done += 1
        assert done < 20
    return done


def _complete(env: CommerceTestEnv, *, qty: int = 1, at: datetime | None = None, location: str | None = None) -> dict[str, Any]:
    order = _place(env, qty=qty, location=location)
    _pay(env, order)
    _complete_pickup(env, order)
    if at is not None:
        with session_scope(env.settings) as s:
            s.execute(update(CommerceOrder).where(CommerceOrder.public_id == order["order_id"]).values(completed_at=at))
            s.commit()
    return order


def _item_id(env: CommerceTestEnv, order: dict[str, Any]) -> int:
    with session_scope(env.settings) as s:
        return int(
            s.scalar(
                select(CommerceOrderItem.id)
                .join(CommerceOrder, CommerceOrder.id == CommerceOrderItem.order_id)
                .where(CommerceOrder.public_id == order["order_id"])
            )
        )


def _take_back(env: CommerceTestEnv, order: dict[str, Any], qty: int, disposition: str = "RESTOCK_SELLABLE") -> dict[str, Any]:
    asked = _return_request(env, order, {_item_id(env, order): qty})
    assert asked.status_code in (200, 201), asked.text
    ret = next(r for r in _returns(env, order) if r["status"] == "REQUESTED")
    done = _qc(env, ret, disposition)
    assert done.status_code == 200, done.text
    return ret


def _state(env: CommerceTestEnv) -> tuple[int, int]:
    with session_scope(env.settings) as s:
        row = s.scalar(select(SalesPublishState).where(SalesPublishState.source_namespace == env.source_namespace))
        return (int(row.data_version), int(row.published_version)) if row else (0, 0)


def _jobs(env: CommerceTestEnv) -> list[str]:
    with session_scope(env.settings) as s:
        return list(s.scalars(select(SalesImportJob.status).order_by(SalesImportJob.id)))


def _count(env: CommerceTestEnv, model: Any) -> int:
    with session_scope(env.settings) as s:
        return int(s.scalar(select(func.count()).select_from(model)) or 0)


def _get(env: CommerceTestEnv, path: str, user: dict[str, str] | None = None, **params: Any) -> dict[str, Any]:
    r = env.client.get(path, headers=_hdr(user or env.admin_user), params=params)
    assert r.status_code == 200, r.text
    return r.json()


def _metric(env: CommerceTestEnv, *ids: str, user: dict[str, str] | None = None, **filters: Any) -> dict[str, Any]:
    r = env.client.post(
        "/api/v1/metrics/query", headers=_hdr(user or env.admin_user), json={"metric_ids": list(ids), "filters": filters}
    )
    assert r.status_code == 200, r.text
    return {k: v["value"] for k, v in r.json()["metrics"].items()}


def _snapshot_id(env: CommerceTestEnv) -> str | None:
    return load_active_gold_snapshot(PipelinePaths.from_settings(env.settings), verify_checksums=True).manifest.snapshot_id


def _utc(day: int, hour: int, minute: int = 0) -> datetime:
    """A moment given in Vietnam time (UTC+7), as stored in UTC."""
    return datetime(2026, 12, day, hour, minute, tzinfo=timezone(timedelta(hours=7))).astimezone(timezone.utc)


# --- Exactly one publication per completed order ---------------------------------------------


def test_completed_order_makes_exactly_one_publish_request(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _complete(env)
    assert _get(env, "/api/v1/dashboard/data-status")["state"] == "INCOMPLETE"  # sold, not yet in the revenue book
    _sync(env)
    _sync(env)
    assert _jobs(env) == ["QUEUED"]
    assert _state(env) == (1, 0)
    waiting = _get(env, "/api/v1/dashboard/data-status")
    assert (waiting["state"], waiting["pending_orders_count"]) == ("UPDATING", 1)
    assert _get(env, f"/api/v1/commerce/admin/orders/{order['order_id']}")["report_status"]["state"] == "UPDATING"

    assert _publish(env) == 1
    assert _jobs(env) == ["SUCCEEDED"]
    assert _state(env) == (1, 1)
    assert _metric(env, "gross_revenue", "distinct_orders") == {"gross_revenue": PRICE, "distinct_orders": 1}
    ready = _get(env, "/api/v1/dashboard/data-status")
    assert (ready["state"], ready["pending_orders_count"]) == ("UP_TO_DATE", 0)
    assert ready["snapshot_id"] == _snapshot_id(env) and ready["published_at"]
    assert _get(env, f"/api/v1/commerce/admin/orders/{order['order_id']}")["report_status"]["state"] == "UPDATED"


def test_replayed_sync_event_and_publish_never_double_revenue(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _complete(env)
    _sync(env)
    _publish(env)
    with session_scope(env.settings) as s:  # the same event delivered again after a timeout
        s.execute(update(CommerceOutboxEvent).values(status="PENDING"))
        s.commit()
    _sync(env)
    assert _publish(env) == 0
    assert _count(env, SalesOrder) == 1 and _jobs(env) == ["SUCCEEDED"] and _state(env) == (1, 1)
    assert _metric(env, "gross_revenue") == {"gross_revenue": PRICE}


def test_two_workers_at_once_record_one_order_and_one_job(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _complete(env)
    _run_together(lambda: _sync(env), lambda: _sync(env), lambda: _sync(env))
    _sync(env)
    assert _count(env, SalesOrder) == 1
    assert _jobs(env) == ["QUEUED"]
    assert _state(env) == (1, 0)
    _run_together(lambda: _publish(env), lambda: _publish(env))
    assert _state(env) == (1, 1)
    assert _metric(env, "gross_revenue") == {"gross_revenue": PRICE}


def test_order_completed_while_another_publish_waits_is_included_once(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _complete(env)
    _sync(env)
    _complete(env)
    _sync(env)
    assert _jobs(env) == ["QUEUED", "QUEUED"] and _state(env) == (2, 0)
    _publish(env)
    assert _state(env) == (2, 2)
    assert _metric(env, "gross_revenue", "distinct_orders") == {"gross_revenue": 2 * PRICE, "distinct_orders": 2}


def test_failed_publish_keeps_old_reports_then_one_retry_finishes(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _complete(env)
    _sync(env)
    _publish(env)
    before = _snapshot_id(env)
    _complete(env)
    _sync(env)
    _publish(env, fail_before_gold_publish=True)

    assert _snapshot_id(env) == before
    assert _metric(env, "gross_revenue") == {"gross_revenue": PRICE}  # old figures stay readable
    failed = _get(env, "/api/v1/dashboard/data-status")
    assert (failed["state"], failed["can_refresh"], failed["pending_orders_count"]) == ("FAILED", True, 1)

    refresh = "/api/v1/dashboard/data-status/refresh"
    assert env.client.post(refresh, headers=_hdr(env.staff_a_user)).status_code == 403
    r = env.client.post(refresh, headers=_hdr(env.admin_user))
    assert r.status_code == 202, r.text
    assert r.json()["state"] == "UPDATING"  # queued is not finished
    assert env.client.post(refresh, headers=_hdr(env.admin_user)).status_code == 202
    assert _jobs(env) == ["SUCCEEDED", "FAILED", "QUEUED"]
    assert _publish(env) == 1
    assert _metric(env, "gross_revenue") == {"gross_revenue": 2 * PRICE}
    assert _snapshot_id(env) != before
    assert _get(env, "/api/v1/dashboard/data-status")["state"] == "UP_TO_DATE"


def test_next_order_publishes_what_an_earlier_failure_left_behind(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    first = _complete(env)
    _sync(env)
    _publish(env, fail_before_gold_publish=True)
    _complete(env)
    _sync(env)
    _publish(env)
    assert _metric(env, "gross_revenue") == {"gross_revenue": 2 * PRICE}
    assert _get(env, "/api/v1/dashboard/data-status")["state"] == "UP_TO_DATE"
    assert _get(env, f"/api/v1/commerce/admin/orders/{first['order_id']}")["report_status"]["state"] == "UPDATED"


# --- Vietnam business date --------------------------------------------------------------------


@pytest.mark.parametrize(
    ("completed", "expected"),
    [
        (_utc(20, 0, 30), date(2026, 12, 20)),
        (_utc(20, 6, 59), date(2026, 12, 20)),
        (_utc(20, 7, 0), date(2026, 12, 20)),
        (_utc(20, 23, 59), date(2026, 12, 20)),
        (_utc(21, 0, 0), date(2026, 12, 21)),
    ],
)
def test_sale_date_is_the_vietnam_day_everywhere(commerce_env: CommerceTestEnv, completed: datetime, expected: date) -> None:
    env = commerce_env
    order = _complete(env, at=completed)
    _sync(env)
    _publish(env)
    with session_scope(env.settings) as s:
        assert s.scalar(select(SalesOrder.order_date)) == expected
        assert s.scalar(select(CommerceOrder.completed_at)) == completed  # the original moment is untouched
    day = expected.isoformat()
    ba = _get(env, "/api/v1/analytics/overview")
    assert [p["date"] for p in ba["daily_trend"]] == [day]
    assert _get(env, "/api/v1/analytics/overview", start_date=day, end_date=day)["total_revenue"] == PRICE
    report = _get(env, "/api/v1/reports/preview", report_type="daily_revenue")
    assert [row["date"] for row in report["rows"]] == [day]
    assert _metric(env, "gross_revenue", start_date=day, end_date=day) == {"gross_revenue": PRICE}
    assert _get(env, "/api/v1/dashboard/data-status")["latest_data_date"] == day
    assert _get(env, f"/api/v1/commerce/admin/orders/{order['order_id']}")["report_status"]["sale_date"] == day


# --- Returns and net revenue ------------------------------------------------------------------


def test_full_return_lowers_net_revenue_once_and_keeps_the_sale(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _complete(env, qty=2)
    _sync(env)
    _publish(env)
    ret = _take_back(env, order, 2)
    assert _jobs(env) == ["SUCCEEDED", "QUEUED"] and _state(env) == (2, 1)
    assert _qc(env, ret).json()["idempotent_replay"] is True
    _sync(env)
    assert _count(env, SalesCustomerReturn) == 1 and _jobs(env) == ["SUCCEEDED", "QUEUED"]
    _publish(env)
    assert _publish(env) == 0
    assert _metric(env, "gross_revenue", "returned_revenue", "net_revenue") == {
        "gross_revenue": 2 * PRICE,
        "returned_revenue": 2 * PRICE,
        "net_revenue": 0,
    }
    with session_scope(env.settings) as s:
        assert int(s.scalar(select(SalesOrder.total_revenue))) == 2 * PRICE  # the original sale is not rewritten
        assert int(s.scalar(select(SalesOrderItem.quantity))) == 2
    status = _get(env, f"/api/v1/commerce/admin/orders/{order['order_id']}")["report_status"]
    assert status["state"] == "UPDATED"
    assert [(r["returned_revenue_vnd"], r["state"]) for r in status["returns"]] == [(2 * PRICE, "UPDATED")]


def test_partial_returns_add_up_with_sale_time_price(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _complete(env, qty=3)
    _sync(env)
    with session_scope(env.settings) as s:  # an indivisible line total, and a price change after the sale
        s.execute(update(CommerceOrderItem).values(line_net_vnd=100_000))
        s.execute(update(SalesOrderItem).values(line_revenue=100_000))
        s.execute(update(SalesOrder).values(total_revenue=100_000))
        s.commit()
    seen = []
    for disposition in ("RESTOCK_SELLABLE", "QUARANTINE_DAMAGED", "NO_PHYSICAL_RETURN"):
        _take_back(env, order, 1, disposition)
        _publish(env)
        seen.append(_metric(env, "net_revenue")["net_revenue"])
    assert seen == [66_667, 33_333, 0]
    with session_scope(env.settings) as s:
        rows = s.execute(
            select(SalesCustomerReturnLine.item_condition, SalesCustomerReturn.total_restocked_base_qty,
                   SalesCustomerReturn.total_damaged_base_qty, SalesCustomerReturn.total_not_returned_base_qty)
            .join(SalesCustomerReturn, SalesCustomerReturn.id == SalesCustomerReturnLine.customer_return_id)
            .order_by(SalesCustomerReturnLine.id)
        ).all()
    assert [tuple(r) for r in rows] == [("RESTOCKABLE", 1, 0, 0), ("DAMAGED", 0, 1, 0), ("NOT_RETURNED", 0, 0, 1)]


def test_parallel_return_approval_is_recorded_once(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _complete(env, qty=2)
    _sync(env)
    _return_request(env, order, {_item_id(env, order): 1})
    ret = _returns(env, order)[0]
    results = _run_together(lambda: _qc(env, ret), lambda: _qc(env, ret))
    assert sorted(r.json()["idempotent_replay"] for r in results) == [False, True]
    assert _count(env, SalesCustomerReturn) == 1 and _state(env)[0] == 2
    _publish(env)
    assert _metric(env, "returned_revenue") == {"returned_revenue": PRICE}


def _record_cost(env: CommerceTestEnv, unit_cost: int, qty: int) -> None:
    """Give the sold line a verified cost, as W1-03 records it when costed goods leave stock."""
    with session_scope(env.settings) as s:
        s.execute(
            update(SaleLineCostSnapshot).values(
                cost_basis_status="VERIFIED_WEIGHTED_AVG", unit_cost_base_at_issue=unit_cost,
                cogs_amount_at_issue=unit_cost * qty, restocked_cogs_reversed_amount=0, damaged_return_cost_amount=0,
            )
        )
        s.commit()


def test_recorded_cost_survives_returns_and_is_hidden_from_viewers(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _complete(env, qty=3)
    _record_cost(env, 70_000, 3)
    _sync(env)
    _take_back(env, order, 1)
    _take_back(env, order, 1, "QUARANTINE_DAMAGED")
    _publish(env)
    assert _metric(
        env, "gross_revenue", "total_cogs", "gross_profit", "net_revenue", "cogs_after_returns", "gross_profit_after_returns"
    ) == {
        "gross_revenue": 360_000, "total_cogs": 210_000, "gross_profit": 150_000,
        "net_revenue": 120_000, "cogs_after_returns": 140_000, "gross_profit_after_returns": -20_000,
    }
    overview = _get(env, "/api/v1/dashboard/profit-overview")
    for figures in (overview["totals"], overview["branches"][0], overview["categories"][0], overview["needs_attention"][0]):
        assert (figures["net_revenue"], figures["cogs"], figures["gross_profit"]) == (120_000, 140_000, -20_000)
    assert sum(point["gross_profit"] or 0 for point in overview["points"]) == -20_000
    for path in ("profit-overview", "branch-overview"):
        seen = env.client.get(f"/api/v1/dashboard/{path}", headers=_hdr(env.staff_a_user)).json()
        rows = [seen.get("totals") or seen["summary"], *seen["branches"]]
        assert all(row[key] is None for row in rows for key in ("cogs", "gross_profit", "gross_margin_pct")), path
    profit = _get(env, "/api/v1/finance/profitability")
    assert (profit["gross_sales_revenue_vnd"], profit["net_revenue_after_returns_vnd"]) == ("360000", "120000")
    assert (profit["total_net_cogs_vnd"], profit["total_gross_profit_vnd"]) == ("140000", "-20000")
    denied = env.client.post(
        "/api/v1/metrics/query", headers=_hdr(env.staff_a_user), json={"metric_ids": ["cogs_after_returns"]}
    )
    assert denied.status_code == 403


def test_month_to_date_starts_on_the_first_of_the_month_of_the_last_sale(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _complete(env, qty=1)
    _sync(env)
    _publish(env)
    everything = _get(env, "/api/v1/dashboard/profit-overview")
    last_day = everything["period"]["end_date"]
    month = _get(env, "/api/v1/dashboard/profit-overview", month_to_date="true")
    assert month["period"] == {"start_date": f"{last_day[:7]}-01", "end_date": last_day}
    assert month["totals"]["net_revenue"] == PRICE
    # Dates the person chose win over the shortcut
    chosen = _get(env, "/api/v1/dashboard/profit-overview", month_to_date="true", start_date=last_day, end_date=last_day)
    assert chosen["period"] == {"start_date": last_day, "end_date": last_day}


def test_return_of_goods_without_recorded_cost_leaves_profit_unknown(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _complete(env, qty=2)
    _sync(env)
    _take_back(env, order, 1)
    _publish(env)
    assert _metric(env, "net_revenue", "cogs_after_returns", "gross_profit_after_returns") == {
        "net_revenue": PRICE, "cogs_after_returns": None, "gross_profit_after_returns": None,
    }
    totals = _get(env, "/api/v1/dashboard/profit-overview")["totals"]
    assert (totals["net_revenue"], totals["cogs"], totals["gross_profit"]) == (PRICE, None, None)


def test_return_accepted_before_completion_is_booked_with_the_sale(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _complete(env, qty=2)
    _take_back(env, order, 1)  # the revenue sync has not run yet
    assert _count(env, SalesCustomerReturn) == 0 and _jobs(env) == []
    _sync(env)
    assert _count(env, SalesCustomerReturn) == 1
    assert _jobs(env) == ["QUEUED", "QUEUED"] and _state(env) == (2, 0)  # one for the sale, one for the return
    _publish(env)
    assert _state(env) == (2, 2)
    assert _metric(env, "gross_revenue", "net_revenue") == {"gross_revenue": 2 * PRICE, "net_revenue": PRICE}


# --- One snapshot for every screen, and every scope -------------------------------------------


def test_every_screen_and_export_reads_the_same_figures(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _complete(env, qty=3)
    _sync(env)
    _take_back(env, order, 1)
    _publish(env)
    expected = (3 * PRICE, PRICE, 2 * PRICE)
    status = _get(env, "/api/v1/dashboard/data-status")
    ba = _get(env, "/api/v1/analytics/overview")
    assert (ba["total_revenue"], ba["returned_revenue"], ba["net_revenue"]) == expected
    assert status["latest_return_date"] == ba["available_date_range"]["end_date"]
    home = _get(env, "/api/v1/dashboard/summary")
    assert (home["total_revenue"], home["returned_revenue"], home["net_revenue"]) == expected
    assert ba["updated_at"][:19] == home["updated_at"][:19] == status["data_updated_at"][:19]
    profit = _get(env, "/api/v1/dashboard/profit-overview")["totals"]
    assert (profit["revenue"], profit["returned_revenue"], profit["net_revenue"]) == expected
    metrics = env.client.post("/api/v1/metrics/query", headers=_hdr(env.admin_user), json={}).json()
    assert metrics["snapshot_id"] == status["snapshot_id"]
    decisions = _get(env, "/api/v1/recommendations/overview")
    assert decisions["updated_at"][:19] == status["data_updated_at"][:19]
    advisor = _get(env, "/api/v1/advisor/overview")
    assert advisor["scope"]["snapshot_id"] == status["snapshot_id"]
    assert (advisor["total_revenue_vnd"], advisor["returned_revenue_vnd"], advisor["net_revenue_vnd"]) == expected
    assert pin_active_snapshot(env.settings).manifest.snapshot_id == status["snapshot_id"]  # what forecasting trains on
    ai = build_ai_context_from_analytics(BusinessAnalyticsResponse.model_validate(ba))
    assert (ai.total_revenue, ai.returned_revenue, ai.net_revenue) == expected
    for report_type in ("executive_overview", "period_revenue", "store_performance", "multi_branch_consolidated", "branch_profitability"):
        s = _get(env, "/api/v1/reports/preview", report_type=report_type)["summary"]
        assert (s["total_revenue"], s.get("returned_revenue"), s.get("net_revenue")) == expected, report_type
        book = env.client.get("/api/v1/reports/export.xlsx", headers=_hdr(env.admin_user), params={"report_type": report_type})
        assert book.status_code == 200, book.text
    for report_type in ("daily_revenue", "product_performance"):
        preview = _get(env, "/api/v1/reports/preview", report_type=report_type)
        s = preview["summary"]
        assert (s["total_revenue"], s["returned_revenue"], s["net_revenue"]) == expected
        assert sum(r["revenue"] for r in preview["rows"]) == expected[0]
        assert sum(r["net_revenue"] for r in preview["rows"]) == expected[2]
        exported = env.client.get(
            "/api/v1/reports/export.csv", headers=_hdr(env.admin_user),
            params={"report_type": report_type, "expected_snapshot_token": preview["snapshot_token"]},
        )
        assert exported.status_code == 200, exported.text
        body = exported.content.decode("utf-8-sig")
        assert "Doanh thu thuần" in body and str(expected[2]) in body and str(expected[1]) in body
    _complete(env)
    _sync(env)
    _publish(env)
    stale = env.client.get(
        "/api/v1/reports/export.csv", headers=_hdr(env.admin_user),
        params={"report_type": report_type, "expected_snapshot_token": preview["snapshot_token"]},
    )
    assert stale.status_code == 409  # never exports figures other than the ones previewed


def test_management_workbooks_of_the_chain_and_of_one_store(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    _complete(env, at=_utc(20, 3), location=env.loc_a_pub)  # the only unit of store A
    order = _complete(env, qty=3, location=env.loc_b_pub)
    _sync(env)
    _take_back(env, order, 1)
    _publish(env)
    overview = _get(env, "/api/v1/dashboard/profit-overview")
    names = {branch["location_id"]: branch["location_name"] for branch in overview["branches"]}
    name_a, name_b = names[env.loc_a_pub], names[env.loc_b_pub]

    raw = export_workbook(env.client, _hdr(env.admin_user))
    sheets = check_look(raw, CHAIN_SHEETS, f"Toàn chuỗi {len(names)} cơ sở")
    ws = sheets["02. Hiệu suất chi nhánh"]
    start, net, returned = header_row(ws) + 1, column_of(ws, "Doanh thu thuần"), column_of(ws, "Hàng trả lại")
    lines = {ws.cell(row, 3).value: (ws.cell(row, net).value, ws.cell(row, returned).value) for row in range(start, start + 2)}
    assert lines == {name_a: (PRICE, 0), name_b: (2 * PRICE, PRICE)}
    stock = sheets["05. Tồn kho Cơ sở & Kho tổng"]
    titles = " ".join(str(cell.value) for cell in stock[header_row(stock)])
    assert name_a in titles and name_b in titles
    proof = [cell.value for cell in sheets["07. Thông tin đối chiếu"]["D"]]
    assert proof.count("Khớp") == 4 and not [text for text in proof if str(text).startswith("Lệch")]

    # A manager gets their own store without choosing it, cannot pick another, and reads nothing of the other
    own = export_workbook(env.client, _hdr(env.bm_a_user))
    texts = [str(cell.value) for sheet in check_look(own, BRANCH_SHEETS, name_a).values() for row in sheet for cell in row]
    assert not [text for text in texts if name_b in text]
    denied = env.client.get(
        "/api/v1/reports/export.xlsx",
        headers=_hdr(env.bm_a_user),
        params={"report_type": "executive_overview", "location_id": env.loc_b_pub},
    )
    assert denied.status_code == 403
    check_look(export_workbook(env.client, _hdr(env.admin_user), location_id=env.loc_b_pub), BRANCH_SHEETS, name_b)


def test_branch_people_only_see_their_own_branch(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _complete(env, qty=2, location=env.loc_b_pub)
    _sync(env)
    _take_back(env, order, 1)
    _publish(env)
    path = "/api/v1/analytics/overview"
    mine, other = _get(env, path, env.bm_b_user), _get(env, path, env.bm_a_user)
    assert (mine["total_revenue"], mine["returned_revenue"], mine["net_revenue"]) == (2 * PRICE, PRICE, PRICE)
    assert (other["total_revenue"], other["returned_revenue"], other["net_revenue"]) == (0, 0, 0)
    assert _get(env, "/api/v1/dashboard/summary", env.bm_b_user)["net_revenue"] == PRICE
    assert _get(env, "/api/v1/dashboard/summary", env.bm_a_user)["total_revenue"] == 0
    assert _metric(env, "net_revenue", user=env.bm_a_user) == {"net_revenue": 0}
    asked = env.client.get(path, headers=_hdr(env.bm_a_user), params={"location_id": env.loc_b_pub})
    assert asked.status_code == 403
    hidden = env.client.get(f"/api/v1/commerce/admin/orders/{order['order_id']}", headers=_hdr(env.bm_a_user))
    assert hidden.status_code in (403, 404)
    _complete(env, location=env.loc_b_pub)
    _sync(env)
    assert _get(env, "/api/v1/dashboard/data-status", env.bm_a_user)["pending_orders_count"] == 0
    assert _get(env, "/api/v1/dashboard/data-status", env.bm_b_user)["pending_orders_count"] == 1
    assert env.client.get("/api/v1/dashboard/data-status").status_code == 401


def test_old_orders_are_listed_for_review_not_changed(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    order = _complete(env, qty=2, at=_utc(20, 6, 0))
    _sync(env)
    _take_back(env, order, 1)
    with session_scope(env.settings) as s:  # what the previous release left: UTC date, no return entry, no request
        s.execute(update(SalesOrder).values(order_date=date(2026, 12, 19)))
        s.query(SalesCustomerReturnLine).delete()
        s.query(SalesCustomerReturn).delete()
        s.query(SalesImportJob).delete()
        s.execute(update(SalesImportBatch).values(publish_status="NOT_STARTED", snapshot_watermark=None))
        s.commit()
    report = _reconciliation_report(env)
    assert [r["order_code"] for r in report["online_revenue_wrong_date"]] == [order["order_code"]]
    assert [r["order_code"] for r in report["online_returns_not_in_revenue"]] == [order["order_code"]]
    _sync(env)
    with session_scope(env.settings) as s:
        assert s.scalar(select(SalesOrder.order_date)) == date(2026, 12, 19)
    assert _count(env, SalesCustomerReturn) == 0 and _jobs(env) == []
