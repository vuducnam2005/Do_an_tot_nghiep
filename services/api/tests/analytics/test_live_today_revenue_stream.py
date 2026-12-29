"""Comprehensive tests for Today ("Hôm nay") direct PostgreSQL live ledger & SSE real-time stream.

Verifies:
1. Start-of-day (0 orders today) returns full valid structure (0 VND, all open stores, yesterday comparison, hourly grid).
2. Counter POS sale (confirm_operational_sale) + Online order (ONLINE_STOREFRONT COMPLETED+PAID) + Customer Return
   reflect IMMEDIATELY in /api/v1/dashboard/live-today and /api/v1/dashboard/profit-overview?today=true without Gold Parquet build.
3. Strict RBAC on both REST & SSE:
   - Scoped branch manager only sees own branch and gets 403 for other branch (before stream opens!).
   - Cross-branch order emits ZERO SSE events to other branch manager.
   - Own-branch order wakes SSE immediately via LiveSalesPulseBus.
   - Account without finance:view_cost (branch_staff) always gets cogs=None, gross_profit=None, gross_margin_pct=None.
   - Revoking AuthSession immediately emits session_revoked and terminates SSE.
   - ONLINE_SANDBOX_TEST is excluded when running REAL_DATA classification.
"""

from __future__ import annotations

import asyncio
from dataclasses import replace as dc_replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import secrets
from typing import Any

import pytest
from sqlalchemy import select, update

from app.core.business_time import VIETNAM_TZ, vietnam_today
from app.db.session import session_scope
from app.modules.analytics.live_today import (
    compute_live_today_fingerprint,
    compute_live_today_overview,
    stream_live_today_sse,
)
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.service import build_auth_user_public, hash_session_token
from app.modules.commerce.fulfillment_service import process_commerce_outbox_batch
from app.modules.commerce.models import CommerceOrder
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from tests.commerce.conftest import CommerceTestEnv, commerce_env  # noqa: F401
from tests.commerce.test_issue_costing import _receive, shop  # noqa: F401
from tests.commerce.test_online_revenue_publication import _complete, _sync
from tests.commerce.test_order_money_stock_closure import PRICE, _hdr

SALES_URL = "/api/v1/sales/operational-orders"
LIVE_TODAY_URL = "/api/v1/dashboard/live-today"
LIVE_STREAM_URL = "/api/v1/dashboard/live-today/stream"


