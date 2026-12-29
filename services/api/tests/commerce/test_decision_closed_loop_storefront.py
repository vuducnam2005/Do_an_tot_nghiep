"""PostgreSQL integration tests for Storefront Phase 3 (Closed-Loop Decision AI):
1. FEFO Near-Expiry Lot -> Propose -> Approve -> Storefront /expiry-deals (branch-scoped, PricingEngine, audit, 0 cost leak)
2. Back-in-Stock Alerts (dedup + rate-limit) & Anonymous Search Miss (bot-filtered, PII-stripped)
   -> /commerce/admin/demand-signals (donor transfer suggestion + strict branch isolation)
3. AI Shopping Concierge SSE Streaming (/storefront/concierge/chat/stream):
   - Mock streaming LLM injecting hallucinated SKU -> validated & stripped against live DB candidates
   - Zero cost_price / margin / supplier in LLM prompt or SSE output
   - 18+ alcohol guardrail on youth/child queries + deterministic fallback when provider unavailable
   - Public rate-limiting returns HTTP 429 cleanly.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import secrets
from typing import Iterator

import pytest
from sqlalchemy import select

from app.core.business_time import vietnam_date
from app.db.session import session_scope
from app.modules.audit.models import CentralAuditEvent
from app.modules.commerce import concierge_service
from app.modules.commerce.closed_loop_service import reset_closed_loop_rate_limits
from app.modules.commerce.models import (
    CommerceBackInStockAlert,
    CommerceExpiryMarkdownOffer,
    CommerceProductProfile,
    CommerceSearchMissDaily,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockBalance
from app.modules.products.models import InventoryItem, Product, ProductCategory
from tests.commerce.conftest import CommerceTestEnv


def _seed_product(
    env: CommerceTestEnv,
    *,
    sku: str,
    name: str,
    price_vnd: Decimal,
    cost_vnd: Decimal = Decimal("22000"),
    stock_loc_a: int = 25,
    stock_loc_b: int = 0,
    status: str = "ACTIVE",
    published: bool = True,
) -> tuple[int, str]:
    now = datetime.now(timezone.utc)
    with session_scope(env.settings) as s:
        cat = s.scalar(select(ProductCategory).where(ProductCategory.source_namespace == env.source_namespace))
        prod = Product(
            public_id=f"prd_{secrets.token_hex(6)}",
            source_namespace=env.source_namespace,
            external_product_id=sku,
            product_name=name,
            category_id=cat.id if cat else None,
            unit="chai",
            selling_price=price_vnd,
            cost_price=cost_vnd,
            currency="VND",
            status=status,
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=now,
            updated_at=now,
        )
        s.add(prod)
        s.flush()
        s.add(
            CommerceProductProfile(
                source_namespace=env.source_namespace,
                product_id=prod.id,
                slug=sku.lower().replace("_", "-"),
                is_published_online=published,
                is_featured=False,
                allow_preorder=False,
                min_order_qty=1,
                max_order_qty=50,
                qty_step=1,
                min_shelf_life_days=0,
                display_order=10,
                published_at=now if published else None,
                created_at=now,
                updated_at=now,
            )
        )
        s.add(
            InventoryItem(
                source_namespace=env.source_namespace,
                product_id=prod.id,
                on_hand_quantity=stock_loc_a + stock_loc_b,
                updated_at=now,
            )
        )
        s.add(
            StockBalance(
                source_namespace=env.source_namespace,
                location_id=env.loc_a_id,
                product_id=prod.id,
                opening_quantity=stock_loc_a,
                posted_movements_net=0,
                on_hand_quantity=stock_loc_a,
                reserved_quantity=0,
                updated_at=now,
            )
        )
        if stock_loc_b > 0:
            s.add(
                StockBalance(
                    source_namespace=env.source_namespace,
                    location_id=env.loc_b_id,
                    product_id=prod.id,
                    opening_quantity=stock_loc_b,
                    posted_movements_net=0,
                    on_hand_quantity=stock_loc_b,
                    reserved_quantity=0,
                    updated_at=now,
                )
            )
        s.commit()
        pid, pub = int(prod.id), prod.public_id
    invalidate_catalog_cache(env.source_namespace)
    return pid, pub


def _parse_sse(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    cur_event = "message"
    cur_data_lines: list[str] = []
    for line in raw_text.splitlines():
        if line.startswith("event:"):
            cur_event = line[6:].strip()
        elif line.startswith("data:"):
            cur_data_lines.append(line[5:].strip())
        elif line == "":
            if cur_data_lines:
                events.append((cur_event, json.loads("\n".join(cur_data_lines))))
                cur_event = "message"
                cur_data_lines = []
    if cur_data_lines:
        events.append((cur_event, json.loads("\n".join(cur_data_lines))))
    return events


def _assert_no_cost_or_margin_leak(raw_payload: str) -> None:
    lower = raw_payload.lower()
    for forbidden in ("cost_price", "unit_cost", "margin_pct", "gross_margin", "supplier_name"):
        assert forbidden not in lower, f"Leaked forbidden internal field {forbidden!r} in public payload"


def test_expiry_markdown_fefo_closed_loop_and_branch_scope(commerce_env: CommerceTestEnv) -> None:
    reset_closed_loop_rate_limits()
    env = commerce_env
    prod_id, prod_pub = _seed_product(
        env,
        sku="SKU-YOGURT-EXP",
        name="Sữa chua uống lên men 400ml",
        price_vnd=Decimal("100000"),
        cost_vnd=Decimal("52000"),
        stock_loc_a=20,
        stock_loc_b=15,
    )

    today_vn = vietnam_date(datetime.now(timezone.utc))
    exp_date = today_vn + timedelta(days=10)
    lot_pub = f"lot_{secrets.token_hex(6)}"
    with session_scope(env.settings) as s:
        s.add(
            InventoryLot(
                public_id=lot_pub,
                source_namespace=env.source_namespace,
                location_id=env.loc_a_id,
                product_id=prod_id,
                lot_code="LOT-FEFO-10D",
                manufactured_date=today_vn - timedelta(days=20),
                expiry_date=exp_date,
                expiry_date_type="EXPIRY",
                received_date=today_vn - timedelta(days=15),
                initial_quantity=20,
                remaining_quantity=16,
                quarantined_quantity=0,
                status="ACTIVE",
                source_type="OPENING_ASSIGNMENT",
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
        s.commit()

    # Branch B manager CANNOT propose a lot belonging to Branch A
    r_bm_b = env.client.post(
        "/api/v1/commerce/admin/expiry-markdowns/propose",
        headers={"Authorization": env.bm_b_user['Authorization']},
        json={"lot_id": lot_pub},
    )
    assert r_bm_b.status_code in (403, 404), r_bm_b.text

    # Admin proposes near-expiry lots -> default 30% for 10 days remaining
    r_prop = env.client.post(
        "/api/v1/commerce/admin/expiry-markdowns/propose",
        headers={"Authorization": env.admin_user['Authorization']},
        json={"location_id": env.loc_a_pub, "max_days_to_expiry": 30},
    )
    assert r_prop.status_code == 201, r_prop.text
    prop_data = r_prop.json()
    assert prop_data["created_count"] == 1
    offer = prop_data["items"][0]
    offer_id = offer["offer_id"]
    assert offer["status"] == "PROPOSED"
    assert offer["discount_pct"] == 30.0
    assert offer["original_price_vnd"] == 100000
    assert offer["markdown_price_vnd"] == 70000

    # Before approval, Storefront /expiry-deals must NOT publish PROPOSED offers
    r_pub_before = env.client.get(f"/api/v1/storefront/expiry-deals?location_id={env.loc_a_pub}")
    assert r_pub_before.status_code == 200
    assert r_pub_before.json()["items"] == []

    # Branch B manager CANNOT approve Branch A's offer
    r_bm_b_app = env.client.post(
        f"/api/v1/commerce/admin/expiry-markdowns/{offer_id}/approve",
        headers={"Authorization": env.bm_b_user['Authorization']},
        json={"discount_pct": 35},
    )
    assert r_bm_b_app.status_code == 403, r_bm_b_app.text

    # Admin approves with 35% clearance discount -> creates branch-scoped MarketingCampaign
    r_app = env.client.post(
        f"/api/v1/commerce/admin/expiry-markdowns/{offer_id}/approve",
        headers={"Authorization": env.admin_user['Authorization']},
        json={"discount_pct": 35, "note_vi": "Duyệt xả lô cận hạn 10 ngày"},
    )
    assert r_app.status_code == 200, r_app.text
    approved = r_app.json()
    assert approved["status"] == "ACTIVE"
    assert approved["campaign_code"] is not None
    assert approved["markdown_price_vnd"] == 65000

    # Storefront /expiry-deals at loc_a shows transparent HSD + canonical PricingEngine 65,000 VND
    r_pub_a = env.client.get(f"/api/v1/storefront/expiry-deals?location_id={env.loc_a_pub}")
    assert r_pub_a.status_code == 200, r_pub_a.text
    _assert_no_cost_or_margin_leak(r_pub_a.text)
    deals_a = r_pub_a.json()["items"]
    assert len(deals_a) == 1
    d0 = deals_a[0]
    assert d0["offer_id"] == offer_id
    assert d0["lot_code"] == "LOT-FEFO-10D"
    assert d0["expiry_date"] == exp_date.isoformat()
    assert d0["expiry_date_display"] == exp_date.strftime("%d/%m/%Y")
    assert d0["discount_pct"] == 35
    assert d0["card"]["product_id"] == prod_pub
    assert d0["card"]["promo_discount_pct"] == 35
    assert d0["card"]["selling_price_vnd"] == 65000
    assert d0["card"]["original_price_vnd"] == 100000

    # Storefront /expiry-deals at loc_b MUST NOT leak loc_a's clearance deal
    r_pub_b = env.client.get(f"/api/v1/storefront/expiry-deals?location_id={env.loc_b_pub}")
    assert r_pub_b.status_code == 200
    assert r_pub_b.json()["items"] == []

    # Verify audit trail persisted
    with session_scope(env.settings) as s:
        audit_row = s.scalar(
            select(CentralAuditEvent).where(
                CentralAuditEvent.source_namespace == env.source_namespace,
                CentralAuditEvent.event_action == "EXPIRY_MARKDOWN_APPROVE",
                CentralAuditEvent.target_id == offer_id,
            )
        )
        assert audit_row is not None

    # End offer cleanly -> disappears from Storefront /expiry-deals
    r_end = env.client.post(
        f"/api/v1/commerce/admin/expiry-markdowns/{offer_id}/end",
        headers={"Authorization": env.admin_user['Authorization']},
        json={"reason": "Đã bán hết lô cận hạn"},
    )
    assert r_end.status_code == 200, r_end.text
    assert r_end.json()["status"] == "ENDED"
    r_pub_after = env.client.get(f"/api/v1/storefront/expiry-deals?location_id={env.loc_a_pub}")
    assert r_pub_after.status_code == 200
    assert r_pub_after.json()["items"] == []


def test_back_in_stock_dedup_search_miss_and_branch_isolation(commerce_env: CommerceTestEnv) -> None:
    reset_closed_loop_rate_limits()
    env = commerce_env
    _pid, _pub = _seed_product(
        env,
        sku="SKU-OOS-MATCHA",
        name="Trà xanh Matcha Nhật Bản 100g",
        price_vnd=Decimal("145000"),
        stock_loc_a=0,
        stock_loc_b=42,
    )

    # 1. Guest registers back-in-stock twice with same session_key -> deduplicated!
    r_g1 = env.client.post(
        "/api/v1/storefront/alerts/back-in-stock",
        json={"product_sku": "SKU-OOS-MATCHA", "location_id": env.loc_a_pub, "session_key": "guest-sess-001"},
    )
    assert r_g1.status_code == 201, r_g1.text
    assert r_g1.json()["already_registered"] is False

    r_g2 = env.client.post(
        "/api/v1/storefront/alerts/back-in-stock",
        json={"product_sku": "SKU-OOS-MATCHA", "location_id": env.loc_a_pub, "session_key": "guest-sess-001"},
    )
    assert r_g2.status_code == 201, r_g2.text
    assert r_g2.json()["already_registered"] is True

    # 2. Logged-in customer registers twice -> deduplicated!
    r_c1 = env.client.post(
        "/api/v1/storefront/alerts/back-in-stock",
        headers={"Authorization": env.customer_a['Authorization']},
        json={"product_sku": "SKU-OOS-MATCHA", "location_id": env.loc_a_pub},
    )
    assert r_c1.status_code == 201, r_c1.text
    assert r_c1.json()["already_registered"] is False

    r_c2 = env.client.post(
        "/api/v1/storefront/alerts/back-in-stock",
        headers={"Authorization": env.customer_a['Authorization']},
        json={"product_sku": "SKU-OOS-MATCHA", "location_id": env.loc_a_pub},
    )
    assert r_c2.status_code == 201, r_c2.text
    assert r_c2.json()["already_registered"] is True

    # 3. Search miss recorded on real browser UA (x2), ignored on Bot UA, strips phone-like digits
    for _ in range(2):
        r_s = env.client.get(
            f"/api/v1/storefront/catalog?q=sua+hat+macca+khong+co+0912345678&location_id={env.loc_a_pub}",
            headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/126.0"},
        )
        assert r_s.status_code == 200
        assert r_s.json()["total"] == 0

    r_bot = env.client.get(
        f"/api/v1/storefront/catalog?q=sua+hat+macca+khong+co+0912345678&location_id={env.loc_a_pub}",
        headers={"User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1)"},
    )
    assert r_bot.status_code == 200

    # 4. Admin sees both signals cleanly + transfer donor from Branch B (qty 42)
    r_admin = env.client.get(
        "/api/v1/commerce/admin/demand-signals",
        headers={"Authorization": env.admin_user['Authorization']},
    )
    assert r_admin.status_code == 200, r_admin.text
    sig = r_admin.json()
    assert sig["summary"]["total_waiting_alerts"] == 2
    bis = [x for x in sig["back_in_stock_signals"] if x["sku"] == "SKU-OOS-MATCHA"]
    assert len(bis) == 1
    assert bis[0]["waiting_customers"] == 2
    assert bis[0]["recommended_action"] == "TRANSFER"
    assert bis[0]["donor_location_id"] == env.loc_b_pub
    assert bis[0]["donor_available_qty"] == 42

    sm = [x for x in sig["search_miss_signals"] if "macca" in x["query_normalized"]]
    assert len(sm) == 1
    assert sm[0]["miss_count"] == 2
    assert "0912345678" not in sm[0]["query_normalized"]
    assert "0912345678" not in sm[0]["query_display"]

    # 5. Branch B manager MUST NOT see Branch A's back-in-stock or Branch A's search misses
    r_bm_b = env.client.get(
        "/api/v1/commerce/admin/demand-signals",
        headers={"Authorization": env.bm_b_user['Authorization']},
    )
    assert r_bm_b.status_code == 200, r_bm_b.text
    bm_b_sig = r_bm_b.json()
    assert bm_b_sig["back_in_stock_signals"] == []
    assert bm_b_sig["search_miss_signals"] == []

    # Branch B manager explicitly requesting Branch A location_id -> 403
    r_bm_b_cross = env.client.get(
        f"/api/v1/commerce/admin/demand-signals?location_id={env.loc_a_pub}",
        headers={"Authorization": env.bm_b_user['Authorization']},
    )
    assert r_bm_b_cross.status_code == 403


def test_concierge_sse_streaming_grounding_18plus_and_rate_limit(
    commerce_env: CommerceTestEnv,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    reset_closed_loop_rate_limits()
    env = commerce_env

    _seed_product(
        env,
        sku="SKU-SHAMPOO-01",
        name="Dầu gội bưởi giảm rụng tóc Cocoon 500ml",
        price_vnd=Decimal("185000"),
        cost_vnd=Decimal("95000"),
        stock_loc_a=18,
    )
    _seed_product(
        env,
        sku="SKU-COND-01",
        name="Dầu xả mềm mượt giảm gãy rụng 500ml",
        price_vnd=Decimal("145000"),
        cost_vnd=Decimal("78000"),
        stock_loc_a=12,
    )
    _seed_product(
        env,
        sku="SKU-MASK-OOS",
        name="Kem ủ tóc phục hồi chuyên sâu 300ml",
        price_vnd=Decimal("120000"),
        stock_loc_a=0,
    )
    _seed_product(
        env,
        sku="SKU-MILK-KIDS",
        name="Sữa tươi tiệt trùng ít đường cho bé 180ml",
        price_vnd=Decimal("32000"),
        stock_loc_a=40,
    )
    _seed_product(
        env,
        sku="SKU-BEER-18",
        name="Bia Tiger lon 330ml thùng 6 lon",
        price_vnd=Decimal("99000"),
        stock_loc_a=30,
    )

    captured_prompts: list[tuple[str, str]] = []

    class _MockStreamingProvider:
        @property
        def is_configured(self) -> bool:
            return True

        def stream_insight(
            self,
            system_prompt: str,
            user_prompt: str,
            *,
            max_output_tokens: int | None = None,
        ) -> Iterator[str]:
            del max_output_tokens
            captured_prompts.append((system_prompt, user_prompt))
            # Deliberately emit a hallucinated SKU alongside valid real SKUs to test zero-hallucination filter
            yield "Với ngân sách 350.000 đ cho tóc dầu dễ rụng, bạn nên kết hợp "
            yield "bộ gội xả bưởi đang còn sẵn tại chi nhánh.\n"
            yield "[[SKUS:FAKE-SKU-999,SKU-SHAMPOO-01,SKU-COND-01,SKU-MASK-OOS]]"

    monkeypatch.setattr(concierge_service, "get_concierge_provider", lambda _s: _MockStreamingProvider())

    r_stream = env.client.post(
        "/api/v1/storefront/concierge/chat/stream",
        json={
            "message": "Tôi bị tóc dầu dễ rụng, ngân sách 350k mua bộ gội xả nào?",
            "location_id": env.loc_a_pub,
        },
    )
    assert r_stream.status_code == 200, r_stream.text
    assert r_stream.headers["content-type"].startswith("text/event-stream")
    _assert_no_cost_or_margin_leak(r_stream.text)

    # Confirm LLM prompt itself never contained cost_price, margin, or out-of-stock SKU
    assert len(captured_prompts) == 1
    _sys_p, user_p = captured_prompts[0]
    _assert_no_cost_or_margin_leak(user_p)
    assert "95000" not in user_p and "95.000" not in user_p
    assert "SKU-MASK-OOS" not in user_p

    events = _parse_sse(r_stream.text)
    event_names = [ev[0] for ev in events]
    assert "status" in event_names
    assert "delta" in event_names
    assert "products" in event_names
    assert event_names[-1] == "done"

    delta_text = "".join(data["text"] for name, data in events if name == "delta")
    assert "FAKE-SKU-999" not in delta_text
    assert "[[SKUS:" not in delta_text

    products_payload = next(data for name, data in events if name == "products")
    returned_skus = [item["sku"] for item in products_payload["items"]]
    assert "FAKE-SKU-999" not in returned_skus
    assert "SKU-MASK-OOS" not in returned_skus
    assert "SKU-SHAMPOO-01" in returned_skus
    assert "SKU-COND-01" in returned_skus

    done_payload = events[-1][1]
    assert done_payload["grounding_status"] == "UNVERIFIED_LLM_OUTPUT"

    # Test B: Unconfigured provider -> graceful deterministic fallback + 18+ alcohol guardrail on child query
    class _DisabledProvider:
        @property
        def is_configured(self) -> bool:
            return False

        def stream_insight(self, *args, **kwargs):  # pragma: no cover
            raise RuntimeError("Should not be called")

    monkeypatch.setattr(concierge_service, "get_concierge_provider", lambda _s: _DisabledProvider())

    r_kids = env.client.post(
        "/api/v1/storefront/concierge/chat/stream",
        json={
            "message": "Tìm đồ uống ăn sáng cho bé tiểu học dưới 150k, không cần bia nhé",
            "location_id": env.loc_a_pub,
        },
    )
    assert r_kids.status_code == 200, r_kids.text
    _assert_no_cost_or_margin_leak(r_kids.text)
    kids_events = _parse_sse(r_kids.text)
    kids_products = next(data for name, data in kids_events if name == "products")["items"]
    kids_skus = [item["sku"] for item in kids_products]
    assert "SKU-BEER-18" not in kids_skus
    assert "SKU-MILK-KIDS" in kids_skus
    assert kids_events[-1][1]["grounding_status"] == "DETERMINISTIC_FALLBACK"
    assert kids_events[-1][1]["safety_18plus_filtered"] is True

    # Test C: Rate limit kicks in cleanly with HTTP 429 after 12 requests/60s from same IP
    hit_429 = False
    for _ in range(14):
        r_rl = env.client.post(
            "/api/v1/storefront/concierge/chat/stream",
            json={"message": "Gợi ý đồ ăn sáng nhanh", "location_id": env.loc_a_pub},
        )
        if r_rl.status_code == 429:
            hit_429 = True
            break
    assert hit_429, "Expected public rate limit HTTP 429 after burst"
