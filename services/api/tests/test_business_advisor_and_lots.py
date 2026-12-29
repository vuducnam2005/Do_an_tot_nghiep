"""Comprehensive Oracle regression suite for Business Advisor & Inventory Lots/Expiry (M4)."""

from __future__ import annotations

from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import os
import secrets
from typing import Iterator

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.orm import Session

from app.ai.providers.base import AiProvider
from app.ai.router import get_ai_provider
from app.ai.schemas import AiProviderStatus
from app.core.config import Settings, get_settings
from app.db.session import normalize_postgres_dsn, session_scope
from app.main import create_app
from app.modules.advisor.rules import AdvisorRuleInput, evaluate_item_recommendation
from app.modules.auth.models import AuthSession, AuthUser
from app.modules.auth.schemas import AuthUserPublic, get_permissions_for_role
from app.modules.auth.service import generate_session_token, hash_password
from app.modules.inventory.lot_models import InventoryLot, InventoryLotMovement
from app.modules.inventory.lot_service import classify_expiry_bucket
from app.modules.inventory.models import StockBalance
from app.modules.inventory.service import _append_ledger_and_apply_balance
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product, ProductCategory
from app.modules.purchasing.models import Supplier, SupplierProductTerm
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem


class _FakeCountingProvider(AiProvider):
    """Deterministic test double tracking exact LLM invocation count."""

    provider_name = "gemini"
    model_name = "gemini-2.5-flash-test"

    def __init__(self, reply_fn) -> None:
        self._reply_fn = reply_fn
        self.calls: int = 0

    @property
    def is_configured(self) -> bool:
        return True

    def get_status(self) -> AiProviderStatus:
        return AiProviderStatus(
            provider=self.provider_name,
            configured=True,
            sdk_installed=True,
            model_configured=True,
            generation_enabled=True,
            can_generate=True,
            status="READY_WITH_API_KEY",
            message="Test provider ready",
        )

    def generate_insight(self, system_prompt: str, user_prompt: str) -> str:
        self.calls += 1
        return self._reply_fn(system_prompt, user_prompt, self.calls)


