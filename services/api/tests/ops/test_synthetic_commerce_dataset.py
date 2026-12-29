from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import secrets

from sqlalchemy import func, select

from app.ai.tools import (
    AllowlistedToolExecutor,
    ToolExecutionBundle,
)
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.customer_admin_service import (
    get_admin_customer_analytics,
    list_admin_customers,
)
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceOrder,
    CommerceProductProfile,
    CommerceStoreConfig,
    StorefrontCustomerAccount,
)
from app.modules.customers.models import CustomerOrderLink, CustomerProfile
from app.modules.customers.service import get_customer_overview_summary
from app.modules.inventory.models import StockBalance
from app.modules.marketing.models import (
    MarketingCampaign,
    MarketingCampaignTarget,
    MarketingOrderAttribution,
)
from app.modules.ops.synthetic_commerce_dataset import (
    VIETNAM_TZ,
    GeneratorConfig,
    apply_synthetic_dataset,
    build_synthetic_dataset_plan,
    reconcile_synthetic_dataset,
    rollback_synthetic_dataset,
    validate_dataset_plan,
)
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import SalesOrder
from tests.commerce.conftest import CommerceTestEnv, commerce_env  # noqa: F401  # the fixture is used by name


def _seed_multi_branch_catalog_fixture(env: CommerceTestEnv) -> dict[str, int | str]:
    """Seed 3 Hanoi branches, 36 published SKUs (single + multipack across 12 categories), 1 active promo, and 1 pre-existing account."""
    now = datetime.now(timezone.utc)
    ns = env.settings.sales_default_namespace
    end_d = datetime.now(VIETNAM_TZ).date() - timedelta(days=1)
    promo_start = end_d - timedelta(days=1)

    with session_scope(env.settings) as session:
        # Grab existing store & add 2 more active Hanoi stores with real coords
        existing_stores = list(
            session.scalars(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.location_type == "STORE",
                    OrgLocation.status == "ACTIVE",
                )
            ).all()
        )
        first_store = existing_stores[0]
        first_store.location_code = "HN01"
        first_store.location_name = "Cơ sở Phố Xốm"
        first_store.latitude = Decimal("20.9471435")
        first_store.longitude = Decimal("105.7585877")
        first_store.geo_verification_status = "VERIFIED"

        store2 = OrgLocation(
            public_id=f"loc_{secrets.token_hex(8)}",
            source_namespace=ns,
            location_code="HN02",
            location_name="Cơ sở Trần Duy Hưng",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
            address="120 Trần Duy Hưng, Cầu Giấy, Hà Nội",
            latitude=Decimal("21.0142044"),
            longitude=Decimal("105.8041532"),
            geo_verification_status="VERIFIED",
            created_at=now,
            updated_at=now,
        )
        store3 = OrgLocation(
            public_id=f"loc_{secrets.token_hex(8)}",
            source_namespace=ns,
            location_code="HN04",
            location_name="Cơ sở Cầu Giấy",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
            address="210 Cầu Giấy, Cầu Giấy, Hà Nội",
            latitude=Decimal("21.0311079"),
            longitude=Decimal("105.8001931"),
            geo_verification_status="VERIFIED",
            created_at=now,
            updated_at=now,
        )
        session.add_all([store2, store3])
        session.flush()
        all_stores = [first_store, store2, store3]

        for st in all_stores:
            cfg = session.scalar(
                select(CommerceStoreConfig).where(
                    CommerceStoreConfig.source_namespace == ns,
                    CommerceStoreConfig.location_id == st.id,
                )
            )
            if cfg is None:
                session.add(
                    CommerceStoreConfig(
                        source_namespace=ns,
                        location_id=st.id,
                        is_online_enabled=True,
                        accepting_new_orders=True,
                        pickup_enabled=True,
                        delivery_enabled=True,
                        open_time_hhmm="07:30",
                        close_time_hhmm="21:30",
                        order_cutoff_hhmm="20:30",
                        prep_time_minutes=30,
                        pickup_hold_hours=48,
                        max_daily_online_orders=500,
                        base_shipping_fee_vnd=Decimal("0"),
                        service_radius_km=Decimal("25.00"),
                        delivery_districts_json="[]",
                        created_at=now,
                        updated_at=now,
                    )
                )
            else:
                cfg.delivery_enabled = True
                cfg.is_online_enabled = True

        # Create 12 categories x 3 SKUs (2 single + 1 multipack) = 36 SKUs
        cat_names = [
            "Gạo và ngũ cốc đóng gói",
            "Sữa và sản phẩm sữa",
            "Sữa chua, Phô mai & Bánh tươi",
            "Bánh kẹo",
            "Đồ uống",
            "Bia & Đồ uống tiệc",
            "Gia vị",
            "Xốt nấu ăn & Gia vị lẩu",
            "Mì và thực phẩm ăn liền",
            "Vệ sinh gia đình",
            "Chăm sóc cá nhân",
            "Đồ hộp",
        ]
        cats: dict[str, ProductCategory] = {}
        for cn in cat_names:
            c_row = session.scalar(
                select(ProductCategory).where(
                    ProductCategory.source_namespace == ns,
                    ProductCategory.name == cn,
                )
            )
            if c_row is None:
                c_row = ProductCategory(
                    public_id=f"cat_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    name=cn,
                    normalized_name=cn.lower(),
                    is_active=True,
                    created_at=now,
                    updated_at=now,
                )
                session.add(c_row)
                session.flush()
            cats[cn] = c_row

        sku_counter = 0
        for c_idx, cn in enumerate(cat_names, start=1):
            for k in range(3):
                sku_counter += 1
                is_mp = k == 2
                sku = f"SYN-TST-{c_idx:02d}-{k+1}" + ("-V01" if is_mp else "")
                unit = "lốc" if is_mp else "hộp"
                pack_spec = "Lốc 6 hộp" if is_mp else "Hộp 500ml"
                sell = Decimal(180000 + c_idx * 15000) if is_mp else Decimal(22000 + c_idx * 3500 + k * 4000)
                cost = (sell * Decimal("0.72")).quantize(Decimal("1"))
                p = Product(
                    public_id=f"prd_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    external_product_id=sku,
                    product_name=f"Sản phẩm {cn} #{k+1}" + (" (Lốc 6)" if is_mp else ""),
                    category_id=cats[cn].id,
                    selling_price=sell,
                    cost_price=cost,
                    currency="VND",
                    reorder_point=10,
                    status="ACTIVE",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    unit=unit,
                    pack_spec=pack_spec,
                    created_at=now,
                    updated_at=now,
                )
                session.add(p)
                session.flush()
                session.add(
                    CommerceProductProfile(
                        source_namespace=ns,
                        product_id=p.id,
                        slug=f"sp-syn-{sku_counter}-{secrets.token_hex(3)}",
                        is_published_online=True,
                        is_featured=(k == 0),
                        allow_preorder=False,
                        tax_rate_pct=Decimal("0.00"),
                        min_order_qty=1,
                        max_order_qty=50,
                        qty_step=1,
                        display_order=sku_counter,
                        created_at=now,
                        updated_at=now,
                    )
                )
                for st in all_stores:
                    session.add(
                        CommerceBranchListing(
                            source_namespace=ns,
                            location_id=st.id,
                            product_id=p.id,
                            is_listed=True,
                            created_at=now,
                            updated_at=now,
                        )
                    )
                    session.add(
                        StockBalance(
                            source_namespace=ns,
                            location_id=st.id,
                            product_id=p.id,
                            opening_quantity=500,
                            posted_movements_net=0,
                            on_hand_quantity=500,
                            reserved_quantity=0,
                            inbound_in_transit_quantity=0,
                            outbound_in_transit_quantity=0,
                            updated_at=now,
                        )
                    )

        # Seed 1 active campaign effective ONLY on last 2 days (promo_start..end_d) -> must NOT apply earlier!
        camp = MarketingCampaign(
            public_id=f"camp_{secrets.token_hex(8)}",
            source_namespace=ns,
            campaign_code="SALE-GAO-10-TEST",
            campaign_name="Sale Gạo Test -10%",
            campaign_type="PERCENT_DISCOUNT",
            status="ACTIVE",
            start_date=promo_start,
            end_date=end_d + timedelta(days=3),
            currency="VND",
            discount_value=Decimal("10.00"),
            min_order_subtotal_vnd=Decimal("0"),
            conflict_policy="BEST_DISCOUNT_WINS",
            priority_rank=10,
            max_stack_discount_pct=Decimal("50.00"),
            redeemed_orders_count=0,
            fixed_campaign_cost_vnd=Decimal("0"),
            variable_cost_per_order_vnd=Decimal("0"),
            location_scope_mode="ALL_LOCATIONS",
            target_scope_mode="CATEGORY",
            exposure_channel="ONLINE_STOREFRONT",
            delivery_execution_mode="NO_AUTO_CUSTOMER_DELIVERY",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_at=now,
            updated_at=now,
        )
        session.add(camp)
        session.flush()
        session.add(
            MarketingCampaignTarget(
                public_id=f"ctgt_{secrets.token_hex(8)}",
                campaign_id=camp.id,
                target_type="CATEGORY",
                category_name="Gạo và ngũ cốc đóng gói",
                created_at=now,
            )
        )

        # Pre-existing real account that MUST stay 100% untouched by apply & rollback
        pre_cust = StorefrontCustomerAccount(
            public_id=f"scus_{secrets.token_hex(8)}",
            source_namespace=ns,
            email_normalized="existing.owner@example.com",
            phone_normalized=None,
            full_name="Tài khoản gốc",
            password_hash="argon2-placeholder",
            status="ACTIVE",
            created_at=now - timedelta(days=200),
            updated_at=now - timedelta(days=200),
        )
        session.add(pre_cust)
        session.flush()
        pre_cust_id = int(pre_cust.id)
        store2_pub = store2.public_id
        store1_pub = first_store.public_id
        store1_id = int(first_store.id)
        session.commit()

    return {
        "pre_cust_id": pre_cust_id,
        "store1_id": store1_id,
        "store1_pub": store1_pub,
        "store2_pub": store2_pub,
        "promo_start": promo_start.isoformat(),
    }