def _seed_yesterday_order(
    env: CommerceTestEnv,
    *,
    location_id: int,
    revenue: int,
    cogs: int,
    channel: str = "Cửa hàng Quận 1",
    data_classification: str = "DEMO_SYNTHETIC_DATA",
    order_date: date | None = None,
) -> None:
    target_date = order_date or (vietnam_today() - timedelta(days=1))
    now = datetime.now(timezone.utc)
    with session_scope(env.settings) as s:
        admin_id = int(s.scalar(select(AuthUser.id).where(AuthUser.username == "owner_com")))
        batch = SalesImportBatch(
            public_id=f"imp_{secrets.token_hex(8)}",
            source_namespace=env.source_namespace,
            source_profile="default",
            data_classification=data_classification,
            currency="VND",
            original_filename="seed_yest.csv",
            file_checksum_sha256=secrets.token_hex(32),
            file_size_bytes=64,
            raw_artifact_relpath="seed/seed_yest.csv",
            import_status="COMMITTED",
            publish_status="PUBLISHED",
            file_format="CSV",
            formula_policy="REJECT",
            total_rows=1,
            valid_rows=1,
            total_orders_in_file=1,
            new_orders_count=1,
            inserted_orders_count=1,
            inserted_items_count=1,
            created_by_user_id=admin_id,
            committed_at=now,
            created_at=now,
            updated_at=now,
        )
        s.add(batch)
        s.flush()
        so = SalesOrder(
            public_id=f"ord_{secrets.token_hex(10)}",
            source_namespace=env.source_namespace,
            external_order_id=f"YEST-{secrets.token_hex(4).upper()}",
            order_date=target_date,
            channel=channel,
            location_id=location_id,
            branch_attribution_basis="OPERATIONAL_POS",
            currency="VND",
            data_classification=data_classification,
            item_count=1,
            total_quantity=2,
            total_revenue=Decimal(revenue),
            content_hash_sha256=secrets.token_hex(32),
            import_batch_id=batch.id,
            created_at=now - timedelta(days=1),
        )
        s.add(so)
        s.flush()
        s.add(
            SalesOrderItem(
                order_id=so.id,
                product_id=env.prod_sku,
                product_name="Trà sữa kiểm thử",
                category="Đồ uống",
                quantity=2,
                unit_price=Decimal(revenue // 2),
                line_revenue=Decimal(revenue),
                unit_cost_snapshot=Decimal(cogs // 2),
                line_cogs=Decimal(cogs),
                line_gross_profit=Decimal(revenue - cogs),
                cost_basis_source="VERIFIED_LEDGER_WAC",
                source_row_number=2,
            )
        )
        s.commit()


def _create_and_confirm_pos_sale(
    env: CommerceTestEnv,
    *,
    location_pub: str,
    user: dict[str, str],
    qty: int = 1,
) -> dict[str, Any]:
    today = vietnam_today()
    draft = env.client.post(
        SALES_URL,
        headers=_hdr(user),
        json={
            "location_id": location_pub,
            "sale_date": today.isoformat(),
            "lines": [{"product_id": env.prod_pub, "quantity_sold": qty}],
        },
    )
    assert draft.status_code == 201, draft.text
    sale_id = draft.json()["sale_id"]
    confirm = env.client.post(
        f"{SALES_URL}/{sale_id}/confirm",
        headers=_hdr(user),
        json={"payment_method": "CASH_MANUAL", "cash_received_amount": PRICE * qty},
    )
    assert confirm.status_code == 200, confirm.text
    return confirm.json()


def _load_user_public(env: CommerceTestEnv, username: str):
    with session_scope(env.settings) as s:
        row = s.scalar(select(AuthUser).where(AuthUser.username == username))
        assert row is not None
        return build_auth_user_public(s, row, source_namespace=env.source_namespace)


def test_start_of_day_zero_orders_with_yesterday_comparison(commerce_env: CommerceTestEnv) -> None:
    """At start of day with 0 orders today, live-today returns 0 VND, all stores, hourly series, and yesterday comparison."""
    env = commerce_env
    _seed_yesterday_order(env, location_id=env.loc_a_id, revenue=400_000, cogs=240_000)

    r = env.client.get(LIVE_TODAY_URL, headers=_hdr(env.admin_user))
    assert r.status_code == 200, r.text
    body = r.json()

    today_iso = vietnam_today().isoformat()
    yest_iso = (vietnam_today() - timedelta(days=1)).isoformat()

    assert body["is_live_today"] is True
    assert body["period"] == {"start_date": today_iso, "end_date": today_iso}
    assert body["comparison_period"] == {"start_date": yest_iso, "end_date": yest_iso}
    assert body["available_range"] is not None
    assert body["available_range"]["end_date"] == today_iso
    assert body["totals"]["net_revenue"] == 0
    assert body["totals"]["orders_count"] == 0
    assert body["totals"]["gross_profit"] == 0
    assert body["previous"]["net_revenue"] == 400_000
    assert body["previous"]["orders_count"] == 1
    assert body["latest_sale_event"] is None
    assert len(body["branches"]) == 2
    assert {b["location_id"] for b in body["branches"]} == {env.loc_a_pub, env.loc_b_pub}
    assert all(b["net_revenue"] == 0 for b in body["branches"])
    current_hour = datetime.now(timezone.utc).astimezone(VIETNAM_TZ).hour
    assert len(body["intraday_hourly_points"]) == current_hour + 1
    assert body["intraday_hourly_points"][0]["label"] == "00:00"
    assert body["intraday_hourly_points"][-1]["label"] == f"{current_hour:02d}:00"


def test_pos_online_and_customer_return_appear_immediately_without_parquet(shop: CommerceTestEnv) -> None:
    """Confirmed POS sale, completed ONLINE_STOREFRONT order, and customer return update live-today instantly."""
    env = shop
    unit_cost = 60_000
    _receive(env, 10, unit_cost, location=env.loc_a_pub)
    _receive(env, 10, unit_cost, location=env.loc_b_pub)

    # 1. Confirm POS counter sale at Branch A (2 units) — do NOT run Gold Parquet worker!
    pos_sale = _create_and_confirm_pos_sale(env, location_pub=env.loc_a_pub, user=env.bm_a_user, qty=2)
    pos_rev = int(pos_sale["net_revenue_amount"])
    assert pos_rev == PRICE * 2

    r1 = env.client.get(LIVE_TODAY_URL, headers=_hdr(env.admin_user))
    assert r1.status_code == 200, r1.text
    d1 = r1.json()
    assert d1["totals"]["net_revenue"] == pos_rev
    assert d1["totals"]["cogs"] == unit_cost * 2
    assert d1["totals"]["gross_profit"] == pos_rev - unit_cost * 2
    assert d1["totals"]["orders_count"] == 1
    assert d1["latest_sale_event"] is not None
    assert d1["latest_sale_event"]["event_kind"] == "SALE"
    assert d1["latest_sale_event"]["amount_delta_vnd"] == pos_rev
    assert d1["latest_sale_event"]["location_id"] == env.loc_a_pub
    assert d1["latest_sale_event"]["channel_label_vi"] == "Tại quầy"

    # Hourly bucket at current VN hour holds exact POS revenue & profit
    current_hour = datetime.now(timezone.utc).astimezone(VIETNAM_TZ).hour
    hour_point = next(p for p in d1["intraday_hourly_points"] if p["hour"] == current_hour)
    assert hour_point["net_revenue"] == pos_rev
    assert hour_point["gross_profit"] == pos_rev - unit_cost * 2
    assert hour_point["orders_count"] == 1

    # 2. Complete an ONLINE_STOREFRONT order at Branch B (1 unit) and run outbox sync — still NO Parquet build!
    online_order = _complete(env, qty=1, location=env.loc_b_pub)
    with session_scope(env.settings) as s:
        s.execute(
            update(CommerceOrder)
            .where(CommerceOrder.public_id == online_order["order_id"])
            .values(environment_mode="LIVE_PRODUCTION")
        )
        s.commit()
    _sync(env)

    r2 = env.client.get(LIVE_TODAY_URL, headers=_hdr(env.admin_user))
    assert r2.status_code == 200, r2.text
    d2 = r2.json()
    assert d2["totals"]["net_revenue"] == pos_rev + PRICE
    assert d2["totals"]["cogs"] == unit_cost * 3
    assert d2["totals"]["gross_profit"] == (pos_rev + PRICE) - unit_cost * 3
    assert d2["totals"]["orders_count"] == 2
    assert d2["latest_sale_event"]["location_id"] == env.loc_b_pub
    assert d2["latest_sale_event"]["channel"] == "ONLINE_STOREFRONT"
    assert d2["latest_sale_event"]["channel_label_vi"] == "Trực tuyến"
    assert d2["latest_sale_event"]["amount_delta_vnd"] == PRICE

    by_loc = {b["location_id"]: b for b in d2["branches"]}
    assert by_loc[env.loc_a_pub]["net_revenue"] == pos_rev
    assert by_loc[env.loc_b_pub]["net_revenue"] == PRICE

    # Also verify /profit-overview?today=true returns identical live totals
    r_po = env.client.get("/api/v1/dashboard/profit-overview", params={"today": "true"}, headers=_hdr(env.admin_user))
    assert r_po.status_code == 200, r_po.text
    assert r_po.json()["totals"]["net_revenue"] == pos_rev + PRICE
    assert r_po.json()["is_live_today"] is True

    # 3. Record a customer return of 1 unit on the POS sale at Branch A -> net revenue & COGS adjust immediately!
    sale_line_id = pos_sale["lines"][0]["line_id"]
    ret_resp = env.client.post(
        "/api/v1/finance/returns",
        headers=_hdr(env.bm_a_user),
        json={
            "sale_id": pos_sale["sale_id"],
            "return_reason_category": "CUSTOMER_CHANGED_MIND",
            "return_reason": "Khách đổi ý tại quầy",
            "refund_method": "CASH_MANUAL",
            "refund_status": "REFUNDED_MANUAL",
            "refund_amount": PRICE,
            "lines": [
                {
                    "sale_line_id": sale_line_id,
                    "return_quantity_sold": 1,
                    "item_condition": "RESTOCKABLE",
                }
            ],
        },
    )
    assert ret_resp.status_code == 201, ret_resp.text

    r3 = env.client.get(LIVE_TODAY_URL, headers=_hdr(env.admin_user))
    assert r3.status_code == 200, r3.text
    d3 = r3.json()
    assert d3["totals"]["revenue"] == pos_rev + PRICE
    assert d3["totals"]["returned_revenue"] == PRICE
    assert d3["totals"]["net_revenue"] == pos_rev  # (2*PRICE + 1*PRICE) - 1*PRICE = 2*PRICE
    assert d3["totals"]["cogs"] == unit_cost * 2
    assert d3["totals"]["gross_profit"] == pos_rev - unit_cost * 2
    assert d3["latest_sale_event"]["event_kind"] == "RETURN"
    assert d3["latest_sale_event"]["amount_delta_vnd"] == -PRICE


def test_rbac_branch_isolation_cost_hiding_and_sse_stream_security(shop: CommerceTestEnv) -> None:
    """Enforce strict branch RBAC, finance:view_cost hiding, cross-branch SSE isolation, and session revocation."""
    env = shop
    _receive(env, 10, 60_000, location=env.loc_a_pub)
    _receive(env, 10, 60_000, location=env.loc_b_pub)

    # Seed one sale at Branch A and one sale at Branch B today
    _create_and_confirm_pos_sale(env, location_pub=env.loc_a_pub, user=env.bm_a_user, qty=1)
    _create_and_confirm_pos_sale(env, location_pub=env.loc_b_pub, user=env.bm_b_user, qty=3)

    # 1. Branch A manager sees ONLY Branch A (1 * PRICE), never Branch B (3 * PRICE)
    r_bma = env.client.get(LIVE_TODAY_URL, headers=_hdr(env.bm_a_user))
    assert r_bma.status_code == 200, r_bma.text
    d_bma = r_bma.json()
    assert d_bma["can_view_all_stores"] is False
    assert d_bma["can_view_cost"] is True
    assert d_bma["totals"]["net_revenue"] == PRICE
    assert d_bma["totals"]["orders_count"] == 1
    assert [b["location_id"] for b in d_bma["branches"]] == [env.loc_a_pub]

    # 2. Branch A manager requesting Branch B gets 403 on BOTH REST and SSE stream (before stream opens!)
    r_forbid_rest = env.client.get(
        LIVE_TODAY_URL, params={"location_id": env.loc_b_pub}, headers=_hdr(env.bm_a_user)
    )
    assert r_forbid_rest.status_code == 403
    r_forbid_sse = env.client.get(
        LIVE_STREAM_URL, params={"location_id": env.loc_b_pub}, headers=_hdr(env.bm_a_user)
    )
    assert r_forbid_sse.status_code == 403

    # 3. Branch A staff (no finance:view_cost) MUST receive cogs=None, gross_profit=None, gross_margin_pct=None
    r_staff = env.client.get(LIVE_TODAY_URL, headers=_hdr(env.staff_a_user))
    assert r_staff.status_code == 200, r_staff.text
    d_staff = r_staff.json()
    assert d_staff["can_view_cost"] is False
    assert d_staff["totals"]["net_revenue"] == PRICE
    assert d_staff["totals"]["cogs"] is None
    assert d_staff["totals"]["gross_profit"] is None
    assert d_staff["totals"]["gross_margin_pct"] is None
    assert all(b["gross_profit"] is None and b["cogs"] is None for b in d_staff["branches"])
    assert all(p["gross_profit"] is None and p["cogs"] is None for p in d_staff["intraday_hourly_points"])

    # 4. SSE stream for bm_a:
    #    - Emits initial snapshot (PRICE)
    #    - New sale at Branch B -> emits ZERO events to bm_a (strict cross-branch isolation!)
    #    - New sale at Branch A -> wakes immediately and emits snapshot (2 * PRICE)
    #    - Revoking bm_a's AuthSession -> emits session_revoked and terminates stream
    bm_a_token = env.bm_a_user["Authorization"].split(" ", 1)[1]
    bm_a_public = _load_user_public(env, "bm_store_a")

    async def _run_sse_scenario() -> list[tuple[str, dict[str, Any]]]:
        events: list[tuple[str, dict[str, Any]]] = []
        queue: asyncio.Queue[str] = asyncio.Queue()
        gen = stream_live_today_sse(
            settings=env.settings,
            current_user=bm_a_public,
            raw_access_token=bm_a_token,
            poll_interval_seconds=0.15,
            keepalive_seconds=60.0,
            max_duration_seconds=10.0,
        )

        async def _pump() -> None:
            try:
                async for chunk in gen:
                    await queue.put(chunk)
            except asyncio.CancelledError:
                return

        pump_task = asyncio.create_task(_pump())

        def _parse(chunk: str) -> tuple[str, dict[str, Any]]:
            ev_name = "message"
            data_str = "{}"
            for line in chunk.strip().splitlines():
                if line.startswith("event:"):
                    ev_name = line.split(":", 1)[1].strip()
                elif line.startswith("data:"):
                    data_str = line.split(":", 1)[1].strip()
            return ev_name, json.loads(data_str)

        try:
            # Initial snapshot
            first = await asyncio.wait_for(queue.get(), timeout=3.0)
            events.append(_parse(first))

            # Place sale at Branch B (FORBIDDEN for bm_a) -> bm_a must receive NO event!
            await asyncio.to_thread(
                _create_and_confirm_pos_sale, env, location_pub=env.loc_b_pub, user=env.bm_b_user, qty=1
            )
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(queue.get(), timeout=0.5)

            # Place sale at Branch A (PERMITTED for bm_a) -> bm_a wakes & receives updated snapshot!
            await asyncio.to_thread(
                _create_and_confirm_pos_sale, env, location_pub=env.loc_a_pub, user=env.bm_a_user, qty=1
            )
            second = await asyncio.wait_for(queue.get(), timeout=2.5)
            events.append(_parse(second))

            # Revoke bm_a session -> stream must terminate with session_revoked
            def _revoke() -> None:
                with session_scope(env.settings) as s:
                    s.execute(
                        update(AuthSession)
                        .where(AuthSession.token_hash == hash_session_token(bm_a_token))
                        .values(revoked_at=datetime.now(timezone.utc))
                    )
                    s.commit()

            await asyncio.to_thread(_revoke)
            third = await asyncio.wait_for(queue.get(), timeout=2.5)
            events.append(_parse(third))
            return events
        finally:
            pump_task.cancel()
            await asyncio.gather(pump_task, return_exceptions=True)
            await gen.aclose()

    received = asyncio.run(_run_sse_scenario())
    assert received[0][0] == "snapshot"
    assert received[0][1]["totals"]["net_revenue"] == PRICE
    assert received[1][0] == "snapshot"
    assert received[1][1]["totals"]["net_revenue"] == PRICE * 2
    assert received[1][1]["totals"]["orders_count"] == 2
    assert received[2][0] == "session_revoked"


def test_real_data_mode_excludes_online_sandbox_test_channel(commerce_env: CommerceTestEnv) -> None:
    """When running REAL_DATA classification, any ONLINE_SANDBOX_TEST row is strictly excluded."""
    env = commerce_env
    today = vietnam_today()
    _seed_yesterday_order(
        env,
        location_id=env.loc_a_id,
        revenue=250_000,
        cogs=150_000,
        channel="ONLINE_STOREFRONT",
        data_classification="REAL_DATA",
        order_date=today,
    )
    _seed_yesterday_order(
        env,
        location_id=env.loc_a_id,
        revenue=999_000,
        cogs=500_000,
        channel="ONLINE_SANDBOX_TEST",
        data_classification="REAL_DATA",
        order_date=today,
    )

    real_settings = dc_replace(
        env.settings,
        sales_default_classification="REAL_DATA",
        sales_provenance_confirmed_by="qa_owner",
    )
    admin_pub = _load_user_public(env, "owner_com")
    with session_scope(real_settings) as s:
        res = compute_live_today_overview(s, settings=real_settings, current_user=admin_pub)
        fp = compute_live_today_fingerprint(s, settings=real_settings, current_user=admin_pub)

    assert res.data_classification == "REAL_DATA"
    assert res.totals.net_revenue == 250_000
    assert res.totals.orders_count == 1
    assert "|s:1:" in fp
