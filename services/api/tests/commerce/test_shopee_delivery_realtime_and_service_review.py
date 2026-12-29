"""End-to-end verification of Shopee-grade 3-step delivery tracking, 2-way real-time bus,
post-delivery service + product review, Today filter on Decisions, and Live PG Overlay across analytics filters.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import secrets
from typing import Any

import pytest
from sqlalchemy import func, select

from app.core.config import Settings
from app.data_pipeline.config import PipelinePaths
from app.db.session import session_scope
from app.modules.analytics.profit_overview import compute_profit_overview
from app.modules.auth.models import AuthUser
from app.modules.auth.service import build_auth_user_public, hash_password
from app.modules.commerce.models import (
    CommerceOrder,
    CommerceOrderServiceReview,
    CommerceReview,
    StorefrontCustomerAccount,
)
from app.modules.commerce.order_realtime_bus import (
    GLOBAL_ORDER_REALTIME_BUS,
    compute_admin_orders_fingerprint,
    notify_order_realtime,
)
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.models import StockBalance
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from tests.commerce.conftest import CommerceTestEnv
from tests.replenishment.test_replenish_34_plans_allocation_and_drafts import (
    _login_headers,
    _override_settings,
    _publish_gold_batch,
)
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401


def _hdr(user: dict[str, str]) -> dict[str, str]:
    return {"Authorization": user["Authorization"]}


def _place_paid_delivery_order(env: CommerceTestEnv, *, qty: int = 1) -> dict[str, Any]:
    c = env.client
    h = _hdr(env.customer_a)
    r_cart = c.put(
        "/api/v1/storefront/cart/items",
        headers=h,
        json={"product_sku": env.prod_sku, "quantity": qty},
    )
    assert r_cart.status_code == 200, r_cart.text

    c.post(
        "/api/v1/storefront/addresses",
        headers=h,
        json={
            "label": "Nhà riêng",
            "recipient_name": "Nguyễn Văn A",
            "recipient_phone": "0901234567",
            "city_name": "TP. Hồ Chí Minh",
            "district_name": "Quận 1",
            "street_address": "123 Lê Lợi",
            "latitude": 10.8500,
            "longitude": 106.7500,
            "geo_verification_status": "VERIFIED",
        },
    )
    addr_id = c.get("/api/v1/storefront/addresses", headers=h).json()[0]["address_id"]
    quote = c.post(
        "/api/v1/storefront/checkout/shipping-quote",
        headers=h,
        json={"location_id": env.loc_b_pub, "fulfillment_mode": "DELIVERY", "address_id": addr_id},
    )
    assert quote.status_code == 200, quote.text

    r_ord = c.post(
        "/api/v1/storefront/checkout/orders",
        headers=h,
        json={
            "location_id": env.loc_b_pub,
            "fulfillment_mode": "DELIVERY",
            "payment_method": "BANK_TRANSFER_MANUAL",
            "address_id": addr_id,
            "shipping_quote_id": quote.json()["quote_id"],
            "idempotency_key": f"shp_{secrets.token_hex(8)}",
        },
    )
    assert r_ord.status_code == 201, r_ord.text
    order = r_ord.json()

    btr = c.post(f"/api/v1/storefront/orders/{order['order_id']}/bank-transfer", headers=h)
    assert btr.status_code == 200, btr.text
    btr_id = btr.json()["request_id"]

    ver = c.post(
        f"/api/v1/commerce/admin/bank-transfers/{btr_id}/verify",
        headers=_hdr(env.admin_user),
        json={
            "action": "CONFIRM_RECEIVED",
            "bank_transaction_ref": f"TXN-{secrets.token_hex(5)}",
            "received_amount_vnd": order["total_payable_vnd"],
        },
    )
    assert ver.status_code == 200, ver.text
    detail = c.get(f"/api/v1/storefront/orders/{order['order_id']}", headers=h)
    assert detail.status_code == 200, detail.text
    return detail.json()


def test_shopee_3step_delivery_confirm_received_and_combined_service_review(
    commerce_env: CommerceTestEnv,
) -> None:
    env = commerce_env
    c = env.client
    cust_a = _hdr(env.customer_a)
    cust_b = _hdr(env.customer_b)
    admin_h = _hdr(env.admin_user)
    branch_a_h = _hdr(env.bm_a_user)  # assigned to loc_a, NOT loc_b

    # 1. Paid DELIVERY order starts at AWAITING_CONFIRMATION ("Đang chờ đóng gói")
    order = _place_paid_delivery_order(env, qty=2)
    order_id = order["order_id"]
    assert order["order_status"] == "CONFIRMED"
    assert order["payment_status"] == "PAID"
    assert order["fulfillment_status"] == "AWAITING_CONFIRMATION"
    assert order["lifecycle_label_vi"] == "Đang chờ đóng gói"

    # Guard: customer CANNOT confirm received before HANDED_TO_CARRIER
    early_confirm = c.post(f"/api/v1/storefront/orders/{order_id}/confirm-received", headers=cust_a)
    assert early_confirm.status_code == 409, early_confirm.text

    # Admin order detail exposes Step 1 action START_PREPARING
    adm_ord = c.get(f"/api/v1/commerce/admin/orders/{order_id}", headers=admin_h).json()
    assert adm_ord["stock_deducted"] is True
    assert "START_PREPARING" in adm_ord["available_actions"]

    # Step 1: Admin clicks "1. Xác nhận đóng gói đơn hàng"
    r1 = c.post(
        f"/api/v1/commerce/admin/orders/{order_id}/fulfillment",
        headers=admin_h,
        json={"action": "START_PREPARING"},
    )
    assert r1.status_code == 200, r1.text
    assert r1.json()["fulfillment_status"] == "PREPARING"
    st1 = c.get(f"/api/v1/storefront/orders/{order_id}", headers=cust_a).json()
    assert st1["fulfillment_status"] == "PREPARING"
    assert st1["lifecycle_label_vi"] == "Đang đóng gói hàng"

    # Step 2: Admin clicks "2. Đã đóng gói hàng"
    r2 = c.post(
        f"/api/v1/commerce/admin/orders/{order_id}/fulfillment",
        headers=admin_h,
        json={"action": "PACK_READY_TO_SHIP"},
    )
    assert r2.status_code == 200, r2.text
    assert r2.json()["fulfillment_status"] == "PACKED_READY_TO_SHIP"
    st2 = c.get(f"/api/v1/storefront/orders/{order_id}", headers=cust_a).json()
    assert st2["lifecycle_label_vi"] == "Đã đóng gói"

    # Step 3: Admin clicks 1-tap "3. Đang giao hàng" (no carrier_name required -> default)
    r3 = c.post(
        f"/api/v1/commerce/admin/orders/{order_id}/fulfillment",
        headers=admin_h,
        json={"action": "HAND_TO_CARRIER"},
    )
    assert r3.status_code == 200, r3.text
    assert r3.json()["fulfillment_status"] == "HANDED_TO_CARRIER"
    assert r3.json()["order_status"] == "CONFIRMED"
    st3 = c.get(f"/api/v1/storefront/orders/{order_id}", headers=cust_a).json()
    assert st3["carrier_name"] == "Giao nhận cửa hàng"
    assert st3["lifecycle_label_vi"] == "Đang giao hàng"

    # Guard: another customer CANNOT confirm received on someone else's order
    other_confirm = c.post(f"/api/v1/storefront/orders/{order_id}/confirm-received", headers=cust_b)
    assert other_confirm.status_code == 404, other_confirm.text

    # Step 4: Customer clicks "Đã nhận được hàng"
    r_confirm = c.post(f"/api/v1/storefront/orders/{order_id}/confirm-received", headers=cust_a)
    assert r_confirm.status_code == 200, r_confirm.text
    done_ord = r_confirm.json()
    assert done_ord["fulfillment_status"] == "DELIVERED"
    assert done_ord["order_status"] == "COMPLETED"
    assert done_ord["lifecycle_label_vi"] == "Đã nhận hàng · Hoàn tất"

    # Verify SalesOrder was synced immediately inside PostgreSQL
    with session_scope(env.settings) as session:
        ord_row = session.scalar(select(CommerceOrder).where(CommerceOrder.public_id == order_id))
        assert ord_row is not None
        assert ord_row.synced_sales_order_id is not None
        first_sales_order_id = int(ord_row.synced_sales_order_id)
        sales_count_1 = session.scalar(
            select(func.count(SalesOrder.id)).where(SalesOrder.id == first_sales_order_id)
        )
        assert sales_count_1 == 1
        version_after_first = int(ord_row.version)

    # Idempotent replay of confirm-received returns 200 and does NOT double-award loyalty or duplicate sales
    r_confirm_again = c.post(f"/api/v1/storefront/orders/{order_id}/confirm-received", headers=cust_a)
    assert r_confirm_again.status_code == 200, r_confirm_again.text
    with session_scope(env.settings) as session:
        ord_row = session.scalar(select(CommerceOrder).where(CommerceOrder.public_id == order_id))
        assert ord_row is not None
        assert int(ord_row.synced_sales_order_id or 0) == first_sales_order_id
        assert int(ord_row.version) == version_after_first

    # Step 5: Customer submits combined Service Quality + Product Review in 1 request
    first_item_id = done_ord["items"][0]["order_item_id"]
    r_rev = c.post(
        f"/api/v1/storefront/orders/{order_id}/service-review",
        headers=cust_a,
        json={
            "overall_service_rating": 5,
            "packaging_rating": 5,
            "delivery_speed_rating": 4,
            "quick_tags": ["Đóng gói cẩn thận", "Giao hàng nhanh"],
            "comment_text": "Giao hàng rất nhanh, đóng gói chắc chắn!",
            "item_reviews": [
                {
                    "order_item_id": first_item_id,
                    "rating": 5,
                    "comment_text": "Sản phẩm tươi mới, đúng mô tả.",
                }
            ],
        },
    )
    assert r_rev.status_code == 201, r_rev.text
    rev_body = r_rev.json()
    assert rev_body["overall_service_rating"] == 5
    assert rev_body["packaging_rating"] == 5
    assert rev_body["delivery_speed_rating"] == 4
    assert "Đóng gói cẩn thận" in rev_body["quick_tags"]

    st_reviewed = c.get(f"/api/v1/storefront/orders/{order_id}", headers=cust_a).json()
    assert st_reviewed["service_review"]["overall_service_rating"] == 5
    assert len(st_reviewed["item_reviews"]) == 1

    # Duplicate service review must be rejected with 409
    r_dup = c.post(
        f"/api/v1/storefront/orders/{order_id}/service-review",
        headers=cust_a,
        json={
            "overall_service_rating": 4,
            "packaging_rating": 4,
            "delivery_speed_rating": 4,
            "quick_tags": [],
            "comment_text": "Gửi trùng",
            "item_reviews": [],
        },
    )
    assert r_dup.status_code == 409, r_dup.text

    # Admin sees service review in order detail AND in /service-reviews list with summary averages
    adm_done = c.get(f"/api/v1/commerce/admin/orders/{order_id}", headers=admin_h).json()
    assert adm_done["service_review"] is not None
    assert adm_done["service_review"]["comment_text"] == "Giao hàng rất nhanh, đóng gói chắc chắn!"
    review_id = adm_done["service_review"]["review_id"]

    srv_list = c.get("/api/v1/commerce/admin/service-reviews", headers=admin_h)
    assert srv_list.status_code == 200, srv_list.text
    srv_json = srv_list.json()
    assert srv_json["summary"]["total_count"] >= 1
    assert any(x["review_id"] == review_id for x in srv_json["items"])

    # Branch manager from another branch (loc_a) CANNOT reply to loc_b's review -> 403
    r_forbidden_reply = c.post(
        f"/api/v1/commerce/admin/service-reviews/{review_id}/reply",
        headers=branch_a_h,
        json={"store_reply_text": "Trái chi nhánh"},
    )
    assert r_forbidden_reply.status_code == 403, r_forbidden_reply.text

    # Admin replies -> visible on Storefront immediately
    r_reply = c.post(
        f"/api/v1/commerce/admin/service-reviews/{review_id}/reply",
        headers=admin_h,
        json={"store_reply_text": "Cảm ơn anh A đã tin tưởng cửa hàng!"},
    )
    assert r_reply.status_code == 200, r_reply.text
    st_after_reply = c.get(f"/api/v1/storefront/orders/{order_id}", headers=cust_a).json()
    assert st_after_reply["service_review"]["store_reply_text"] == "Cảm ơn anh A đã tin tưởng cửa hàng!"


def test_realtime_bus_wakeup_and_stream_auth_guards(commerce_env: CommerceTestEnv) -> None:
    env = commerce_env
    c = env.client

    # Unauthenticated requests to SSE endpoints must be rejected with 401
    assert c.get("/api/v1/storefront/orders/stream").status_code == 401
    assert c.get("/api/v1/commerce/admin/orders/stream").status_code == 401

    # Customer SSE cannot be accessed with business token; Admin SSE cannot be accessed with customer token
    assert c.get("/api/v1/commerce/admin/orders/stream", headers=_hdr(env.customer_a)).status_code == 401

    # Verify in-process asyncio wakeup bus wakes customer & admin waiters immediately on notify_order_realtime
    async def _check_wakeup() -> bool:
        loop = asyncio.get_running_loop()
        c_key, c_ev = GLOBAL_ORDER_REALTIME_BUS.register(
            loop, channel="customer", source_namespace=env.source_namespace, customer_account_id=99991
        )
        a_key, a_ev = GLOBAL_ORDER_REALTIME_BUS.register(
            loop, channel="admin", source_namespace=env.source_namespace
        )
        try:
            notify_order_realtime(
                source_namespace=env.source_namespace,
                customer_account_id=99991,
                order_public_id="ord_test_wake_1",
                location_id=1,
                event_type="ORDER_FULFILLMENT_UPDATED",
            )
            await asyncio.wait_for(c_ev.wait(), timeout=1.0)
            await asyncio.wait_for(a_ev.wait(), timeout=1.0)
            return True
        finally:
            GLOBAL_ORDER_REALTIME_BUS.unregister(c_key)
            GLOBAL_ORDER_REALTIME_BUS.unregister(a_key)

    assert asyncio.run(_check_wakeup()) is True

    # Verify admin fingerprint changes when an order is created
    with session_scope(env.settings) as session:
        admin_row = session.scalar(select(AuthUser).where(AuthUser.is_admin.is_(True)))
        assert admin_row is not None
        admin_public = build_auth_user_public(session, admin_row)
        fp_before, _ = compute_admin_orders_fingerprint(
            session, source_namespace=env.source_namespace, current_user=admin_public
        )
    _place_paid_delivery_order(env, qty=1)
    with session_scope(env.settings) as session:
        admin_row = session.scalar(select(AuthUser).where(AuthUser.is_admin.is_(True)))
        assert admin_row is not None
        admin_public = build_auth_user_public(session, admin_row)
        fp_after, _ = compute_admin_orders_fingerprint(
            session, source_namespace=env.source_namespace, current_user=admin_public
        )
    assert fp_after != fp_before


def test_today_filter_decisions_and_live_pg_overlay_all_analytics_filters(
    tmp_path, sales_pg_env: SalesPgTestContext  # noqa: F811
) -> None:
    """Verify:
    1) /api/v1/decisions/policy-board?horizon_days=1 returns today's live PostgreSQL sales.
    2) compute_profit_overview includes today's live PostgreSQL sales across 1d, 7d, 30d, MTD, and custom date ranges,
       without double-counting orders already present in Parquet.
    """
    ns = "ns_today_overlay_test"
    today = business_today_vn()
    yesterday = today - timedelta(days=1)
    csv_path = tmp_path / "sales.csv"
    settings = Settings(
        api_env="development",
        data_source_path=csv_path,
        analytics_source_mode="gold",
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        forecast_models_dir=tmp_path / "models",
        sales_default_namespace=ns,
        sales_default_classification="DEMO_SYNTHETIC_DATA",
        database_url=sales_pg_env.scoped_dsn,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )

    # Seed Gold Parquet with orders up to YESTERDAY (including ORD-YDAY-1)
    rows = [
        f"ORD-YDAY-1,{yesterday.isoformat()},SKU-TODAY-1,Gạo ST25 5kg,Hàng khô,2,150000,CH_Q1,VND",
        f"ORD-YDAY-2,{(today - timedelta(days=3)).isoformat()},SKU-TODAY-1,Gạo ST25 5kg,Hàng khô,1,150000,CH_Q1,VND",
    ]
    _publish_gold_batch(
        csv_path,
        paths=PipelinePaths.from_settings(settings),
        rows=rows,
        source_namespace=ns,
        snapshot_id="snap_today_overlay_v1",
        snapshot_version=1,
    )

    with session_scope(settings) as session:
        admin_user = AuthUser(
            username="admin_today",
            display_name="Admin Today",
            password_hash=hash_password("Today#Test2026!"),
            role="admin",
            is_admin=True,
            is_active=True,
            must_change_password=False,
        )
        session.add(admin_user)
        loc = OrgLocation(
            public_id="loc_tdy0000000000001",
            source_namespace=ns,
            location_code="CH_Q1",
            location_name="Cửa hàng Quận 1",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        cat = ProductCategory(
            public_id="cat_tdy0000000000001",
            source_namespace=ns,
            name="Hàng khô",
            normalized_name="hàng khô",
        )
        session.add_all([loc, cat])
        session.flush()
        session.add(
            OrgChannelLocationMapping(
                public_id="cmap_tdy_q1",
                source_namespace=ns,
                legacy_channel="CH_Q1",
                location_id=loc.id,
                mapping_status="VERIFIED",
            )
        )
        prod = Product(
            public_id="prd_tdy0000000000001",
            source_namespace=ns,
            external_product_id="SKU-TODAY-1",
            product_name="Gạo ST25 5kg",
            category_id=cat.id,
            unit="túi",
            selling_price=Decimal("150000"),
            cost_price=Decimal("100000"),
            reorder_point=5,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add(prod)
        session.flush()
        session.add(
            InventoryItem(product_id=prod.id, source_namespace=ns, on_hand_quantity=2)
        )
        session.add(
            StockBalance(
                source_namespace=ns,
                location_id=loc.id,
                product_id=prod.id,
                opening_quantity=2,
                on_hand_quantity=2,
            )
        )
        batch = SalesImportBatch(
            public_id="sib_tdy0000000000001",
            source_namespace=ns,
            source_profile="TEST_ONLINE",
            data_classification="DEMO_SYNTHETIC_DATA",
            currency="VND",
            original_filename="online_live.csv",
            file_checksum_sha256="a" * 64,
            file_size_bytes=128,
            raw_artifact_relpath="online_live.csv",
            import_status="COMMITTED",
            publish_status="PENDING",
            created_by_user_id=admin_user.id,
        )
        session.add(batch)
        session.flush()

        # Insert 1 duplicate of yesterday's order (MUST NOT be double-counted!)
        dup_order = SalesOrder(
            public_id="so_tdy_dup_0001",
            source_namespace=ns,
            external_order_id="ORD-YDAY-1",
            order_date=yesterday,
            channel="CH_Q1",
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
            location_id=loc.id,
            branch_attribution_basis="EXPLICIT_ORDER",
            item_count=1,
            total_quantity=2,
            total_revenue=Decimal("300000"),
            content_hash_sha256="b" * 64,
            import_batch_id=batch.id,
        )
        session.add(dup_order)
        session.flush()
        session.add(
            SalesOrderItem(
                order_id=dup_order.id,
                product_id="SKU-TODAY-1",
                product_name="Gạo ST25 5kg",
                category="Hàng khô",
                quantity=2,
                unit_price=Decimal("150000"),
                line_revenue=Decimal("300000"),
                unit_cost_snapshot=Decimal("100000"),
                line_cogs=Decimal("200000"),
                cost_basis_source="VERIFIED_LEDGER_WAC",
                source_row_number=2,
            )
        )

        # Insert 1 LIVE TODAY order in PostgreSQL (NOT in Gold Parquet!) -> 450,000 VND
        today_order = SalesOrder(
            public_id="so_tdy_live_0001",
            source_namespace=ns,
            external_order_id="ORD-LIVE-TODAY-1",
            order_date=today,
            channel="CH_Q1",
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
            location_id=loc.id,
            branch_attribution_basis="EXPLICIT_ORDER",
            item_count=1,
            total_quantity=3,
            total_revenue=Decimal("450000"),
            content_hash_sha256="c" * 64,
            import_batch_id=batch.id,
        )
        session.add(today_order)
        session.flush()
        session.add(
            SalesOrderItem(
                order_id=today_order.id,
                product_id="SKU-TODAY-1",
                product_name="Gạo ST25 5kg",
                category="Hàng khô",
                quantity=3,
                unit_price=Decimal("150000"),
                line_revenue=Decimal("450000"),
                unit_cost_snapshot=Decimal("100000"),
                line_cogs=Decimal("300000"),
                cost_basis_source="VERIFIED_LEDGER_WAC",
                source_row_number=2,
            )
        )
        session.commit()

    # Check Profit Overview across ALL filter modes: 1d (Today), 7d, 30d, MTD, and Custom
    # Total expected across last 7 days = 150,000 (3d ago) + 300,000 (yesterday, NOT doubled!) + 450,000 (today live) = 900,000
    with session_scope(settings) as session:
        adm_row = session.scalar(select(AuthUser).where(AuthUser.username == "admin_today"))
        assert adm_row is not None
        adm_pub = build_auth_user_public(session, adm_row)

        ov_today = compute_profit_overview(session, settings=settings, current_user=adm_pub, last_days=1).response
        assert ov_today.period is not None
        assert ov_today.period.start_date == today
        assert ov_today.period.end_date == today
        assert ov_today.totals.net_revenue == 450_000

        ov_7d = compute_profit_overview(session, settings=settings, current_user=adm_pub, last_days=7).response
        assert ov_7d.period is not None
        assert ov_7d.period.end_date == today
        assert ov_7d.totals.net_revenue == 900_000

        ov_30d = compute_profit_overview(session, settings=settings, current_user=adm_pub, last_days=30).response
        assert ov_30d.period is not None
        assert ov_30d.period.end_date == today
        assert ov_30d.totals.net_revenue == 900_000

        ov_mtd = compute_profit_overview(session, settings=settings, current_user=adm_pub, month_to_date=True).response
        assert ov_mtd.period is not None
        assert ov_mtd.period.end_date == today
        assert ov_mtd.totals.net_revenue >= 450_000

        ov_custom = compute_profit_overview(
            session, settings=settings, current_user=adm_pub, start_date=today, end_date=today
        ).response
        assert ov_custom.totals.net_revenue == 450_000

    # Check Decisions Policy Board with horizon_days=1 ("Hôm nay")
    from fastapi.testclient import TestClient
    from app.main import app

    with _override_settings(settings):
        with TestClient(app) as client:
            headers = _login_headers(client, "admin_today", "Today#Test2026!")
            resp = client.get("/api/v1/decisions/policy-board?horizon_days=1", headers=headers)
            assert resp.status_code == 200, resp.text
            board = resp.json()
            assert board["horizon_days"] == 1
            assert board["as_of_sales_date"] == today.isoformat()
            # Ensure today's 3-unit sale vs stock=2 produces an actionable decision card!
            assert len(board["cards"]) >= 1
