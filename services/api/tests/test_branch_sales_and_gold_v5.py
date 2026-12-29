from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from alembic import command
import duckdb
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import load_active_gold_snapshot
from app.main import app
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.organization.backfill_branch_profit import backfill_branch_and_profit_in_tx
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.worker import SalesImportWorker
from app.modules.sources.service import _commit_canonical_csv_in_tx
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration


def _login_hdrs(client: TestClient, username: str, password: str) -> dict[str, str]:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_migration_0045_downgrade_upgrade_and_check_constraints(
    sales_pg_env: SalesPgTestContext,
) -> None:
    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with engine.connect() as conn:
            conn.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            conn.commit()
            cfg = _alembic_config_for_connection(
                conn,
                target_schema=sales_pg_env.schema_name,
                database_url=sales_pg_env.scoped_dsn,
            )

            # Verify columns exist at head (20261214_0045)
            insp_up = inspect(conn)
            order_cols = {
                c["name"] for c in insp_up.get_columns("sales_orders", schema=sales_pg_env.schema_name)
            }
            item_cols = {
                c["name"]
                for c in insp_up.get_columns("sales_order_items", schema=sales_pg_env.schema_name)
            }
            batch_cols = {
                c["name"]
                for c in insp_up.get_columns("sales_import_batches", schema=sales_pg_env.schema_name)
            }
            assert {"location_id", "branch_attribution_basis"}.issubset(order_cols)
            assert {
                "unit_cost_snapshot",
                "line_cogs",
                "line_gross_profit",
                "cost_basis_source",
            }.issubset(item_cols)
            assert "default_location_id" in batch_cols

            # Downgrade to 20261128_0044 and verify clean removal
            command.downgrade(cfg, "20261128_0044")
            conn.commit()
            insp_down = inspect(conn)
            order_cols_down = {
                c["name"]
                for c in insp_down.get_columns("sales_orders", schema=sales_pg_env.schema_name)
            }
            item_cols_down = {
                c["name"]
                for c in insp_down.get_columns("sales_order_items", schema=sales_pg_env.schema_name)
            }
            batch_cols_down = {
                c["name"]
                for c in insp_down.get_columns("sales_import_batches", schema=sales_pg_env.schema_name)
            }
            assert "location_id" not in order_cols_down
            assert "branch_attribution_basis" not in order_cols_down
            assert "unit_cost_snapshot" not in item_cols_down
            assert "cost_basis_source" not in item_cols_down
            assert "default_location_id" not in batch_cols_down

            # Upgrade back to head and verify restoration
            command.upgrade(cfg, "head")
            conn.commit()
            insp_reup = inspect(conn)
            order_cols_reup = {
                c["name"]
                for c in insp_reup.get_columns("sales_orders", schema=sales_pg_env.schema_name)
            }
            idx_names = {
                ix["name"]
                for ix in insp_reup.get_indexes("sales_orders", schema=sales_pg_env.schema_name)
            }
            assert {"location_id", "branch_attribution_basis"}.issubset(order_cols_reup)
            assert "ix_sales_orders_ns_loc_date" in idx_names

        # Verify CheckConstraints reject invalid basis/cost source/negative unit cost
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            chk_user = AuthUser(
                username="chk_admin",
                display_name="Kiểm tra",
                role="admin",
                is_admin=True,
                password_hash=hash_password("ChkAdmin#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            s.add(chk_user)
            s.flush()
            chk_batch = SalesImportBatch(
                public_id="imp_0123456789abcdef",
                source_namespace="ns_chk",
                source_profile="DEMO",
                data_classification="DEMO_SYNTHETIC_DATA",
                currency="VND",
                original_filename="chk.csv",
                file_checksum_sha256="c" * 64,
                file_size_bytes=128,
                raw_artifact_relpath="bronze/chk.csv",
                import_status="COMMITTED",
                created_by_user_id=chk_user.id,
            )
            s.add(chk_batch)
            s.flush()
            chk_batch_id = chk_batch.id
            s.commit()

            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            bad_order = SalesOrder(
                public_id="ord_0123456789abcdef",
                source_namespace="ns_chk",
                external_order_id="BAD-ORD-1",
                order_date=date(2026, 11, 1),
                channel="Tại cửa hàng",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                total_quantity=1,
                total_revenue=Decimal("10000"),
                item_count=1,
                content_hash_sha256="a" * 64,
                import_batch_id=chk_batch_id,
                branch_attribution_basis="INVALID_BASIS",
            )
            s.add(bad_order)
            with pytest.raises(IntegrityError):
                s.flush()
            s.rollback()

            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            good_order = SalesOrder(
                public_id="ord_0123456789abcde0",
                source_namespace="ns_chk",
                external_order_id="GOOD-ORD-1",
                order_date=date(2026, 11, 1),
                channel="Tại cửa hàng",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                total_quantity=1,
                total_revenue=Decimal("10000"),
                item_count=1,
                content_hash_sha256="b" * 64,
                import_batch_id=chk_batch_id,
                branch_attribution_basis="UNMAPPED",
            )
            s.add(good_order)
            s.flush()

            bad_item = SalesOrderItem(
                order_id=good_order.id,
                product_id="SKU-1",
                product_name="SP 1",
                category="Đồ uống",
                quantity=1,
                unit_price=Decimal("10000"),
                line_revenue=Decimal("10000"),
                source_row_number=2,
                unit_cost_snapshot=Decimal("-500.00"),
                cost_basis_source="CATALOG_REFERENCE_COST",
            )
            s.add(bad_item)
            with pytest.raises(IntegrityError):
                s.flush()
            s.rollback()
    finally:
        engine.dispose()


def test_backfill_gold_branch_datasets_and_api_rbac_end_to_end(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    ns = "student_retail_v2_1"
    test_settings = replace(
        sales_pg_env.settings,
        sales_default_namespace=ns,
        lakehouse_dir=tmp_path / "lake",
        metadata_dir=tmp_path / "meta",
        quality_dir=tmp_path / "quality",
        analytics_source_mode="gold",
    )
    app.dependency_overrides[get_settings] = lambda: test_settings

    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            admin_user = AuthUser(
                username="v5_admin",
                display_name="Quản trị V5",
                role="admin",
                is_admin=True,
                password_hash=hash_password("AdminPass#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            branch_mgr = AuthUser(
                username="v5_branch_mgr",
                display_name="Quản lý An Bình",
                role="manager",
                is_admin=False,
                password_hash=hash_password("BranchPass#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="SCOPED",
            )
            viewer = AuthUser(
                username="v5_viewer",
                display_name="Người xem V5",
                role="viewer",
                is_admin=False,
                password_hash=hash_password("ViewerPass#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            s.add_all([admin_user, branch_mgr, viewer])
            s.flush()
            admin_id = admin_user.id
            branch_mgr_id = branch_mgr.id

            # Seed 2 physical stores + 1 warehouse (ONLINE will be ensured by backfill)
            loc_an_binh = OrgLocation(
                public_id="loc_1111111111111111",
                source_namespace=ns,
                location_code="CUA_HANG_AN_BINH",
                location_name="Cửa hàng An Bình",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            loc_binh_minh = OrgLocation(
                public_id="loc_2222222222222222",
                source_namespace=ns,
                location_code="CUA_HANG_BINH_MINH",
                location_name="Cửa hàng Bình Minh",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
            )
            s.add_all([loc_an_binh, loc_binh_minh])
            s.flush()
            loc_ab_id = loc_an_binh.id
            loc_ab_pub = loc_an_binh.public_id
            loc_bm_pub = loc_binh_minh.public_id

            s.add(
                UserLocationMembership(
                    user_id=branch_mgr_id,
                    source_namespace=ns,
                    location_id=loc_an_binh.id,
                    is_active=True,
                )
            )

            cat_drinks = ProductCategory(
                source_namespace=ns,
                name="Đồ uống",
                normalized_name="đồ uống",
            )
            cat_cakes = ProductCategory(
                source_namespace=ns,
                name="Bánh kẹo",
                normalized_name="bánh kẹo",
            )
            s.add_all([cat_drinks, cat_cakes])
            s.flush()

            # Seed 2 products: SP-COST has cost_price=60000; SP-NOCOST has cost_price=None
            s.add_all(
                [
                    Product(
                        public_id="prd_1111111111111111",
                        source_namespace=ns,
                        external_product_id="SP-COST",
                        product_name="Cà phê Sữa Đá",
                        category_id=cat_drinks.id,
                        selling_price=Decimal("100000.00"),
                        cost_price=Decimal("60000.00"),
                        status="ACTIVE",
                        data_classification="DEMO_SYNTHETIC_DATA",
                    ),
                    Product(
                        public_id="prd_2222222222222222",
                        source_namespace=ns,
                        external_product_id="SP-NOCOST",
                        product_name="Bánh Ngọt Thủ Công",
                        category_id=cat_cakes.id,
                        selling_price=Decimal("50000.00"),
                        cost_price=None,
                        status="ACTIVE",
                        data_classification="DEMO_SYNTHETIC_DATA",
                    ),
                ]
            )
            s.flush()

            # Seed 20 days of orders across Tại cửa hàng / Trực tuyến / Giao hàng
            profile = resolve_sales_source_profile(test_settings, None)
            csv_lines = [
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel"
            ]
            start_d = date(2026, 10, 1)
            for idx in range(20):
                d_str = (start_d + timedelta(days=idx)).isoformat()
                csv_lines.append(
                    f"ORD-ST-{idx + 1:03d},{d_str},SP-COST,Cà phê Sữa Đá,Đồ uống,2,100000,Tại cửa hàng"
                )
                if idx % 2 == 0:
                    csv_lines.append(
                        f"ORD-ON-{idx + 1:03d},{d_str},SP-COST,Cà phê Sữa Đá,Đồ uống,1,100000,Trực tuyến"
                    )
                else:
                    csv_lines.append(
                        f"ORD-DL-{idx + 1:03d},{d_str},SP-NOCOST,Bánh Ngọt Thủ Công,Bánh kẹo,2,50000,Giao hàng"
                    )

            _commit_canonical_csv_in_tx(
                s,
                settings=test_settings,
                profile=profile,
                actor_user_id=admin_id,
                csv_text="\n".join(csv_lines) + "\n",
                source_filename="seed_v5.csv",
            )
            s.commit()

            # 1. Run backfill twice -> deterministic, idempotent, 0 VND delta, missing cost stays NULL
            rep1 = backfill_branch_and_profit_in_tx(s, source_namespace=ns, dry_run=False)
            s.commit()
            assert rep1.orders_total == 40
            assert rep1.total_revenue_before == rep1.total_revenue_after == 6_000_000
            assert rep1.total_quantity_before == rep1.total_quantity_after == 70
            assert rep1.orders_updated == 40
            assert rep1.items_updated == 30  # 30 SP-COST lines updated; 10 SP-NOCOST lines remain NULL!
            assert rep1.orders_remaining_unmapped == 0
            assert rep1.items_missing_cost == 10
            assert len(rep1.branch_breakdown) == 3  # An Bình, Bình Minh, Kênh Trực tuyến & Giao hàng

            # Verify missing cost lines truly have NULL (never 0!)
            nocost_items = list(
                s.scalars(select(SalesOrderItem).where(SalesOrderItem.product_id == "SP-NOCOST"))
            )
            assert len(nocost_items) == 10
            assert all(it.unit_cost_snapshot is None for it in nocost_items)
            assert all(it.line_cogs is None for it in nocost_items)
            assert all(it.line_gross_profit is None for it in nocost_items)
            assert all(it.cost_basis_source == "UNVERIFIED_MISSING_COST" for it in nocost_items)

            # Second run must be a strict 0-write no-op
            rep2 = backfill_branch_and_profit_in_tx(s, source_namespace=ns, dry_run=False)
            s.commit()
            assert rep2.orders_updated == 0
            assert rep2.items_updated == 0
            assert rep2.total_revenue_after == rep1.total_revenue_after
            assert rep2.branch_breakdown == rep1.branch_breakdown

        # 2. Publish Gold via worker and verify 3 new branch Gold parquet datasets + invariants
        worker = SalesImportWorker(lambda: test_settings)
        worker.run_once(test_settings)

        paths = PipelinePaths.from_settings(test_settings)
        snap = load_active_gold_snapshot(paths)
        assert snap.branch_summary_parquet is not None and snap.branch_summary_parquet.is_file()
        assert snap.branch_daily_parquet is not None and snap.branch_daily_parquet.is_file()
        assert snap.branch_product_parquet is not None and snap.branch_product_parquet.is_file()

        conn = duckdb.connect(":memory:")
        try:
            ss = conn.execute(
                f"SELECT total_revenue, total_orders, total_cogs, total_gross_profit, cost_covered_revenue, cost_coverage_pct "
                f"FROM read_parquet('{snap.summary_parquet.as_posix()}')"
            ).fetchone()
            bs = conn.execute(
                f"SELECT SUM(revenue), SUM(orders_count), SUM(total_cogs), SUM(total_gross_profit) "
                f"FROM read_parquet('{snap.branch_summary_parquet.as_posix()}')"
            ).fetchone()
            bd = conn.execute(
                f"SELECT SUM(revenue), SUM(total_gross_profit) "
                f"FROM read_parquet('{snap.branch_daily_parquet.as_posix()}')"
            ).fetchone()
            bp = conn.execute(
                f"SELECT SUM(total_revenue), SUM(total_gross_profit) "
                f"FROM read_parquet('{snap.branch_product_parquet.as_posix()}')"
            ).fetchone()
        finally:
            conn.close()

        assert int(ss[0]) == 6_000_000
        assert int(ss[1]) == 40
        assert int(ss[2]) == 3_000_000  # 50 units of SP-COST * 60,000
        assert int(ss[3]) == 2_000_000  # 5,000,000 covered rev - 3,000,000 cogs
        assert int(ss[4]) == 5_000_000
        assert abs(float(ss[5]) - 83.33) < 0.02
        assert int(bs[0]) == int(ss[0])
        assert int(bs[1]) == int(ss[1])
        assert int(bs[2]) == int(ss[2])
        assert int(bs[3]) == int(ss[3])
        assert int(bd[0]) == int(ss[0])
        assert int(bd[1]) == int(ss[3])
        assert int(bp[0]) == int(ss[0])
        assert int(bp[1]) == int(ss[3])

        # 3. Verify API endpoints & RBAC isolation
        with TestClient(app) as client:
            admin_hdr = _login_hdrs(client, "v5_admin", "AdminPass#2026")
            mgr_hdr = _login_hdrs(client, "v5_branch_mgr", "BranchPass#2026")

            # 3a. Admin all-branches overview
            ov_all = client.get(
                "/api/v1/dashboard/branch-overview",
                headers=admin_hdr,
                params={"compare_mode": "none"},
            )
            assert ov_all.status_code == 200, ov_all.text
            ov_json = ov_all.json()
            assert ov_json["scope_mode"] == "ALL_BRANCHES"
            assert ov_json["reconciliation_delta"] == 0
            assert ov_json["coverage_pct"] == 100.0
            assert ov_json["summary"]["revenue"] == 6_000_000
            assert ov_json["summary"]["cogs"] == 3_000_000
            assert ov_json["summary"]["gross_profit"] == 2_000_000
            assert ov_json["summary"]["gross_margin_pct"] == 40.0
            assert abs(ov_json["summary"]["cost_coverage_pct"] - 83.33) < 0.02
            assert len(ov_json["branches"]) == 3
            assert sum(b["revenue"] for b in ov_json["branches"]) == 6_000_000
            assert ov_json["unknown_bucket"] is None

            ab_branch = next(b for b in ov_json["branches"] if b["location_id"] == loc_ab_pub)

            # 3b. Admin single-branch overview with period-over-period comparison
            ov_one = client.get(
                "/api/v1/dashboard/branch-overview",
                headers=admin_hdr,
                params={
                    "location_id": loc_ab_pub,
                    "start_date": "2026-10-11",
                    "end_date": "2026-10-20",
                    "compare_mode": "previous_period",
                },
            )
            assert ov_one.status_code == 200, ov_one.text
            ov_one_json = ov_one.json()
            assert ov_one_json["scope_mode"] == "SINGLE_BRANCH"
            assert ov_one_json["selected_location_id"] == loc_ab_pub
            assert ov_one_json["comparison_status"] == "COMPUTED"
            assert ov_one_json["reconciliation_delta"] == 0
            assert len(ov_one_json["branches"]) == 1

            # 3c. SCOPED manager auto-clamps to single branch & gets 403 on other branch
            ov_mgr = client.get("/api/v1/dashboard/branch-overview", headers=mgr_hdr)
            assert ov_mgr.status_code == 200, ov_mgr.text
            ov_mgr_json = ov_mgr.json()
            assert ov_mgr_json["scope_mode"] == "SINGLE_BRANCH"
            assert ov_mgr_json["location_access_mode"] == "SCOPED"
            assert ov_mgr_json["selected_location_id"] == loc_ab_pub
            assert ov_mgr_json["summary"]["revenue"] == ab_branch["revenue"]
            assert [b["location_id"] for b in ov_mgr_json["branches"]] == [loc_ab_pub]
            assert ov_mgr_json["unknown_bucket"] is None

            ov_mgr_forbidden = client.get(
                "/api/v1/dashboard/branch-overview",
                headers=mgr_hdr,
                params={"location_id": loc_bm_pub},
            )
            assert ov_mgr_forbidden.status_code == 403

            # 3d. Organization branch-performance uses direct location_id & returns profit
            bp_resp = client.get("/api/v1/org/branch-performance", headers=admin_hdr)
            assert bp_resp.status_code == 200, bp_resp.text
            bp_json = bp_resp.json()
            assert bp_json["status"] == "APPLICABLE"
            assert bp_json["coverage_pct"] == 100.0
            assert bp_json["total_revenue"] == 6_000_000
            assert bp_json["total_gross_profit"] == 2_000_000
            assert bp_json["reconciliation_delta"] == 0
            assert len(bp_json["branches"]) == 3
            # The same revenue without cost or profit for someone who may not see them
            viewer_hdr = _login_hdrs(client, "v5_viewer", "ViewerPass#2026")
            hidden = client.get("/api/v1/org/branch-performance", headers=viewer_hdr).json()
            assert hidden["total_revenue"] == 6_000_000 and len(hidden["branches"]) == 3
            for part in (hidden, *hidden["branches"]):
                assert not [k for k, v in part.items() if v is not None and ("cogs" in k or "profit" in k or "margin" in k)]

            # 3e. Semantic metrics query supports profit metrics + direct location_id
            mq_resp = client.post(
                "/api/v1/metrics/query",
                headers=admin_hdr,
                json={
                    "metric_ids": [
                        "gross_revenue",
                        "total_cogs",
                        "gross_profit",
                        "gross_margin_pct",
                        "cost_coverage_pct",
                    ],
                    "filters": {
                        "location_id": loc_ab_pub,
                    },
                },
            )
            assert mq_resp.status_code == 200, mq_resp.text
            mq_map = {k: v["value"] for k, v in mq_resp.json()["metrics"].items()}
            assert mq_map["gross_revenue"] == ab_branch["revenue"]
            assert mq_map["gross_profit"] == ab_branch["gross_profit"]
            assert mq_map["gross_margin_pct"] == 40.0

            # 3f. CSV Import with branch_code + SCOPED CROSS_BRANCH_IMPORT_FORBIDDEN
            bad_csv = (
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel,branch_code\n"
                "IMP-BAD-1,2026-11-01,SP-COST,Cà phê Sữa Đá,Đồ uống,1,100000,Tại cửa hàng,CUA_HANG_BINH_MINH\n"
            )
            prev_bad = client.post(
                "/api/v1/sales/imports/preview",
                headers=mgr_hdr,
                json={
                    "filename": "cross_branch.csv",
                    "csv_text": bad_csv,
                    "source_confirmed": True,
                },
            )
            assert prev_bad.status_code == 200, prev_bad.text
            prev_bad_json = prev_bad.json()
            assert prev_bad_json["can_commit"] is False
            assert prev_bad_json["import_status"] == "PREVIEW_INVALID"
            assert any(
                e["error_code"] == "CROSS_BRANCH_IMPORT_FORBIDDEN"
                for e in prev_bad_json["errors_preview"]
            )

            # Valid SCOPED import omitting branch_code auto-assigns default_location_id = loc_an_binh
            ok_csv = (
                "order_id,order_date,product_id,product_name,category,quantity,unit_price,channel\n"
                "IMP-OK-1,2026-11-02,SP-COST,Cà phê Sữa Đá,Đồ uống,3,100000,Tại cửa hàng\n"
            )
            prev_ok = client.post(
                "/api/v1/sales/imports/preview",
                headers=mgr_hdr,
                json={
                    "filename": "scoped_ok.csv",
                    "csv_text": ok_csv,
                    "source_confirmed": True,
                },
            )
            assert prev_ok.status_code == 200, prev_ok.text
            prev_ok_json = prev_ok.json()
            assert prev_ok_json["can_commit"] is True
            batch_pub_id = prev_ok_json["import_id"]

            commit_ok = client.post(
                f"/api/v1/sales/imports/{batch_pub_id}/commit",
                headers=mgr_hdr,
                json={},
            )
            assert commit_ok.status_code in (200, 202), commit_ok.text
            worker.run_once(test_settings)

            with Session(engine) as s_chk:
                s_chk.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
                imp_ord = s_chk.scalar(
                    select(SalesOrder).where(SalesOrder.external_order_id == "IMP-OK-1")
                )
                assert imp_ord is not None
                assert imp_ord.location_id == loc_ab_id
                assert imp_ord.branch_attribution_basis == "EXPLICIT_ORDER"
                imp_item = s_chk.scalar(
                    select(SalesOrderItem).where(SalesOrderItem.order_id == imp_ord.id)
                )
                assert imp_item is not None
                assert imp_item.unit_cost_snapshot == Decimal("60000.00")
                assert imp_item.line_cogs == Decimal("180000")
                assert imp_item.line_gross_profit == Decimal("120000")
                assert imp_item.cost_basis_source == "CATALOG_REFERENCE_COST"
    finally:
        app.dependency_overrides.pop(get_settings, None)
        engine.dispose()
