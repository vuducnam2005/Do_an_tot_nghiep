"""End-to-end PostgreSQL & unit test suite for RECOMMEND-63 (Market Basket Rules, Cross/Up-Sell, Consent-Gated Personalization & Temporal Top-K Evaluation)."""

from __future__ import annotations

import csv as csv_mod
from datetime import date
from decimal import Decimal
import hashlib
from pathlib import Path
import sys

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, func, inspect, pool, select, text

REPO_ROOT = Path(__file__).resolve().parents[4]
SCRIPTS_DATASETS_DIR = REPO_ROOT / "scripts" / "datasets"
if str(SCRIPTS_DATASETS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DATASETS_DIR))

from app.ai.tools import AllowlistedToolExecutor, ToolExecutionBundle  # noqa: E402
from app.core.config import Settings, get_settings  # noqa: E402
from app.data_pipeline.aggregation.gold import build_and_publish_gold  # noqa: E402
from app.data_pipeline.config import PipelinePaths  # noqa: E402
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze  # noqa: E402
from app.data_pipeline.transformation.silver import transform_bronze_to_silver  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.main import app  # noqa: E402
from app.modules.auth.dependencies import get_current_user  # noqa: E402
from app.modules.auth.models import AuthUser  # noqa: E402
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole  # noqa: E402
from app.modules.auth.service import hash_password  # noqa: E402
from app.modules.customers.models import (  # noqa: E402
    CustomerOrderLink,
    CustomerPiiIdentity,
    CustomerProfile,
)
from app.modules.inventory.models import StockBalance, StockCutoverRun  # noqa: E402
from app.modules.marketing.models import MarketingCampaign  # noqa: E402
from app.modules.organization.models import (  # noqa: E402
    OrgChannelLocationMapping,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.models import InventoryItem, Product, ProductCategory  # noqa: E402
from app.modules.sales.models import (  # noqa: E402
    OperationalSaleOrder,
    SalesImportBatch,
    SalesOrder,
    SalesOrderItem,
)
from generate_recommender_research_pack import generate_recommender_pack  # noqa: E402
from tests.sales.test_sales_postgres_integration import (  # noqa: E402
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)


def _make_pub_user(
    uid: int,
    username: str,
    role: UserRole,
    access_mode: str = "ALL_LOCATIONS",
) -> AuthUserPublic:
    return AuthUserPublic(
        id=uid,
        username=username,
        display_name=username.replace("_", " ").title(),
        role=role,
        is_admin=(role == "admin"),
        is_active=True,
        must_change_password=False,
        location_access_mode=access_mode,  # type: ignore[arg-type]
        permissions=list(ROLE_PERMISSIONS[role]),
    )


def test_recommender_research_pack_seed42_determinism_and_namespace_guards(tmp_path: Path) -> None:
    dir_a = tmp_path / "pack_a"
    dir_b = tmp_path / "pack_b"
    m1 = generate_recommender_pack(dir_a, seed=42, source_namespace="research_rec_pack_1")
    m2 = generate_recommender_pack(dir_b, seed=42, source_namespace="research_rec_pack_1")

    assert m1["files"] == m2["files"]
    assert m1["data_classification"] == "DEMO_SYNTHETIC_DATA"
    assert m1["is_demo"] is True
    assert m1["execution_mode"] == "SUGGESTION_ONLY_NO_AUTO_TRANSACTION"
    assert m1["is_causal_lift"] is False
    assert m1["online_ctr_status"] == "NOT_TRACKED_NO_STOREFRONT_TELEMETRY"
    assert m1["identified_orders_count"] > 20
    assert m1["anonymous_orders_count"] > 20

    with pytest.raises(FileExistsError):
        generate_recommender_pack(dir_a, seed=42, source_namespace="research_rec_pack_1")

    for protected_ns in ("student_retail_v2_1", "default_retail"):
        with pytest.raises(ValueError):
            generate_recommender_pack(tmp_path / f"bad_{protected_ns}", seed=42, source_namespace=protected_ns)


@pytest.mark.postgres_integration
def test_alembic_0033_upgrade_downgrade_roundtrip(sales_pg_env: SalesPgTestContext) -> None:
    eng = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    expected_tables = {
        "recommender_policies",
        "recommender_merchandising_rules",
        "recommender_feedback_events",
        "recommender_eval_runs",
    }
    try:
        with eng.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            command.upgrade(cfg, "head")
            conn.commit()
            tables_up = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_up)

            command.downgrade(cfg, "20261126_0032")
            conn.commit()
            tables_down = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.isdisjoint(tables_down)
            # Older tables stay intact at 0032; counted, because the models name columns added after it
            for table in (MarketingCampaign.__table__, OperationalSaleOrder.__table__):
                assert conn.execute(select(func.count()).select_from(table)).scalar_one() == 0

            command.upgrade(cfg, "head")
            conn.commit()
            tables_reup = set(inspect(conn).get_table_names(schema=sales_pg_env.schema_name))
            assert expected_tables.issubset(tables_reup)
    finally:
        eng.dispose()