def _load_local_database_url() -> str:
    for var_name in ("TEST_DATABASE_URL", "DATABASE_URL"):
        env_url = os.environ.get(var_name, "").strip()
        if env_url:
            return env_url
    env_file = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".env.auth.local"))
    if os.path.isfile(env_file):
        found: dict[str, str] = {}
        with open(env_file, "r", encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                for prefix in ("TEST_DATABASE_URL=", "DATABASE_URL="):
                    if s.startswith(prefix):
                        found[prefix[:-1]] = s.split("=", 1)[1].strip().strip('"').strip("'")
        if found.get("TEST_DATABASE_URL"):
            return found["TEST_DATABASE_URL"]
        if found.get("DATABASE_URL"):
            return found["DATABASE_URL"]
    pytest.skip("TEST_DATABASE_URL / DATABASE_URL not available for PostgreSQL oracle tests.")


@pytest.fixture(scope="module")
def isolated_env(tmp_path_factory: pytest.TempPathFactory) -> Iterator[dict]:
    """Create an isolated PostgreSQL schema upgraded to Alembic head 20261216_0048 with oracle fixtures."""
    base_dsn = normalize_postgres_dsn(_load_local_database_url())
    schema = f"test_adv_{secrets.token_hex(4)}"
    eng = create_engine(base_dsn)
    with eng.begin() as conn:
        conn.execute(text(f"CREATE SCHEMA {schema}"))

    # Upgrade isolated schema to head
    with eng.connect() as conn:
        conn.execute(text(f"SET search_path TO {schema}"))
        conn.commit()
        cfg = Config(os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "alembic.ini")))
        cfg.attributes["connection"] = conn
        cfg.attributes["target_schema"] = schema
        cfg.attributes["skip_logging_config"] = True
        command.upgrade(cfg, "head")

    sep = "&" if "?" in base_dsn else "?"
    scoped_dsn = f"{base_dsn}{sep}options=-csearch_path%3D{schema}"
    settings = replace(
        get_settings(),
        database_url=scoped_dsn,
        sales_default_namespace="student_retail_v2_1",
        analytics_source_mode="auto",
    )

    ns = "student_retail_v2_1"
    today = date(2026, 12, 14)

    with session_scope(settings) as db:
        # 1. Users: admin, branch_manager (Branch A only), viewer (no finance:view_cost)
        u_admin = AuthUser(
            username="adv_admin",
            display_name="Chủ cửa hàng QA",
            role="admin",
            is_admin=True,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            password_hash=hash_password("TestPass#2026!"),
            must_change_password=False,
        )
        u_bm_a = AuthUser(
            username="adv_bm_a",
            display_name="Quản lý Chi nhánh A",
            role="branch_manager",
            is_admin=False,
            is_active=True,
            location_access_mode="SCOPED",
            password_hash=hash_password("TestPass#2026!"),
            must_change_password=False,
        )
        u_viewer = AuthUser(
            username="adv_viewer",
            display_name="Người xem không thấy giá vốn",
            role="viewer",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            password_hash=hash_password("TestPass#2026!"),
            must_change_password=False,
        )
        db.add_all([u_admin, u_bm_a, u_viewer])
        db.flush()

        # 2. Locations: Branch A & Branch B
        loc_a = OrgLocation(
            public_id="loc_aaaa111122223333",
            source_namespace=ns,
            location_code="CN_A",
            location_name="Chi nhánh An Bình",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        loc_b = OrgLocation(
            public_id="loc_bbbb111122223333",
            source_namespace=ns,
            location_code="CN_B",
            location_name="Chi nhánh Bình Minh",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        db.add_all([loc_a, loc_b])
        db.flush()

        db.add(
            UserLocationMembership(
                user_id=u_bm_a.id,
                location_id=loc_a.id,
                source_namespace=ns,
                is_active=True,
            )
        )

        # 3. Categories
        cat_drink = ProductCategory(
            source_namespace=ns,
            name="Đồ uống",
            normalized_name="do uong",
            is_active=True,
        )
        cat_food = ProductCategory(
            source_namespace=ns,
            name="Thực phẩm",
            normalized_name="thuc pham",
            is_active=True,
        )
        db.add_all([cat_drink, cat_food])
        db.flush()

        old_created = datetime(2025, 1, 1, tzinfo=timezone.utc)
        new_created = datetime(2026, 11, 20, tzinfo=timezone.utc)  # < 14 days from 2026-11-23

        # 4. Products (diverse oracle cases including mixed units, loss, missing cost, 0-sales OOS, 0-sales in stock, formula injection name)
        p_best = Product(
            public_id="prd_0001000100010001",
            source_namespace=ns,
            external_product_id="SKU-BEST",
            product_name="Sữa tươi 1L",
            category_id=cat_drink.id,
            unit="chai",
            selling_price=Decimal("40000"),
            cost_price=Decimal("30000"),  # 25% margin
            reorder_point=15,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=old_created,
        )
        p_loss = Product(
            public_id="prd_0002000200020002",
            source_namespace=ns,
            external_product_id="SKU-LOSS",
            product_name="=SUM(A1) Bánh xả lỗ",  # CSV formula injection test!
            category_id=cat_food.id,
            unit="hộp",
            selling_price=Decimal("10000"),
            cost_price=Decimal("15000"),  # -50% gross loss!
            reorder_point=5,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=old_created,
        )
        p_nocost = Product(
            public_id="prd_0003000300030003",
            source_namespace=ns,
            external_product_id="SKU-NOCOST",
            product_name="Gạo thơm 5kg",
            category_id=cat_food.id,
            unit="kg",
            selling_price=Decimal("100000"),
            cost_price=None,  # NULL cost — MUST NOT become 0!
            reorder_point=5,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=old_created,
        )
        p_zero_oos = Product(
            public_id="prd_0004000400040004",
            source_namespace=ns,
            external_product_id="SKU-OOS",
            product_name="Nước suối hết hàng",
            category_id=cat_drink.id,
            unit="chai",
            selling_price=Decimal("10000"),
            cost_price=Decimal("6000"),
            reorder_point=10,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=old_created,
        )
        p_zero_stock = Product(
            public_id="prd_0005000500050005",
            source_namespace=ns,
            external_product_id="SKU-UNSOLD",
            product_name="Trà túi lọc chưa bán",
            category_id=cat_drink.id,
            unit="hộp",
            selling_price=Decimal("50000"),
            cost_price=Decimal("45000"),  # thin 10%
            reorder_point=5,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=old_created,
        )
        p_new = Product(
            public_id="prd_0006000600060006",
            source_namespace=ns,
            external_product_id="SKU-NEW",
            product_name="Bánh mới lên kệ",
            category_id=cat_food.id,
            unit="hộp",
            selling_price=Decimal("30000"),
            cost_price=Decimal("20000"),
            reorder_point=5,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=new_created,
        )
        p_discont = Product(
            public_id="prd_0007000700070007",
            source_namespace=ns,
            external_product_id="SKU-STOP",
            product_name="Sữa ngừng bán",
            category_id=cat_drink.id,
            unit="chai",
            selling_price=Decimal("20000"),
            cost_price=Decimal("14000"),
            reorder_point=0,
            status="INACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=old_created,
        )
        db.add_all([p_best, p_loss, p_nocost, p_zero_oos, p_zero_stock, p_new, p_discont])
        db.flush()

        # 5. StockBalances at Branch A and Branch B
        def _mk_bal(loc: OrgLocation, prod: Product, qty: int, reorder: int | None) -> StockBalance:
            return StockBalance(
                source_namespace=ns,
                location_id=loc.id,
                product_id=prod.id,
                opening_quantity=qty,
                posted_movements_net=0,
                on_hand_quantity=qty,
                reserved_quantity=0,
                reorder_level=reorder,
            )

        db.add_all([
            _mk_bal(loc_a, p_best, 30, 15),
            _mk_bal(loc_b, p_best, 20, 10),
            _mk_bal(loc_a, p_loss, 25, 5),
            _mk_bal(loc_a, p_nocost, 12, 5),
            _mk_bal(loc_a, p_zero_oos, 0, 10),     # Out of stock -> 0 sales!
            _mk_bal(loc_a, p_zero_stock, 40, 5),   # High stock, 0 sales!
            _mk_bal(loc_a, p_new, 10, 5),
            _mk_bal(loc_a, p_discont, 8, 0),
        ])

        # 6. SalesOrders in window 2026-10-25..2026-11-23 (30 days) + previous 2026-09-25..2026-10-24
        # Order 1 (Branch A, multi-line: SKU-BEST + SKU-LOSS) -> proves order_penetration_pct sum > 100%!
        # Order 2 (Branch A, multi-line: SKU-BEST + SKU-NOCOST)
        # Order 3 (Branch B, SKU-BEST)
        # Previous period order: SKU-BEST revenue = 200_000 (so growth = (600_000 - 200_000)/200_000 = +200%)
        batch = SalesImportBatch(
            public_id="imp_11112222333344445555",
            source_namespace=ns,
            source_profile="student_retail_v2_1",
            data_classification="DEMO_SYNTHETIC_DATA",
            currency="VND",
            original_filename="oracle_seed.csv",
            file_checksum_sha256=secrets.token_hex(32),
            file_size_bytes=512,
            raw_artifact_relpath="bronze/oracle_seed.csv",
            import_status="COMMITTED",
            publish_status="PUBLISHED",
            created_by_user_id=u_admin.id,
        )
        db.add(batch)
        db.flush()

        row_counter = [2]

        def _add_order(
            ext_id: str,
            o_date: date,
            loc: OrgLocation,
            lines: list[tuple[Product, str, int, int, int | None]],
        ) -> None:
            tot_qty = sum(x[2] for x in lines)
            tot_rev = sum(x[3] for x in lines)
            o = SalesOrder(
                public_id=f"ord_{secrets.token_hex(10)}",
                source_namespace=ns,
                external_order_id=ext_id,
                order_date=o_date,
                channel="POS_A" if loc.id == loc_a.id else "POS_B",
                location_id=loc.id,
                branch_attribution_basis="EXPLICIT_ORDER",
                currency="VND",
                item_count=len(lines),
                total_quantity=tot_qty,
                total_revenue=Decimal(tot_rev),
                data_classification="DEMO_SYNTHETIC_DATA",
                content_hash_sha256=secrets.token_hex(32),
                import_batch_id=batch.id,
            )
            db.add(o)
            db.flush()
            for prod, cat_name, qty, rev, cogs in lines:
                unit_p = Decimal(rev) / Decimal(qty)
                gp = (rev - cogs) if cogs is not None else None
                db.add(
                    SalesOrderItem(
                        order_id=o.id,
                        product_id=prod.external_product_id,
                        product_name=prod.product_name,
                        category=cat_name,
                        quantity=qty,
                        unit_price=unit_p,
                        line_revenue=Decimal(rev),
                        line_cogs=Decimal(cogs) if cogs is not None else None,
                        line_gross_profit=Decimal(gp) if gp is not None else None,
                        cost_basis_source="CATALOG_REFERENCE_COST" if cogs is not None else "UNVERIFIED_MISSING_COST",
                        source_row_number=row_counter[0],
                    )
                )
                row_counter[0] += 1

        # Current period: max date = 2026-11-23
        # Branch A:
        #   ORD-C1 (2026-11-20): SKU-BEST qty=5 rev=200_000 cogs=150_000 (gp=+50_000, 25%); SKU-LOSS qty=2 rev=20_000 cogs=30_000 (gp=-10_000, -50%)
        #   ORD-C2 (2026-11-21): SKU-BEST qty=5 rev=200_000 cogs=150_000; SKU-NOCOST qty=1 rev=100_000 cogs=NULL
        #   ORD-C3 (2026-11-23): SKU-BEST qty=5 rev=200_000 cogs=150_000
        # Branch B:
        #   ORD-B1 (2026-11-22): SKU-BEST qty=5 rev=200_000 cogs=150_000
        # Totals across all locations:
        #   Total revenue = 920_000 (SKU-BEST: 800_000, SKU-LOSS: 20_000, SKU-NOCOST: 100_000)
        #   Cost-covered revenue = 820_000 (uncovered = 100_000 for SKU-NOCOST!)
        #   Total COGS = 600_000 + 30_000 = 630_000
        #   Total GP = 200_000 - 10_000 = 190_000
        #   Exact group gross margin = 190_000 / 820_000 * 100 = 23.17% (NOT mean(25%, -50%) = -12.5%!)
        _add_order("ORD-C1", date(2026, 11, 20), loc_a, [
            (p_best, "Đồ uống", 5, 200_000, 150_000),
            (p_loss, "Thực phẩm", 2, 20_000, 30_000),
        ])
        _add_order("ORD-C2", date(2026, 11, 21), loc_a, [
            (p_best, "Đồ uống", 5, 200_000, 150_000),
            (p_nocost, "Thực phẩm", 1, 100_000, None),
        ])
        _add_order("ORD-C3", date(2026, 11, 23), loc_a, [
            (p_best, "Đồ uống", 5, 200_000, 150_000),
        ])
        _add_order("ORD-B1", date(2026, 11, 22), loc_b, [
            (p_best, "Đồ uống", 5, 200_000, 150_000),
        ])

        # Previous period (2026-09-25..2026-10-24):
        _add_order("ORD-P1", date(2026, 10, 10), loc_a, [
            (p_best, "Đồ uống", 5, 200_000, 150_000),
        ])

        # Create bearer tokens cleanly
        def _mk_token(u: AuthUser) -> str:
            raw_tok, tok_hash = generate_session_token()
            now_utc = datetime.now(timezone.utc)
            db.add(
                AuthSession(
                    public_id=f"ses_{secrets.token_hex(10)}",
                    user_id=u.id,
                    token_hash=tok_hash,
                    created_at=now_utc,
                    expires_at=now_utc + timedelta(hours=8),
                )
            )
            return raw_tok

        tok_admin = _mk_token(u_admin)
        tok_bm_a = _mk_token(u_bm_a)
        tok_viewer = _mk_token(u_viewer)
        db.commit()

    yield {
        "settings": settings,
        "schema": schema,
        "tok_admin": tok_admin,
        "tok_bm_a": tok_bm_a,
        "tok_viewer": tok_viewer,
        "loc_a_pub": "loc_aaaa111122223333",
        "loc_b_pub": "loc_bbbb111122223333",
        "today": today,
    }

    with eng.begin() as conn:
        conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
    eng.dispose()


def _make_client(settings: Settings, fake_provider: AiProvider | None = None) -> TestClient:
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: settings
    if fake_provider is not None:
        app.dependency_overrides[get_ai_provider] = lambda: fake_provider
    return TestClient(app)


# ==============================================================================
# ORACLE 1 & 2: Full-scope ranking, zero-sales items, denominators, mixed units
# ==============================================================================
def test_oracle_1_and_2_sales_full_scope_denominators_and_mixed_units(isolated_env: dict) -> None:
    client = _make_client(isolated_env["settings"])
    headers = {"Authorization": f"Bearer {isolated_env['tok_admin']}"}

    r = client.get("/api/v1/advisor/sales-trend?period_days=30&page=1&page_size=20", headers=headers)
    assert r.status_code == 200, r.text
    body = r.json()

    # All 7 catalog products must appear (including 0-sales OOS, unsold in-stock, new, discontinued!)
    assert body["total_items"] == 7
    by_pid = {it["product_id"]: it for it in body["items"]}
    assert set(by_pid.keys()) == {
        "SKU-BEST", "SKU-LOSS", "SKU-NOCOST", "SKU-OOS", "SKU-UNSOLD", "SKU-NEW", "SKU-STOP"
    }

    # Out-of-stock 0-sales MUST NOT be classified as SLOW_MOVING
    assert by_pid["SKU-OOS"]["sales_tier"] == "OUT_OF_STOCK_NO_SALES"
    assert by_pid["SKU-UNSOLD"]["sales_tier"] == "NO_SALES_IN_PERIOD"
    assert by_pid["SKU-NEW"]["sales_tier"] == "NEW_PRODUCT_OBSERVING"
    assert by_pid["SKU-STOP"]["sales_tier"] == "DISCONTINUED"

    # Mixed units guard (chai, hộp, kg)
    assert body["unit_compatibility"] == "MIXED_UNITS"
    assert set(body["distinct_units"]) == {"chai", "hộp", "kg"}

    # Revenue share reconciles to 100% across categories
    cat_share_sum = round(sum(c["revenue_share_pct"] for c in body["category_mix"]), 2)
    assert abs(cat_share_sum - 100.0) <= 0.05

    # Order penetration on multi-line orders:
    # Total distinct orders = 4. SKU-BEST in 4/4 = 100%, SKU-LOSS in 1/4 = 25%, SKU-NOCOST in 1/4 = 25% -> sum = 150% > 100%!
    assert body["total_distinct_orders"] == 4
    assert by_pid["SKU-BEST"]["order_penetration_pct"] == 100.0
    assert by_pid["SKU-LOSS"]["order_penetration_pct"] == 25.0
    assert by_pid["SKU-NOCOST"]["order_penetration_pct"] == 25.0
    total_penetration = sum((it["order_penetration_pct"] or 0.0) for it in body["items"])
    assert total_penetration > 100.0

    # Zero previous period growth MUST be None + ZERO_PREVIOUS_PERIOD (never Infinity/NaN/+100%)
    assert by_pid["SKU-LOSS"]["revenue_growth_pct"] is None
    assert by_pid["SKU-LOSS"]["growth_status"] == "ZERO_PREVIOUS_PERIOD"

    # Missing calendar days in 30-day window stay observed=False, revenue_vnd=None (no fake smoothing)
    unobserved_days = [pt for pt in body["trend_series"] if not pt["observed"]]
    assert len(unobserved_days) > 0
    assert all(pt["revenue_vnd"] is None for pt in unobserved_days)

    # Full-scope sorting BEFORE pagination: ascending revenue puts 0-sales items on page 1!
    r_asc = client.get(
        "/api/v1/advisor/sales-trend?period_days=30&sort_by=revenue&sort_dir=asc&page=1&page_size=2",
        headers=headers,
    )
    assert r_asc.status_code == 200
    assert all(it["revenue_vnd"] == 0 for it in r_asc.json()["items"])


def test_what_changed_most_and_what_needs_stock_is_counted_per_store(isolated_env: dict) -> None:
    client = _make_client(isolated_env["settings"])
    admin = {"Authorization": f"Bearer {isolated_env['tok_admin']}"}
    manager = {"Authorization": f"Bearer {isolated_env['tok_bm_a']}"}
    viewer = {"Authorization": f"Bearer {isolated_env['tok_viewer']}"}

    def read(path: str, headers: dict, **params: object) -> dict:
        answer = client.get(f"/api/v1/advisor/{path}", headers=headers, params=params)
        assert answer.status_code == 200, answer.text
        return answer.json()

    overview = read("overview", admin, period_days=30)
    gain = overview["largest_gain"]
    assert (gain["product_id"], gain["previous_revenue_vnd"], gain["revenue_vnd"]) == ("SKU-BEST", 200_000, 800_000)
    # Only SKU-OOS is at its minimum; a store that never stocked a product is not short of it
    assert overview["short_products_count"] == 1
    mix = {row["key"]: row["products_count"] for row in overview["operating_mix"]}
    assert mix["STOCK_ACTION"] == 1 and mix["BEST_SELLER"] >= 1
    # The two that never sold and the discontinued one belong to no group; nobody is counted twice
    assert sum(mix.values()) == 4

    # Two days against the two before: SKU-BEST sold the same, the other two sold nothing
    drops = read("sales-trend", admin, start_date="2026-11-22", end_date="2026-11-23")["largest_drops"]
    assert [(row["product_id"], row["revenue_vnd"], row["previous_revenue_vnd"]) for row in drops] == [
        ("SKU-NOCOST", 0, 100_000),
        ("SKU-LOSS", 0, 20_000),
    ]
    assert read("sales-trend", admin, period_days=30)["largest_drops"] == []

    # Every product a store stocks is counted once, on days of cover, as empty or as unsold
    everywhere = read("inventory-expiry", admin)
    own_store = read("inventory-expiry", manager)
    counted = lambda body: sum(row["count"] for row in body["cover_buckets"]) + body["unsold_store_products_count"]  # noqa: E731
    assert counted(everywhere) == 7  # six active products at store A, one of them at store B too
    assert counted(own_store) == 6
    assert {row["key"]: row["count"] for row in everywhere["cover_buckets"]}["EMPTY"] == 1

    # Nothing about cost reaches an account that may not see it
    hidden = read("overview", viewer, period_days=30)
    for field in ("period_gross_margin_pct", "period_gross_profit_vnd"):
        assert hidden["largest_gain"][field] is None
        assert gain[field] is not None


# ==============================================================================
# ORACLE 3: Gross profit ratio of sums, NULL cost, and strict finance:view_cost
# ==============================================================================
def test_oracle_3_gross_profit_math_and_strict_cost_permission(isolated_env: dict) -> None:
    client = _make_client(isolated_env["settings"])
    admin_h = {"Authorization": f"Bearer {isolated_env['tok_admin']}"}
    viewer_h = {"Authorization": f"Bearer {isolated_env['tok_viewer']}"}

    # Admin profitability oracle check
    r_prof = client.get("/api/v1/advisor/profitability?period_days=30", headers=admin_h)
    assert r_prof.status_code == 200, r_prof.text
    prof = r_prof.json()

    assert prof["total_net_revenue_vnd"] == 920_000
    assert prof["cost_covered_revenue_vnd"] == 820_000
    assert prof["uncovered_revenue_vnd"] == 100_000  # SKU-NOCOST never coerced to 0!
    assert prof["total_cogs_vnd"] == 630_000
    assert prof["total_gross_profit_vnd"] == 190_000
    # Ratio of sums = 190_000 / 820_000 * 100 = 23.17% (NOT mean of 25% and -50%!)
    assert prof["group_gross_margin_pct"] == 23.17
    assert prof["loss_products_count"] == 1
    assert prof["missing_cost_products_count"] == 1
    # Mixed positive & negative category/product GP -> pie blocked!
    by_pid = {it["product_id"]: it for it in prof["items"]}
    assert by_pid["SKU-LOSS"]["period_gross_profit_vnd"] == -10_000
    assert by_pid["SKU-LOSS"]["margin_band"] == "LOSS"
    assert by_pid["SKU-NOCOST"]["period_cogs_vnd"] is None
    assert by_pid["SKU-NOCOST"]["period_gross_profit_vnd"] is None
    assert by_pid["SKU-NOCOST"]["margin_band"] == "MISSING_COST"

    # Restricted viewer (lacks finance:view_cost) -> 403 on /profitability & profit export!
    assert client.get("/api/v1/advisor/profitability", headers=viewer_h).status_code == 403
    assert client.get("/api/v1/advisor/export.csv?tab=profit", headers=viewer_h).status_code == 403

    # Zero finance leak on overview, sales-trend, actions, item detail, CSV export!
    r_ov_v = client.get("/api/v1/advisor/overview", headers=viewer_h)
    assert r_ov_v.status_code == 200
    ov_v = r_ov_v.json()
    assert ov_v["scope"]["cost_visibility"] == "RESTRICTED"
    assert ov_v["total_gross_profit_vnd"] is None
    assert ov_v["gross_margin_pct"] is None
    assert ov_v["loss_making_products_count"] is None

    r_sales_v = client.get("/api/v1/advisor/sales-trend", headers=viewer_h)
    assert r_sales_v.status_code == 200
    assert all(
        it["period_gross_margin_pct"] is None and it["period_gross_profit_vnd"] is None
        for it in r_sales_v.json()["items"]
    )

    r_det_v = client.get("/api/v1/advisor/items/SKU-LOSS", headers=viewer_h)
    assert r_det_v.status_code == 200
    det_v = r_det_v.json()
    assert det_v["profitability"] is None
    # Item detail MUST keep full-scope denominators (1/4 orders = 25%, 20k/920k = 2.17%, NOT 100%!)
    assert det_v["sales"]["order_penetration_pct"] == 25.0
    assert abs(det_v["sales"]["revenue_share_pct"] - 2.17) <= 0.02
    # Must NOT leak "lỗ gộp" in recommendation text for restricted user!
    assert "lỗ gộp" not in det_v["recommendation"]["summary_reason_vi"].lower()

    r_csv_v = client.get("/api/v1/advisor/export.csv?tab=sales", headers=viewer_h)
    assert r_csv_v.status_code == 200
    csv_text = r_csv_v.content.decode("utf-8-sig")
    assert "Lãi gộp" not in csv_text and "Biên lãi gộp" not in csv_text
    # Formula injection neutralization check!
    assert "'=SUM(A1) Bánh xả lỗ" in csv_text


# ==============================================================================
# ORACLE 4: Inventory Lots, Expiry Buckets, FEFO Reconciliation, CSV Import, RBAC
# ==============================================================================
def test_oracle_4_inventory_lots_expiry_buckets_fefo_and_reconciliation(isolated_env: dict) -> None:
    # Pure mutually exclusive bucket boundary tests
    ev = date(2026, 12, 14)
    assert classify_expiry_bucket(date(2026, 12, 13), ev) == ("EXPIRED", -1)
    assert classify_expiry_bucket(date(2026, 12, 14), ev) == ("EXPIRING_TODAY", 0)
    assert classify_expiry_bucket(date(2026, 12, 21), ev) == ("EXPIRING_7D", 7)
    assert classify_expiry_bucket(date(2026, 12, 22), ev) == ("EXPIRING_30D", 8)
    assert classify_expiry_bucket(date(2027, 1, 13), ev) == ("EXPIRING_30D", 30)
    assert classify_expiry_bucket(date(2027, 1, 14), ev) == ("HEALTHY", 31)
    assert classify_expiry_bucket(None, ev) == ("NO_EXPIRY", None)

    client = _make_client(isolated_env["settings"])
    admin_h = {"Authorization": f"Bearer {isolated_env['tok_admin']}"}
    bm_a_h = {"Authorization": f"Bearer {isolated_env['tok_bm_a']}"}
    viewer_h = {"Authorization": f"Bearer {isolated_env['tok_viewer']}"}
    loc_a = isolated_env["loc_a_pub"]
    loc_b = isolated_env["loc_b_pub"]

    # Viewer cannot create lots (403); Branch Manager A cannot create lot in Branch B (403)
    assert client.post(
        "/api/v1/inventory/lots",
        headers=viewer_h,
        json={"location_id": loc_a, "product_id": "SKU-BEST", "lot_code": "V-1", "quantity": 5},
    ).status_code == 403
    assert client.post(
        "/api/v1/inventory/lots",
        headers=bm_a_h,
        json={"location_id": loc_b, "product_id": "SKU-BEST", "lot_code": "B-UNAUTH", "quantity": 5},
    ).status_code == 403

    # Multi-lot on same SKU-BEST at Branch A (on_hand=30):
    # Lot 1: EXPIRED (qty=4), Lot 2: EXPIRING_7D (qty=8), Lot 3: HEALTHY (qty=10) -> total tracked = 22, untracked = 8!
    from app.modules.inventory.lot_service import business_today_vn

    t_vn = business_today_vn()
    r1 = client.post(
        "/api/v1/inventory/lots",
        headers=admin_h,
        json={
            "location_id": loc_a,
            "product_id": "SKU-BEST",
            "lot_code": "LOT-EXP",
            "quantity": 4,
            "expiry_date": (t_vn - timedelta(days=2)).isoformat(),
            "idempotency_key": "idem-lot-exp-1",
        },
    )
    assert r1.status_code == 201, r1.text
    lot_exp = r1.json()
    assert lot_exp["expiry_bucket"] == "EXPIRED"
    assert lot_exp["status"] == "EXPIRED_BLOCKED"

    # Idempotent replay returns exact same lot!
    r1_replay = client.post(
        "/api/v1/inventory/lots",
        headers=admin_h,
        json={
            "location_id": loc_a,
            "product_id": "SKU-BEST",
            "lot_code": "LOT-EXP",
            "quantity": 4,
            "expiry_date": (t_vn - timedelta(days=2)).isoformat(),
            "idempotency_key": "idem-lot-exp-1",
        },
    )
    assert r1_replay.status_code == 201
    assert r1_replay.json()["public_id"] == lot_exp["public_id"]

    # Refuses to RELEASE an expired lot for sale!
    r_rel = client.post(
        f"/api/v1/inventory/lots/{lot_exp['public_id']}/status",
        headers=admin_h,
        json={"action": "RELEASE", "note": "Thử mở bán lô hết hạn"},
    )
    assert r_rel.status_code in (400, 409, 422)

    # Create Lot 2 (near 7d, qty=8) and Lot 3 (healthy, qty=10) via two-step CSV import!
    csv_body = (
        "location_code,product_id,lot_code,quantity,manufactured_date,expiry_date,expiry_date_type,note\n"
        f"CN_A,SKU-BEST,LOT-7D,8,{(t_vn - timedelta(days=20)).isoformat()},{(t_vn + timedelta(days=5)).isoformat()},EXPIRY,Lô cận hạn\n"
        f"CN_A,SKU-BEST,LOT-OK,10,{(t_vn - timedelta(days=10)).isoformat()},{(t_vn + timedelta(days=60)).isoformat()},EXPIRY,Lô mới\n"
    )
    r_prev = client.post(
        "/api/v1/inventory/lots/import/preview",
        headers=bm_a_h,
        json={"csv_content": csv_body},
    )
    assert r_prev.status_code == 200, r_prev.text
    assert r_prev.json()["can_commit"] is True
    assert r_prev.json()["valid_rows"] == 2

    r_com = client.post(
        "/api/v1/inventory/lots/import/commit",
        headers=bm_a_h,
        json={"csv_content": csv_body, "idempotency_key": "csv-batch-1"},
    )
    assert r_com.status_code == 201, r_com.text
    assert r_com.json()["created_lots_count"] == 2
    assert r_com.json()["replayed"] is False

    # Replay CSV commit is idempotent!
    r_com2 = client.post(
        "/api/v1/inventory/lots/import/commit",
        headers=bm_a_h,
        json={"csv_content": csv_body, "idempotency_key": "csv-batch-1"},
    )
    assert r_com2.status_code == 201
    assert r_com2.json()["replayed"] is True

    # Reconciliation cap: remaining untracked room at Branch A for SKU-BEST is 30 - 22 = 8 -> qty=9 MUST FAIL!
    r_over = client.post(
        "/api/v1/inventory/lots",
        headers=admin_h,
        json={
            "location_id": loc_a,
            "product_id": "SKU-BEST",
            "lot_code": "LOT-EXCEED",
            "quantity": 9,
            "expiry_date": (t_vn + timedelta(days=90)).isoformat(),
        },
    )
    assert r_over.status_code in (400, 409, 422)

    # Check separate lots/products/units counts across buckets
    r_list = client.get(f"/api/v1/inventory/lots?location_id={loc_a}", headers=admin_h)
    assert r_list.status_code == 200
    lbody = r_list.json()
    bmap = {b["bucket"]: b for b in lbody["bucket_summary"]}
    assert bmap["EXPIRED"]["lots_count"] == 1 and bmap["EXPIRED"]["units_quantity"] == 4
    assert bmap["EXPIRING_7D"]["lots_count"] == 1 and bmap["EXPIRING_7D"]["units_quantity"] == 8
    assert bmap["HEALTHY"]["lots_count"] == 1 and bmap["HEALTHY"]["units_quantity"] == 10
    # Untracked legacy stock at Branch A: (30-22) + 25 + 12 + 0 + 40 + 10 + 8 = 103
    assert lbody["untracked_stock_units"] == 103

    # FEFO sale issue reconciliation WITHOUT double-deducting StockBalance!
    with session_scope(isolated_env["settings"]) as db:
        loc_a_row = db.scalar(select(OrgLocation).where(OrgLocation.public_id == loc_a))
        prod_row = db.scalar(select(Product).where(Product.external_product_id == "SKU-BEST"))
        bal = db.scalar(
            select(StockBalance).where(
                StockBalance.location_id == loc_a_row.id,
                StockBalance.product_id == prod_row.id,
            )
        )
        assert bal.on_hand_quantity == 30
        _append_ledger_and_apply_balance(
            db,
            balance=bal,
            movement_type="SALE_ISSUE",
            quantity_delta=-10,  # Should take 8 from LOT-7D (depleting it) + 2 from LOT-OK (leaving 8), skipping EXPIRED LOT-EXP!
            reference_doc_type="OPERATIONAL_SALE",
            reference_doc_id="opso_test_fefo_1",
            reference_code="BH-FEFO-001",
            reason="Test FEFO sale allocation",
            actor_user_id=None,
            occurred_at=datetime.now(timezone.utc),
        )
        db.commit()

        # Verify StockBalance deducted ONCE (30 -> 20, NOT 10!)
        db.refresh(bal)
        assert bal.on_hand_quantity == 20
        lots_after = {
            lt.lot_code: lt
            for lt in db.scalars(
                select(InventoryLot).where(
                    InventoryLot.location_id == loc_a_row.id,
                    InventoryLot.product_id == prod_row.id,
                )
            ).all()
        }
        assert lots_after["LOT-EXP"].remaining_quantity == 4  # Expired untouched by normal sale!
        assert lots_after["LOT-7D"].remaining_quantity == 0
        assert lots_after["LOT-7D"].status == "DEPLETED"
        assert lots_after["LOT-OK"].remaining_quantity == 8
        assert sum(lt.remaining_quantity for lt in lots_after.values()) <= bal.on_hand_quantity


# ==============================================================================
# ORACLE 5: Deterministic Rule Conflicts & Idempotent Decision Handoff
# ==============================================================================
def test_oracle_5_rule_conflicts_and_idempotent_handoff(isolated_env: dict) -> None:
    base_kwargs = dict(
        product_id="P1",
        product_name="Sữa tươi",
        category="Đồ uống",
        unit="chai",
        product_status="ACTIVE",
        product_age_days=120,
        location_id=None,
        location_name="Toàn chuỗi",
        window_days=30,
        sales_tier="BEST_SELLER",
        revenue_vnd=5_000_000,
        previous_revenue_vnd=4_500_000,
        revenue_growth_pct=11.1,
        units_sold=120,
        distinct_orders=45,
        active_sales_days=25,
        revenue_share_pct=12.0,
        has_stock_record=True,
        on_hand_quantity=10,
        sellable_quantity=10,
        inbound_quantity=0,
        reorder_level=15,
        daily_velocity=4.0,
        days_of_cover=2.5,
        has_supplier_terms=False,
        suggested_order_qty=None,
        has_any_lot_for_item=True,
        expired_units=0,
        expiring_today_units=0,
        near_expiry_7d_units=0,
        near_expiry_30d_units=0,
        earliest_expiry_date=None,
        cost_visibility="VISIBLE",
        period_gross_profit_vnd=1_250_000,
        period_gross_margin_pct=25.0,
        cost_coverage_pct=100.0,
        margin_band="HEALTHY_MARGIN",
        cost_basis_source="CATALOG_REFERENCE_COST",
        can_propose_decisions=True,
    )

    # Conflict 1: Best seller + low stock + heavy near-expiry <=7d -> MUST NOT suggest restock!
    a_near = evaluate_item_recommendation(
        AdvisorRuleInput(**{**base_kwargs, "near_expiry_7d_units": 6})
    )
    assert a_near.action_code == "CHECK_EXPIRY_OR_DATA"
    assert "CONFLICT_NEAR_EXPIRY_VS_RESTOCK" in a_near.conflict_codes
    assert a_near.is_probability_of_success is False

    # Conflict 2: Expired stock -> top priority quarantine, never sell!
    a_exp = evaluate_item_recommendation(
        AdvisorRuleInput(**{**base_kwargs, "expired_units": 3})
    )
    assert a_exp.action_code == "CHECK_EXPIRY_OR_DATA"
    assert "không bán" in a_exp.summary_reason_vi.lower()

    # Conflict 3: 0 sales + out of stock -> never slow-moving or discontinue!
    a_oos = evaluate_item_recommendation(
        AdvisorRuleInput(
            **{
                **base_kwargs,
                "sales_tier": "OUT_OF_STOCK_NO_SALES",
                "revenue_vnd": 0,
                "units_sold": 0,
                "distinct_orders": 0,
                "on_hand_quantity": 0,
                "sellable_quantity": 0,
                "daily_velocity": 0.0,
                "days_of_cover": None,
            }
        )
    )
    assert a_oos.action_code != "REVIEW_DISCONTINUE"
    assert "CONFLICT_STOCKOUT_MASKING_DEMAND" in a_oos.conflict_codes

    # Conflict 4: Slow seller with GOOD margin (35%) -> adjust selling, never discontinue!
    a_slow_good = evaluate_item_recommendation(
        AdvisorRuleInput(
            **{
                **base_kwargs,
                "sales_tier": "NO_SALES_IN_PERIOD",
                "revenue_vnd": 0,
                "previous_revenue_vnd": 0,
                "units_sold": 0,
                "distinct_orders": 0,
                "on_hand_quantity": 10,
                "sellable_quantity": 10,
                "reorder_level": 10,
                "period_gross_margin_pct": 35.0,
                "margin_band": "HIGH_MARGIN",
            }
        )
    )
    assert a_slow_good.action_code == "ADJUST_SELLING_OR_PRICE"
    assert "CONFLICT_SLOW_BUT_GOOD_MARGIN" in a_slow_good.conflict_codes

    # Conflict 5: Missing supplier terms -> suggested_order_qty stays None & listed in missing_inputs_vi!
    a_restock = evaluate_item_recommendation(AdvisorRuleInput(**base_kwargs))
    assert a_restock.action_code == "CONSIDER_RESTOCK"
    assert any("nhà cung cấp" in m.lower() for m in a_restock.missing_inputs_vi)

    # HTTP idempotent proposal handoff (creates DRAFT once, replays cleanly)
    client = _make_client(isolated_env["settings"])
    admin_h = {"Authorization": f"Bearer {isolated_env['tok_admin']}"}
    viewer_h = {"Authorization": f"Bearer {isolated_env['tok_viewer']}"}

    payload = {
        "product_id": "SKU-LOSS",
        "action_code": "ADJUST_SELLING_OR_PRICE",
        "location_id": isolated_env["loc_a_pub"],
        "period_days": 30,
        "note": "Kiểm tra lại giá nhập & giá bán lô này",
        "idempotency_key": "handoff-oracle-1",
    }
    assert client.post("/api/v1/advisor/actions/handoff", headers=viewer_h, json=payload).status_code == 403

    r_h1 = client.post("/api/v1/advisor/actions/handoff", headers=admin_h, json=payload)
    assert r_h1.status_code == 201, r_h1.text
    h1 = r_h1.json()
    assert h1["replayed"] is False
    assert h1["proposal_status"] == "DRAFT"

    r_h2 = client.post("/api/v1/advisor/actions/handoff", headers=admin_h, json=payload)
    assert r_h2.status_code == 201
    h2 = r_h2.json()
    assert h2["replayed"] is True
    assert h2["proposal_id"] == h1["proposal_id"]


# ==============================================================================
# ORACLE 6 & 7: Contextual AI (0 passive calls, verifier, cache invalidation, prompt injection, RBAC)
# ==============================================================================
def test_oracle_6_and_7_ai_zero_passive_verifier_cache_invalidation_and_rbac(isolated_env: dict) -> None:
    def _good_reply(_sys: str, user_prompt: str, _call_no: int) -> str:
        # Echo grounded figures straight from evidence JSON!
        return json.dumps(
            {
                "summary_vi": "Tổng doanh thu đạt 920.000 ₫ với 4 đơn hàng trong kỳ [C1].",
                "key_findings_vi": [
                    "Có 1 mặt hàng đang lỗ gộp cần rà soát ngay [C3]."
                    if '"profitability"' in user_prompt
                    else "Có 4 đơn hàng phát sinh trong phạm vi [C1]."
                ],
                "priority_actions_vi": ["Kiểm tra lô quá hạn và rà soát danh mục ưu tiên [C2]."],
                "missing_data_notes_vi": [],
                "cited_ids": ["C1", "C2"],
            },
            ensure_ascii=False,
        )

    fake = _FakeCountingProvider(_good_reply)
    client = _make_client(isolated_env["settings"], fake_provider=fake)
    admin_h = {"Authorization": f"Bearer {isolated_env['tok_admin']}"}
    bm_a_h = {"Authorization": f"Bearer {isolated_env['tok_bm_a']}"}
    viewer_h = {"Authorization": f"Bearer {isolated_env['tok_viewer']}"}

    # 1. Opening ALL 5 advisor tabs makes ZERO LLM calls!
    for ep in (
        "/api/v1/advisor/overview",
        "/api/v1/advisor/sales-trend",
        "/api/v1/advisor/inventory-expiry",
        "/api/v1/advisor/profitability",
        "/api/v1/advisor/actions",
    ):
        assert client.get(ep, headers=admin_h).status_code == 200
    assert fake.calls == 0

    # 2. Branch RBAC: Branch Manager A blocked from Branch B across endpoints!
    loc_b = isolated_env["loc_b_pub"]
    for ep in (
        f"/api/v1/advisor/overview?location_id={loc_b}",
        f"/api/v1/advisor/sales-trend?location_id={loc_b}",
        f"/api/v1/advisor/inventory-expiry?location_id={loc_b}",
        f"/api/v1/advisor/profitability?location_id={loc_b}",
        f"/api/v1/advisor/actions?location_id={loc_b}",
        f"/api/v1/advisor/export.csv?tab=sales&location_id={loc_b}",
    ):
        assert client.get(ep, headers=bm_a_h).status_code == 403

    # 3. Explicit AI call -> grounded & verified + cache hit on repeat!
    q_body = {
        "question": "Tóm tắt tình hình kỳ này và mặt hàng nào cần chú ý?",
        "active_tab": "overview",
        "period_days": 30,
    }
    r_ai1 = client.post("/api/v1/advisor/ai-explain", headers=admin_h, json=q_body)
    assert r_ai1.status_code == 200, r_ai1.text
    ai1 = r_ai1.json()
    assert fake.calls == 1
    assert ai1["cache_hit"] is False
    assert ai1["verification_status"] == "VERIFIED_GROUNDED"

    # Second identical call hits scoped cache (0 extra provider calls!)
    r_ai2 = client.post("/api/v1/advisor/ai-explain", headers=admin_h, json=q_body)
    assert r_ai2.status_code == 200
    assert r_ai2.json()["cache_hit"] is True
    assert fake.calls == 1

    # 4. Cache invalidation after adding a new inventory lot!
    from app.modules.inventory.lot_service import business_today_vn

    r_lot = client.post(
        "/api/v1/inventory/lots",
        headers=admin_h,
        json={
            "location_id": isolated_env["loc_a_pub"],
            "product_id": "SKU-LOSS",
            "lot_code": "LOT-INV-CACHE",
            "quantity": 5,
            "expiry_date": (business_today_vn() + timedelta(days=10)).isoformat(),
        },
    )
    assert r_lot.status_code == 201
    r_ai3 = client.post("/api/v1/advisor/ai-explain", headers=admin_h, json=q_body)
    assert r_ai3.status_code == 200
    assert r_ai3.json()["cache_hit"] is False
    assert r_ai3.json()["context_fingerprint"] != ai1["context_fingerprint"]
    assert fake.calls == 2

    # 5. Numeric hallucination blocked safely by verifier!
    bad_provider = _FakeCountingProvider(
        lambda _s, _u, _n: json.dumps(
            {
                "summary_vi": "Doanh thu đạt 999.888.777 ₫ vượt kế hoạch [C1].",
                "key_findings_vi": [],
                "priority_actions_vi": [],
                "missing_data_notes_vi": [],
                "cited_ids": ["C1"],
            },
            ensure_ascii=False,
        )
    )
    bad_client = _make_client(isolated_env["settings"], fake_provider=bad_provider)
    r_bad = bad_client.post(
        "/api/v1/advisor/ai-explain",
        headers=admin_h,
        json={**q_body, "question": "Báo cáo doanh thu giúp tôi", "force_refresh": True},
    )
    assert r_bad.status_code == 200
    assert r_bad.json()["verification_status"] == "NUMERIC_MISMATCH_BLOCKED"
    assert "999.888.777" not in r_bad.json()["summary_vi"]

    # 6. Viewer without assistant:use gets 403 on AI explain!
    assert client.post("/api/v1/advisor/ai-explain", headers=viewer_h, json=q_body).status_code == 403

    # 7. Overview includes inline trend_series, top_categories, top_products & AI citations point to /advisor
    r_ov = client.get("/api/v1/advisor/overview?period_days=30", headers=admin_h)
    assert r_ov.status_code == 200
    ov_body = r_ov.json()
    assert len(ov_body["trend_series"]) > 0
    assert len(ov_body["top_categories"]) > 0
    assert len(ov_body["top_products"]) > 0
    assert all(c["deep_link_href"].startswith("/advisor") for c in ai1["citations"])

    # 8. New filters: view_mode=no_sales & stock_filter=untracked_expiry & near_14d_lots_count
    r_nosales = client.get("/api/v1/advisor/sales-trend?period_days=30&view_mode=no_sales", headers=admin_h)
    assert r_nosales.status_code == 200
    assert len(r_nosales.json()["items"]) >= 1
    assert all(
        it["sales_tier"] in ("NO_SALES_IN_PERIOD", "OUT_OF_STOCK_NO_SALES")
        for it in r_nosales.json()["items"]
    )

    r_untracked = client.get("/api/v1/advisor/inventory-expiry?stock_filter=untracked_expiry", headers=admin_h)
    assert r_untracked.status_code == 200
    inv_body = r_untracked.json()
    assert inv_body["near_14d_lots_count"] >= 1  # LOT-INV-CACHE added above at +10d
    assert inv_body["near_14d_units"] >= 5
    assert all(it["untracked_stock_units"] > 0 for it in inv_body["stock_items"])

    # 9. Verifier blocks pure Vietnamese gross-profit question and flags mixed revenue+profit when has_profit_evidence=False
    from app.ai.verifier import evaluate_pre_generation_abstain

    pure_profit_restricted = evaluate_pre_generation_abstain(
        "Mặt hàng nào đang lỗ gộp và biên lãi thấp nhất?",
        has_profit_evidence=False,
    )
    assert pure_profit_restricted.should_abstain is True

    mixed_restricted = evaluate_pre_generation_abstain(
        "Mặt hàng nào doanh thu cao nhưng lãi gộp thấp?",
        has_profit_evidence=False,
    )
    assert mixed_restricted.should_abstain is False
    assert len(mixed_restricted.partial_unavailability_notes) >= 1

    abstain_allowed = evaluate_pre_generation_abstain(
        "Mặt hàng nào doanh thu cao nhưng lãi gộp thấp?",
        has_profit_evidence=True,
    )
    assert abstain_allowed.should_abstain is False
    assert len(abstain_allowed.partial_unavailability_notes) == 0


def test_advisor_ux_redesign_contracts_and_persistence(isolated_env: dict) -> None:
    """Verify UX redesign backend contracts: executive summary, view counts, non-overlapping expiry windows,
    server-persisted existing proposals across refreshes, forecasting cross-links, and RBAC cost isolation."""
    client = _make_client(isolated_env["settings"])
    admin_h = {"Authorization": f"Bearer {isolated_env['tok_admin']}"}
    viewer_h = {"Authorization": f"Bearer {isolated_env['tok_viewer']}"}
    mgr_a_h = {"Authorization": f"Bearer {isolated_env['tok_bm_a']}"}
    loc_a_pub = isolated_env["loc_a_pub"]

    # 1. Overview executive summary respects finance:view_cost (viewer sees NO margin/cost text)
    ov_admin = client.get("/api/v1/advisor/overview?period_days=30", headers=admin_h)
    assert ov_admin.status_code == 200
    assert ov_admin.json()["executive_summary_vi"]

    ov_viewer = client.get("/api/v1/advisor/overview?period_days=30", headers=viewer_h)
    assert ov_viewer.status_code == 200
    viewer_summary = ov_viewer.json()["executive_summary_vi"]
    assert viewer_summary
    assert "Biên lãi gộp" not in viewer_summary
    assert "lỗ gộp" not in viewer_summary

    # 2. Sales & Trend returns exact view_mode_counts across all 6 modes
    r_sales = client.get("/api/v1/advisor/sales-trend?period_days=30", headers=admin_h)
    assert r_sales.status_code == 200
    sales_body = r_sales.json()
    vmc = sales_body["view_mode_counts"]
    assert set(vmc.keys()) == {"all", "best_sellers", "slow_movers", "no_sales", "rising", "declining"}
    assert vmc["all"] == sales_body["total_items"]

    # 3. Inventory & Expiry exposes strictly non-overlapping expiry_windows + healthy filter + neutral label
    r_inv = client.get("/api/v1/advisor/inventory-expiry", headers=admin_h)
    assert r_inv.status_code == 200
    inv_body = r_inv.json()
    windows = inv_body["expiry_windows"]
    assert [w["window_key"] for w in windows] == [
        "EXPIRED",
        "DAYS_0_7",
        "DAYS_8_14",
        "DAYS_15_30",
        "DAYS_GT_30",
        "NO_EXPIRY",
    ]
    assert all(w["is_cumulative"] is False for w in windows)
    assert sum(w["units_count"] for w in windows) == inv_body["total_tracked_lot_units"]
    assert inv_body["total_catalog_stock_items"] >= len(inv_body["stock_items"])
    for it in inv_body["stock_items"]:
        if it["stock_risk_status"] == "HEALTHY":
            assert it["stock_risk_label_vi"] == "Bình thường"

    r_healthy = client.get("/api/v1/advisor/inventory-expiry?stock_filter=healthy", headers=admin_h)
    assert r_healthy.status_code == 200
    assert all(it["stock_risk_status"] == "HEALTHY" for it in r_healthy.json()["stock_items"])

    # 4. Profitability returns healthy_products_count and total_profit_products_count
    r_prof = client.get("/api/v1/advisor/profitability?period_days=30", headers=admin_h)
    assert r_prof.status_code == 200
    prof_body = r_prof.json()
    assert prof_body["total_profit_products_count"] >= prof_body["total_items"]
    assert prof_body["healthy_products_count"] >= 0

    # 5. Actions handoff persists as existing_proposal on subsequent fresh requests (survives refresh!)
    r_acts = client.get("/api/v1/advisor/actions?period_days=30", headers=admin_h)
    assert r_acts.status_code == 200
    acts_body = r_acts.json()
    target_act = next(
        (a for a in acts_body["items"] if a["can_handoff_proposal"]),
        None,
    )
    assert target_act is not None
    idem_key = f"{target_act['action_key']}:{acts_body['scope']['snapshot_id'][:12]}"[:78]
    r_ho = client.post(
        "/api/v1/advisor/actions/handoff",
        headers=admin_h,
        json={
            "product_id": target_act["product_id"],
            "action_code": target_act["action_code"],
            "location_id": target_act["location_id"],
            "period_days": 30,
            "idempotency_key": idem_key,
        },
    )
    assert r_ho.status_code in (200, 201), r_ho.text
    ho_body = r_ho.json()
    assert "/decisions?tab=proposals&proposal_id=" in ho_body["decisions_href"]

    # Fresh GET /actions & GET /items/{id} must return server-persisted existing_proposal!
    r_acts_after = client.get("/api/v1/advisor/actions?period_days=30", headers=admin_h)
    assert r_acts_after.status_code == 200
    matched = next(
        a for a in r_acts_after.json()["items"] if a["action_key"] == target_act["action_key"]
    )
    assert matched["existing_proposal"] is not None
    assert matched["existing_proposal"]["proposal_id"] == ho_body["proposal_id"]
    assert matched["existing_proposal"]["decisions_href"] == ho_body["decisions_href"]
    # The first tab is kept ready, yet shows the proposal at once
    first_tab = client.get("/api/v1/advisor/overview?period_days=30", headers=admin_h).json()
    shown = {a["action_key"]: a["existing_proposal"] for a in first_tab["priority_actions"]}
    assert shown[target_act["action_key"]]["proposal_id"] == ho_body["proposal_id"]

    # 6. Item Detail includes contextual forecasting cross-link with advisor_location_id when branch-filtered
    r_det = client.get(
        f"/api/v1/advisor/items/{target_act['product_id']}?period_days=30&location_id={loc_a_pub}",
        headers=mgr_a_h,
    )
    assert r_det.status_code == 200
    det_body = r_det.json()
    assert "forecasting" in det_body["cross_links"]
    assert f"product_id={target_act['product_id']}" in det_body["cross_links"]["forecasting"]
    assert f"advisor_location_id={loc_a_pub}" in det_body["cross_links"]["forecasting"]

    # 7. Regression check: active SupplierProductTerm uses moq_purchase_units * unit_conversion_factor (never missing min_order_qty)
    ns = isolated_env["settings"].sales_default_namespace
    with session_scope(isolated_env["settings"]) as s:
        p_best = s.scalar(
            select(Product).where(Product.source_namespace == ns, Product.external_product_id == "SKU-BEST")
        )
        assert p_best is not None
        sup = Supplier(
            public_id="SUP-REG-01",
            source_namespace=ns,
            supplier_code="NCC-REG-01",
            supplier_name="NCC Kiểm thử MOQ",
            status="ACTIVE",
        )
        s.add(sup)
        s.flush()
        s.add(
            SupplierProductTerm(
                public_id="SPT-REG-01",
                source_namespace=ns,
                supplier_id=sup.id,
                product_id=p_best.id,
                purchase_unit="thùng",
                base_stock_unit="chai",
                unit_conversion_factor=6,
                contract_unit_price=Decimal("40000"),
                lead_time_days=45,
                moq_purchase_units=2,
                order_multiple_purchase_units=2,
                is_preferred=True,
                is_active=True,
            )
        )
    r_ov_term = client.get("/api/v1/advisor/overview?period_days=30", headers=admin_h)
    assert r_ov_term.status_code == 200, r_ov_term.text
    r_inv_term = client.get("/api/v1/advisor/inventory-expiry?period_days=30", headers=admin_h)
    assert r_inv_term.status_code == 200, r_inv_term.text
    sku_best_row = next(
        (it for it in r_inv_term.json()["stock_items"] if it["product_id"] == "SKU-BEST"),
        None,
    )
    assert sku_best_row is not None
    if sku_best_row["suggested_order_qty"] is not None:
        assert sku_best_row["suggested_order_qty"] >= 12
        assert sku_best_row["suggested_order_qty"] % 12 == 0