def _make_admin_principal(env: CommerceTestEnv, *, role: str = "admin", uid: int = 1) -> AuthUserPublic:
    perms = [
        "analytics:view",
        "customers:view",
        "customers:view_pii",
        "marketing:view",
        "recommender:view",
        "forecasting:view",
        "data_quality:view",
        "org:view",
        "website_admin:manage_chain",
        "assistant:use",
        "reports:view",
        "finance:view_cost",
    ] if role == "admin" else [
        "analytics:view",
        "customers:view",
        "org:view",
        "assistant:use",
    ]
    return AuthUserPublic(
        id=uid,
        username=f"test_{role}_{uid}",
        display_name=f"Test {role}",
        role=role,  # type: ignore[arg-type]
        is_admin=(role == "admin"),
        is_active=True,
        must_change_password=False,
        permissions=perms,
    )


def test_synthetic_dataset_full_4500_plan_and_isolated_apply_reconcile_ai_rbac_rollback(
    commerce_env: CommerceTestEnv,
    tmp_path: Path,
) -> None:
    fx = _seed_multi_branch_catalog_fixture(commerce_env)
    ns = commerce_env.settings.sales_default_namespace
    end_d = datetime.now(VIETNAM_TZ).date() - timedelta(days=1)

    # 1. Verify full-scale 150 customers x 4,500 orders x 180 days plan passes all validation & behavioral checks
    full_cfg = GeneratorConfig(
        source_namespace=ns,
        dataset_code="THESIS150_4500_DRY",
        run_id="dry_4500_v1",
        customer_count=150,
        order_count=4500,
        window_days=180,
        end_date=end_d,
        seed=20261219,
    )
    with session_scope(commerce_env.settings) as session:
        full_plan = build_synthetic_dataset_plan(session, config=full_cfg)
    assert validate_dataset_plan(full_plan) == []
    assert full_plan.summary["customers_count"] == 150
    assert full_plan.summary["orders_count"] == 4500
    assert full_plan.summary["window_days"] == 180
    assert full_plan.summary["distinct_order_days"] == 180
    assert full_plan.summary["distinct_top_spender_vs_top_orders"] is True
    assert full_plan.summary["one_time_customers_count"] >= 10
    assert full_plan.summary["repeat_customers_count"] >= 100
    assert full_plan.summary["promo_discounted_orders_count"] > 0
    # Verify NO campaign applied strictly before promo_start
    promo_start_d = date.fromisoformat(str(fx["promo_start"]))
    for o in full_plan.orders:
        if o.order_date < promo_start_d:
            assert all(l.promo_discount_vnd == Decimal("0") for l in o.lines)

    # 2. Capture live stock sum BEFORE apply (must remain 100% invariant!)
    with session_scope(commerce_env.settings) as session:
        stock_before = int(
            session.scalar(
                select(func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
                    StockBalance.source_namespace == ns
                )
            )
            or 0
        )

    # 3. Apply 150 customers x 450 orders in small 120-order batches with checkpoint, manifest & Gold publish
    ckpt_path = tmp_path / "ckpt.json"
    manifest_path = tmp_path / "manifest.json"
    run_cfg = GeneratorConfig(
        source_namespace=ns,
        dataset_code="THESIS150_ITEST",
        run_id="itest_run_1",
        customer_count=150,
        order_count=450,
        window_days=90,
        end_date=end_d,
        seed=20261219,
        batch_size=120,
        checkpoint_path=ckpt_path,
        manifest_path=manifest_path,
    )
    with session_scope(commerce_env.settings) as session:
        plan = build_synthetic_dataset_plan(session, config=run_cfg)
    assert validate_dataset_plan(plan) == []

    stats1 = apply_synthetic_dataset(commerce_env.settings, plan=plan, publish_gold=True)
    assert stats1["customers_inserted"] == 150
    assert stats1["orders_inserted"] == 450
    assert stats1["sales_orders_inserted"] == 450
    assert stats1["customer_links_inserted"] == 450
    assert stats1["batches_committed"] == 4
    assert stats1["gold_published"] is True
    assert stats1["gold_snapshot_id"] is not None
    assert ckpt_path.is_file()
    assert manifest_path.is_file()
    manifest_json = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest_json["data_classification"] == "DEMO_SYNTHETIC_DATA"
    assert manifest_json["seed"] == 20261219

    # 4. Idempotency check: re-running inserts ZERO duplicates
    stats2 = apply_synthetic_dataset(commerce_env.settings, plan=plan, publish_gold=False)
    assert stats2["customers_inserted"] == 0
    assert stats2["customers_skipped_existing"] == 150
    assert stats2["orders_inserted"] == 0
    assert stats2["orders_skipped_existing"] == 450
    assert stats2["sales_orders_inserted"] == 0
    assert stats2["customer_links_inserted"] == 0
    assert stats2["marketing_attributions_inserted"] == 0

    # 5. Strict reconciliation & stock invariance & Gold Parquet parity
    with session_scope(commerce_env.settings) as session:
        rec = reconcile_synthetic_dataset(
            session,
            source_namespace=ns,
            dataset_code="THESIS150_ITEST",
            expected_customers=150,
            expected_orders=450,
        )
        assert rec["ok"] is True, f"Reconciliation failed: {rec['checks']}"
        assert rec["checks"]["zero_fake_vnpay_or_bank_transfer_rows"] is True
        assert rec["checks"]["strict_synthetic_classification"] is True

        stock_after = int(
            session.scalar(
                select(func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
                    StockBalance.source_namespace == ns
                )
            )
            or 0
        )
        assert stock_after == stock_before

        # Check Gold Parquet daily_revenue total == PG sales_orders total_revenue
        import duckdb

        paths = PipelinePaths.from_settings(commerce_env.settings)
        active_gold = load_active_gold_snapshot(paths)
        assert active_gold is not None
        gold_rev = int(
            duckdb.execute(
                f"SELECT COALESCE(SUM(revenue), 0) FROM read_parquet('{active_gold.daily_parquet.as_posix()}')"
            ).fetchone()[0]
        )
        assert gold_rev == int(rec["sales_orders"]["rev_sum"])

        # 6. Verify Retail Customer RFM Overview + Website Admin Customer Analytics + Branch RBAC
        admin_user = _make_admin_principal(commerce_env, role="admin")
        rfm_ov = get_customer_overview_summary(
            session,
            settings=commerce_env.settings,
            current_user=admin_user,
            window_days=180,
            as_of_date=end_d,
        )
        assert rfm_ov.coverage.identified_orders_in_window == 450
        assert rfm_ov.coverage.anonymous_orders_in_window == 0
        assert rfm_ov.coverage.active_identified_customers_in_window == 150
        assert rfm_ov.coverage.returning_customer_rate_pct and rfm_ov.coverage.returning_customer_rate_pct > 50.0

        adm_analytics = get_admin_customer_analytics(
            session,
            settings=commerce_env.settings,
            current_user=admin_user,
            days=180,
        )
        assert adm_analytics["kpis"]["total_valid_orders"] == 450
        assert adm_analytics["kpis"]["total_revenue_vnd"] == int(rec["commerce_orders"]["paid_amount_vnd"])
        assert len(adm_analytics["rankings"]["top_spenders"]) == 10
        assert len(adm_analytics["rankings"]["top_order_count"]) == 10

        # Branch manager RBAC check: manager scoped strictly to HN01 cannot read HN02
        mgr_db = AuthUser(
            username=f"mgr_hn01_{secrets.token_hex(3)}",
            display_name="Quản lý HN01",
            role="branch_manager",
            is_admin=False,
            password_hash="argon2-placeholder",
            is_active=True,
            must_change_password=False,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )
        session.add(mgr_db)
        session.flush()
        session.add(
            UserLocationMembership(
                user_id=mgr_db.id,
                location_id=int(fx["store1_id"]),
                source_namespace=ns,
                is_active=True,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
        session.flush()
        mgr_principal = AuthUserPublic(
            id=int(mgr_db.id),
            username=mgr_db.username,
            display_name=mgr_db.display_name,
            role="branch_manager",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="SCOPED",
            permissions=["analytics:view", "customers:view", "org:view"],
        )
        scoped_list = list_admin_customers(
            session,
            settings=commerce_env.settings,
            current_user=mgr_principal,
            page=1,
            page_size=25,
        )
        assert scoped_list["pii_masked"] is True
        try:
            get_admin_customer_analytics(
                session,
                settings=commerce_env.settings,
                current_user=mgr_principal,
                days=180,
                location_id=str(fx["store2_pub"]),
            )
            raise AssertionError("Branch manager should be blocked from viewing unassigned branch HN02")
        except Exception as exc:
            assert getattr(exc, "status_code", None) == 403
        session.rollback()

    # 7. Verify AI Assistant tools emit top/slow SKUs & anonymized top customers with zero PII
    executor = AllowlistedToolExecutor(
        settings=commerce_env.settings,
        current_user=_make_admin_principal(commerce_env, role="admin"),
    )
    bundle = ToolExecutionBundle()
    audit_deep = executor.execute_call(
        bundle,
        tool_name="query_deep_analytics_breakdown",
        raw_arguments={"focus_dimension": "products", "grain": "day", "compare_mode": "previous_period"},
    )
    assert audit_deep.status == "SUCCEEDED"
    deep_payload = [p for p in bundle.facts_payloads if p.get("tool") == "query_deep_analytics_breakdown"][0]
    assert len(deep_payload["top_products_by_units"]) == 3
    assert len(deep_payload["slow_moving_products"]) == 3

    audit_cust = executor.execute_call(
        bundle,
        tool_name="query_customer_segments_overview",
        raw_arguments={"window_days": 180, "as_of_date": end_d.isoformat()},
    )
    assert audit_cust.status == "SUCCEEDED"
    cust_payload = [p for p in bundle.facts_payloads if p.get("tool") == "query_customer_segments_overview"][0]
    assert cust_payload["pii_included"] is False
    assert cust_payload["data_classification"] == "DEMO_SYNTHETIC_DATA"
    assert len(cust_payload["top_customers_by_spend_anonymized"]) == 3
    assert len(cust_payload["top_customers_by_orders_anonymized"]) == 3
    assert "@example.test" not in json.dumps(cust_payload, ensure_ascii=False)

    audit_mkt = executor.execute_call(
        bundle,
        tool_name="query_marketing_campaigns_overview",
        raw_arguments={"as_of_date": end_d.isoformat()},
    )
    assert audit_mkt.status == "SUCCEEDED"

    # 8. Rollback removes ONLY synthetic dataset rows & preserves pre-existing account and live stock!
    rb = rollback_synthetic_dataset(
        commerce_env.settings,
        source_namespace=ns,
        dataset_code="THESIS150_ITEST",
    )
    assert rb["commerce_orders_deleted"] == 450
    assert rb["sales_orders_deleted"] == 450
    assert rb["storefront_customers_deleted"] == 150
    assert rb["customer_profiles_deleted"] == 150

    with session_scope(commerce_env.settings) as session:
        assert session.get(StorefrontCustomerAccount, int(fx["pre_cust_id"])) is not None
        assert (
            session.scalar(
                select(func.count(CommerceOrder.id)).where(CommerceOrder.source_namespace == ns)
            )
            == 0
        )
        assert (
            session.scalar(
                select(func.count(SalesOrder.id)).where(SalesOrder.source_namespace == ns)
            )
            == 0
        )
        assert (
            session.scalar(
                select(func.count(CustomerOrderLink.id)).where(CustomerOrderLink.source_namespace == ns)
            )
            == 0
        )
        stock_final = int(
            session.scalar(
                select(func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
                    StockBalance.source_namespace == ns
                )
            )
            or 0
        )
        assert stock_final == stock_before