def _seed_rec63_fixture(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> tuple[Settings, dict[str, AuthUserPublic], dict[str, str]]:
    ns = "rec63_test_ns"
    eng = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with eng.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )
            command.upgrade(cfg, "head")
            conn.commit()
    finally:
        eng.dispose()

    pack_dir = tmp_path / "pack"
    generate_recommender_pack(pack_dir, seed=42, source_namespace=ns, days=60, customers_count=16)

    lh_dir = tmp_path / "lakehouse"
    meta_dir = tmp_path / "meta"
    qual_dir = tmp_path / "qual"
    models_dir = tmp_path / "models"
    for d in (lh_dir, meta_dir, qual_dir, models_dir):
        d.mkdir(parents=True, exist_ok=True)

    settings = Settings(
        database_url=sales_pg_env.scoped_dsn,
        sales_default_namespace=ns,
        lakehouse_dir=lh_dir,
        metadata_dir=meta_dir,
        quality_dir=qual_dir,
        forecast_models_dir=models_dir,
        sales_worker_enabled=False,
        platform_job_worker_enabled=False,
    )

    # Publish Gold snapshot so DS-06 /api/v1/recommendations/overview also works in the same namespace
    paths = PipelinePaths.from_settings(settings)
    bronze = ingest_csv_to_bronze(
        source_path=pack_dir / "sales_orders.csv",
        paths=paths,
        force_new_batch=True,
    )
    silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.05)
    build_and_publish_gold(
        bronze=bronze,
        silver=silver,
        paths=paths,
        source_namespace=ns,
        snapshot_id="snap_rec63_v1",
    )

    loc_q1_pub = "loc_rec63_q1_0001"
    loc_q7_pub = "loc_rec63_q7_0002"

    with session_scope(settings) as session:
        u_admin = AuthUser(
            username="admin_rec63",
            display_name="Quản trị Gợi ý",
            password_hash=hash_password("AdminPass#2026!"),
            role="admin",
            is_admin=True,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_mgr_q1 = AuthUser(
            username="mgr_q1_rec63",
            display_name="Quản lý Quận 1",
            password_hash=hash_password("ManagerPass#2026!"),
            role="manager",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="SCOPED",
        )
        u_analyst = AuthUser(
            username="analyst_rec63",
            display_name="Chuyên viên Phân tích",
            password_hash=hash_password("AnalystPass#2026!"),
            role="analyst",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        u_viewer = AuthUser(
            username="viewer_rec63",
            display_name="Người xem",
            password_hash=hash_password("ViewerPass#2026!"),
            role="viewer",
            is_admin=False,
            is_active=True,
            must_change_password=False,
            location_access_mode="ALL_LOCATIONS",
        )
        session.add_all([u_admin, u_mgr_q1, u_analyst, u_viewer])
        session.flush()

        loc_q1 = OrgLocation(
            public_id=loc_q1_pub,
            source_namespace=ns,
            location_code="CN-Q1",
            location_name="Cửa hàng Quận 1",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        loc_q7 = OrgLocation(
            public_id=loc_q7_pub,
            source_namespace=ns,
            location_code="CN-Q7",
            location_name="Cửa hàng Quận 7",
            location_type="STORE",
            status="ACTIVE",
            is_system_unknown=False,
        )
        session.add_all([loc_q1, loc_q7])
        session.flush()

        session.add(
            UserLocationMembership(
                user_id=u_mgr_q1.id,
                location_id=loc_q1.id,
                source_namespace=ns,
            )
        )
        session.add_all(
            [
                OrgChannelLocationMapping(
                    public_id="map_rec63_q1",
                    source_namespace=ns,
                    legacy_channel="CH_QUAN_1",
                    location_id=loc_q1.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL",
                ),
                OrgChannelLocationMapping(
                    public_id="map_rec63_q7",
                    source_namespace=ns,
                    legacy_channel="CH_QUAN_7",
                    location_id=loc_q7.id,
                    mapping_status="VERIFIED",
                    confidence_basis="MANUAL",
                ),
            ]
        )

        # Create catalog categories & products (+ 1 brand-new cold-start product REC-NEW-99)
        cat_by_name: dict[str, ProductCategory] = {}
        with (pack_dir / "catalog_products.csv").open("r", encoding="utf-8") as fh:
            cat_rows_csv = list(csv_mod.DictReader(fh))
        cat_rows_csv.append(
            {
                "product_id": "REC-NEW-99",
                "product_name": "Trà thảo mộc mới ra mắt",
                "category": "Đồ uống",
                "unit": "Hộp",
                "selling_price_vnd": "99000",
            }
        )

        for idx, cr in enumerate(cat_rows_csv, start=1):
            cname = cr["category"]
            if cname not in cat_by_name:
                cat_obj = ProductCategory(
                    public_id=f"cat_rec63_{len(cat_by_name) + 1:02d}",
                    source_namespace=ns,
                    name=cname,
                    normalized_name=cname.lower(),
                )
                session.add(cat_obj)
                session.flush()
                cat_by_name[cname] = cat_obj

        created_prods: list[Product] = []
        for idx, cr in enumerate(cat_rows_csv, start=1):
            p_obj = Product(
                public_id=f"prd_rec63_{idx:04d}",
                source_namespace=ns,
                external_product_id=cr["product_id"],
                product_name=cr["product_name"],
                category_id=cat_by_name[cr["category"]].id,
                unit=cr["unit"],
                purchase_unit="Thùng",
                unit_conversion_factor=Decimal("1"),
                selling_price=Decimal(cr["selling_price_vnd"]),
                cost_price=Decimal("50000"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            session.add(p_obj)
            created_prods.append(p_obj)
        session.flush()

        # Stock cutover: make REC-CF-04 out of stock at Q1 & Q7 when testing out-of-stock filter!
        session.add(
            StockCutoverRun(
                public_id="scut_rec63_0001",
                source_namespace=ns,
                cutover_code="CUT-REC63-01",
                status="APPLIED",
                reconcile_status="RECONCILED_OK",
                snapshot_date=date(2025, 12, 31),
                locations_count=2,
                products_count=len(created_prods),
                total_snapshot_qty=len(created_prods) * 200,
                total_inventory_item_qty=len(created_prods) * 200,
            )
        )
        for p_obj in created_prods:
            qty_each = 0 if p_obj.external_product_id == "REC-HD-02" else 100
            session.add(
                InventoryItem(
                    product_id=p_obj.id,
                    source_namespace=ns,
                    on_hand_quantity=qty_each * 2,
                )
            )
            for l_obj in (loc_q1, loc_q7):
                session.add(
                    StockBalance(
                        source_namespace=ns,
                        location_id=l_obj.id,
                        product_id=p_obj.id,
                        opening_quantity=qty_each,
                        posted_movements_net=0,
                        on_hand_quantity=qty_each,
                        reserved_quantity=0,
                        inbound_in_transit_quantity=0,
                        outbound_in_transit_quantity=0,
                        pending_po_inbound_quantity=0,
                        verified_costed_quantity=qty_each,
                        verified_cost_pool_amount=Decimal(qty_each) * Decimal("50000"),
                        latest_verified_unit_cost=Decimal("50000") if qty_each > 0 else None,
                    )
                )

        # Active campaign on Đồ uống to verify campaign badge awareness
        session.add(
            MarketingCampaign(
                public_id="mcmp_rec63_0001",
                source_namespace=ns,
                campaign_code="KM-DOUONG-10",
                campaign_name="Ưu đãi đồ uống 10%",
                campaign_type="PERCENT_DISCOUNT",
                status="ACTIVE",
                start_date=date(2026, 1, 1),
                end_date=date(2026, 3, 31),
                discount_value=Decimal("10"),
                conflict_policy="BEST_DISCOUNT_WINS",
                location_scope_mode="ALL_LOCATIONS",
                target_scope_mode="ALL_CATALOG",
            )
        )

        # Commit sales_orders.csv
        raw_sales = (pack_dir / "sales_orders.csv").read_bytes()
        imp_batch = SalesImportBatch(
            public_id=f"imp_{hashlib.sha256(raw_sales).hexdigest()[:18]}",
            source_namespace=ns,
            source_profile="standard_retail_vnd",
            data_classification="DEMO_SYNTHETIC_DATA",
            currency="VND",
            original_filename="sales_orders.csv",
            file_checksum_sha256=hashlib.sha256(raw_sales).hexdigest(),
            file_size_bytes=len(raw_sales),
            raw_artifact_relpath="rec63/sales_orders.csv",
            import_status="COMMITTED",
            publish_status="PUBLISHED",
            created_by_user_id=u_admin.id,
        )
        session.add(imp_batch)
        session.flush()

        grouped_orders: dict[str, list[dict[str, str]]] = {}
        with (pack_dir / "sales_orders.csv").open("r", encoding="utf-8") as fh:
            for r in csv_mod.DictReader(fh):
                grouped_orders.setdefault(r["order_id"], []).append(r)

        so_id_by_ext: dict[str, tuple[int, str]] = {}
        for ext_oid, lines in grouped_orders.items():
            f0 = lines[0]
            tot_q = sum(int(x["quantity"]) for x in lines)
            tot_rev = sum(Decimal(x["line_revenue"]) for x in lines)
            so_obj = SalesOrder(
                public_id=f"ord_{hashlib.sha256(f'{ns}:{ext_oid}'.encode()).hexdigest()[:18]}",
                source_namespace=ns,
                external_order_id=ext_oid,
                order_date=date.fromisoformat(f0["order_date"]),
                channel=f0["channel"],
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=len(lines),
                total_quantity=tot_q,
                total_revenue=tot_rev,
                content_hash_sha256=hashlib.sha256(f"{ext_oid}:{tot_rev}".encode()).hexdigest(),
                import_batch_id=imp_batch.id,
            )
            session.add(so_obj)
            session.flush()
            so_id_by_ext[ext_oid] = (int(so_obj.id), f0["channel"])
            for r_i, ln in enumerate(lines, start=2):
                session.add(
                    SalesOrderItem(
                        order_id=so_obj.id,
                        product_id=ln["product_id"],
                        product_name=ln["product_name"],
                        category=ln["category"],
                        quantity=int(ln["quantity"]),
                        unit_price=Decimal(ln["unit_price"]),
                        line_revenue=Decimal(ln["line_revenue"]),
                        source_row_number=r_i,
                    )
                )
        session.flush()

        # Seed customer profiles (+ isolated PII vault to prove PII never leaks!) + customer_order_links
        cust_by_ref: dict[str, CustomerProfile] = {}
        with (pack_dir / "customer_order_links.csv").open("r", encoding="utf-8") as fh:
            link_rows = list(csv_mod.DictReader(fh))

        for lk in link_rows:
            cref = lk["external_customer_ref"]
            so_db_id, ch_str = so_id_by_ext[lk["order_id"]]
            home_loc = loc_q1 if ch_str == "CH_QUAN_1" else loc_q7
            cp = cust_by_ref.get(cref)
            if cp is None:
                is_opt_out = lk["consent_status"] == "OPTED_OUT"
                idx_num = int(cref.split("-")[-1])
                cp = CustomerProfile(
                    public_id=f"cust_rec63_{idx_num:04d}",
                    source_namespace=ns,
                    customer_code=f"KH-REC-{idx_num:03d}",
                    external_customer_ref=cref,
                    home_location_id=home_loc.id,
                    privacy_status="OPTED_OUT_ANALYTICS" if is_opt_out else "ACTIVE",
                    consent_status="OPTED_OUT" if is_opt_out else "ANALYTICS_OPT_IN",
                    data_classification="DEMO_SYNTHETIC_DATA",
                )
                session.add(cp)
                session.flush()
                # Add sensitive PII in CustomerPiiIdentity to verify recommender NEVER exposes it!
                session.add(
                    CustomerPiiIdentity(
                        customer_id=cp.id,
                        source_namespace=ns,
                        full_name=f"Nguyễn Bí Mật {idx_num}",
                        phone=f"0909888{idx_num:03d}",
                        phone_masked="0909***",
                        email=f"secret_{idx_num}@example.vn",
                        email_masked="s***@example.vn",
                    )
                )
                cust_by_ref[cref] = cp

            session.add(
                CustomerOrderLink(
                    public_id=f"col_{hashlib.sha256(lk['order_id'].encode()).hexdigest()[:16]}",
                    source_namespace=ns,
                    customer_id=cp.id,
                    sales_order_id=so_db_id,
                    location_id=home_loc.id,
                    link_source="EXPLICIT_CSV_IMPORT",
                    data_classification="DEMO_SYNTHETIC_DATA",
                )
            )

        # Also add 1 brand-new cold-start consenting customer with 0 orders at Q1, and 1 Q7-only customer
        cp_cold = CustomerProfile(
            public_id="cust_rec63_cold01",
            source_namespace=ns,
            customer_code="KH-COLD-001",
            external_customer_ref="CUST-COLD-001",
            home_location_id=loc_q1.id,
            privacy_status="ACTIVE",
            consent_status="ANALYTICS_OPT_IN",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        cp_q7_only = CustomerProfile(
            public_id="cust_rec63_q7only",
            source_namespace=ns,
            customer_code="KH-Q7-999",
            external_customer_ref="CUST-Q7-999",
            home_location_id=loc_q7.id,
            privacy_status="ACTIVE",
            consent_status="ANALYTICS_OPT_IN",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        session.add_all([cp_cold, cp_q7_only])
        session.flush()

        opted_out_pub = next(
            c.public_id for c in cust_by_ref.values() if c.consent_status == "OPTED_OUT"
        )
        warm_q1_pub = next(
            c.public_id
            for c in cust_by_ref.values()
            if c.consent_status == "ANALYTICS_OPT_IN" and c.home_location_id == loc_q1.id
        )

        users = {
            "admin": _make_pub_user(u_admin.id, u_admin.username, "admin"),
            "mgr_q1": _make_pub_user(u_mgr_q1.id, u_mgr_q1.username, "manager", "SCOPED"),
            "analyst": _make_pub_user(u_analyst.id, u_analyst.username, "analyst"),
            "viewer": _make_pub_user(u_viewer.id, u_viewer.username, "viewer"),
        }
        ids = {
            "loc_q1": loc_q1_pub,
            "loc_q7": loc_q7_pub,
            "warm_q1_cust": warm_q1_pub,
            "opted_out_cust": opted_out_pub,
            "cold_cust": cp_cold.public_id,
            "q7_cust": cp_q7_only.public_id,
        }
        session.commit()

    return settings, users, ids


@pytest.mark.postgres_integration
def test_recommend_63_basket_rules_personalization_temporal_eval_rbac_and_ds06_isolation(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,
) -> None:
    settings, users, ids = _seed_rec63_fixture(tmp_path, sales_pg_env)
    active_user = {"u": users["admin"]}

    prev_overrides = app.dependency_overrides.copy()
    try:
        app.dependency_overrides[get_settings] = lambda: settings
        app.dependency_overrides[get_current_user] = lambda: active_user["u"]

        with TestClient(app) as client:
            # 1. Workspace & Overview Summary work with 0 PII leak and preserve DS-06 /api/v1/recommendations/overview!
            ws_res = client.get("/api/v1/product-recommender/workspace")
            assert ws_res.status_code == 200
            assert ws_res.headers.get("Cache-Control") == "private, no-store"
            ws = ws_res.json()
            ws_raw_str = ws_res.text
            assert "Nguyễn Bí Mật" not in ws_raw_str
            assert "0909888" not in ws_raw_str
            assert "secret_" not in ws_raw_str
            assert ws["execution_mode"] == "SUGGESTION_ONLY_NO_AUTO_TRANSACTION"
            assert ws["is_causal_lift"] is False
            assert ws["online_ctr_status"] == "NOT_TRACKED_NO_STOREFRONT_TELEMETRY"
            assert ws["overview"]["multi_item_baskets_count"] > 50
            assert len(ws["top_association_rules"]) > 0

            # DS-06 business alert recommendations module remains 100% intact & distinct!
            ds06_res = client.get("/api/v1/recommendations/overview?window_days=7")
            assert ds06_res.status_code == 200
            ds06 = ds06_res.json()
            assert ds06["rule_set_version"] == "ds-06-v1"
            assert ds06["method"] == "RULE_BASED"

            # 2. Basket Suggestions do NOT require customer_id! Verify Cross-Sell + Up-Sell + Out-of-Stock exclusion!
            bsk_res = client.post(
                "/api/v1/product-recommender/basket-suggestions",
                json={"cart_product_ids": ["REC-CF-01"], "top_k": 5, "include_upsell": True},
            )
            assert bsk_res.status_code == 200
            bsk = bsk_res.json()
            assert bsk["customer_id_required"] is False
            assert bsk["execution_mode"] == "SUGGESTION_ONLY_NO_AUTO_TRANSACTION"
            assert bsk["is_causal_lift"] is False
            cross_ids = [c["external_product_id"] for c in bsk["cross_sell_items"]]
            assert "REC-CF-03" in cross_ids  # Strongly co-purchased condensed milk with coffee!
            assert "REC-HD-02" not in cross_ids  # Out-of-stock product excluded automatically!
            # Up-sell for REC-CF-01 (125,000 VND Đồ uống) -> REC-CF-02 (185,000) or REC-TR-02 (155,000)!
            upsell_ids = [u["external_product_id"] for u in bsk["upsell_items"]]
            assert any(uid in ("REC-CF-02", "REC-TR-02") for uid in upsell_ids)
            for u in bsk["upsell_items"]:
                assert int(u["price_delta_vnd"]) > 0

            # Cold-start product (REC-NEW-99 has 0 historical orders) triggers COLD_START_FALLBACK cleanly!
            cold_bsk_res = client.post(
                "/api/v1/product-recommender/basket-suggestions",
                json={"cart_product_ids": ["REC-NEW-99"], "top_k": 4},
            )
            assert cold_bsk_res.status_code == 200
            cold_bsk = cold_bsk_res.json()
            assert cold_bsk["cold_start_triggered"] is True
            assert len(cold_bsk["cross_sell_items"]) == 4
            assert all(
                c["recommendation_mode"] == "COLD_START_FALLBACK"
                for c in cold_bsk["cross_sell_items"]
            )

            # 3. Personalized Suggestions REQUIRE valid consenting customer_id!
            no_cid_res = client.post(
                "/api/v1/product-recommender/personalized-suggestions",
                json={"strategy": "HYBRID_MMR"},
            )
            assert no_cid_res.status_code == 422
            assert no_cid_res.json()["error_code"] == "PERSONALIZED_REQUIRES_CUSTOMER_ID"

            opt_out_res = client.post(
                "/api/v1/product-recommender/personalized-suggestions",
                json={"customer_id": ids["opted_out_cust"], "strategy": "HYBRID_MMR"},
            )
            assert opt_out_res.status_code == 409
            assert opt_out_res.json()["error_code"] == "PERSONALIZATION_CONSENT_BLOCKED"

            warm_res = client.post(
                "/api/v1/product-recommender/personalized-suggestions",
                json={"customer_id": ids["warm_q1_cust"], "strategy": "HYBRID_MMR", "top_k": 5},
            )
            assert warm_res.status_code == 200
            warm = warm_res.json()
            assert warm["pii_exposed_to_ranker"] is False
            assert warm["cold_start_status"] == "WARM_HISTORY"
            assert 1 <= len(warm["items"]) <= 5
            assert all(not it["already_purchased_before"] for it in warm["items"])
            assert all(it["in_stock_status"] == "IN_STOCK" for it in warm["items"])
            assert "Nguyễn Bí Mật" not in warm_res.text

            warm_rep_res = client.post(
                "/api/v1/product-recommender/personalized-suggestions",
                json={
                    "customer_id": ids["warm_q1_cust"],
                    "strategy": "HYBRID_MMR",
                    "exclude_already_purchased": False,
                    "top_k": 5,
                },
            )
            assert warm_rep_res.status_code == 200
            assert len(warm_rep_res.json()["items"]) == 5

            cold_cust_res = client.post(
                "/api/v1/product-recommender/personalized-suggestions",
                json={"customer_id": ids["cold_cust"], "strategy": "HYBRID_MMR", "top_k": 4},
            )
            assert cold_cust_res.status_code == 200
            assert cold_cust_res.json()["cold_start_status"] == "COLD_START_POPULAR_DIVERSIFIED"

            # 4. Merchandising Rule & DO_NOT_PAIR Feedback suppress unwanted pairs in live suggestions!
            fb_res = client.post(
                "/api/v1/product-recommender/feedback",
                json={
                    "recommendation_mode": "BASKET_CROSS_SELL",
                    "anchor_external_product_id": "REC-CF-01",
                    "recommended_external_product_id": "REC-CF-03",
                    "verdict": "DO_NOT_PAIR",
                    "reason_note": "Tạm ngưng gợi ý ghép cặp sữa đặc tuần này",
                },
            )
            assert fb_res.status_code == 201

            bsk_after_block = client.post(
                "/api/v1/product-recommender/basket-suggestions",
                json={"cart_product_ids": ["REC-CF-01"], "top_k": 5},
            ).json()
            assert "REC-CF-03" not in [c["external_product_id"] for c in bsk_after_block["cross_sell_items"]]
            assert bsk_after_block["suppressed_by_rules_count"] >= 1

            # 5. Offline Temporal Chronological Split Evaluation (Train <= cutoff_date < Test, zero leakage!)
            ev_res = client.post(
                "/api/v1/product-recommender/evaluate",
                json={"top_k": 5},
            )
            assert ev_res.status_code == 201
            ev = ev_res.json()
            assert ev["online_ctr_status"] == "NOT_TRACKED_NO_STOREFRONT_TELEMETRY"
            assert ev["online_conversion_lift_status"] == "NOT_CLAIMED_OFFLINE_EVAL_ONLY"

            b_ev = ev["basket_temporal_eval"]
            p_ev = ev["personalized_temporal_eval"]
            assert b_ev["eval_status"] == "READY"
            assert b_ev["leakage_check_passed"] is True
            assert b_ev["train_end_date"] <= b_ev["cutoff_date"] < b_ev["test_start_date"]
            assert len(b_ev["candidates"]) == 4
            assert p_ev["eval_status"] == "READY"
            assert p_ev["train_end_date"] <= p_ev["cutoff_date"] < p_ev["test_start_date"]
            assert len(p_ev["candidates"]) == 4
            assert len(ev["recent_runs"]) >= 2

            # 6. ORG-45 Branch Isolation & RBAC Guards!
            active_user["u"] = users["mgr_q1"]
            assert (
                client.get(
                    f"/api/v1/product-recommender/workspace?location_id={ids['loc_q7']}"
                ).status_code
                == 403
            )
            assert (
                client.post(
                    "/api/v1/product-recommender/personalized-suggestions",
                    json={"customer_id": ids["q7_cust"]},
                ).status_code
                == 403
            )
            assert (
                client.get(
                    f"/api/v1/product-recommender/workspace?location_id={ids['loc_q1']}"
                ).status_code
                == 200
            )

            # Analyst can view & submit feedback, but cannot mutate policy or merchandising rules (403)
            active_user["u"] = users["analyst"]
            assert client.get("/api/v1/product-recommender/workspace").status_code == 200
            assert (
                client.post(
                    "/api/v1/product-recommender/feedback",
                    json={
                        "recommendation_mode": "BASKET_CROSS_SELL",
                        "recommended_external_product_id": "REC-BK-01",
                        "verdict": "HELPFUL",
                    },
                ).status_code
                == 201
            )
            assert (
                client.post("/api/v1/product-recommender/evaluate", json={"top_k": 5}).status_code
                == 403
            )

            # Viewer is blocked 403 from recommender endpoints, while still allowed on DS-06 /recommendations/overview!
            active_user["u"] = users["viewer"]
            assert client.get("/api/v1/product-recommender/workspace").status_code == 403
            assert client.get("/api/v1/recommendations/overview?window_days=7").status_code == 200

        # 7. Verify Allowlisted AI Read Tool #10 (`query_product_recommendations_overview`) emits grounded facts & 0 PII!
        executor = AllowlistedToolExecutor(settings=settings, current_user=users["admin"])
        bundle = ToolExecutionBundle()
        audit = executor.execute_call(
            bundle,
            tool_name="query_product_recommendations_overview",
            raw_arguments={},
        )
        assert audit.status == "SUCCEEDED"
        assert audit.facts_emitted_count >= 2
        dumped_payloads = str(bundle.facts_payloads)
        assert "Nguyễn Bí Mật" not in dumped_payloads
        assert "'is_causal_lift': False" in dumped_payloads
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev_overrides)
