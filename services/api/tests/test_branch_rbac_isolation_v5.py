from __future__ import annotations

from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from alembic import command
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, inspect, pool, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.main import app
from app.modules.audit.models import CentralAuditEvent
from app.modules.auth.models import AuthUser
from app.modules.auth.service import hash_password
from app.modules.organization.branch_ops_models import (
    BranchDailyClosing,
    BranchOperationalRequest,
    BranchPriceOverride,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import (
    SalesImportBatch,
    SalesImportJob,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.worker import SalesImportWorker
from tests.sales.test_sales_postgres_integration import (
    SalesPgTestContext,
    _alembic_config_for_connection,
    sales_pg_env,  # noqa: F401
)

pytestmark = pytest.mark.postgres_integration


def _login_token(client: TestClient, username: str, password: str) -> str:
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": password},
    )
    assert resp.status_code == 200, f"Login failed for {username}: {resp.text}"
    return str(resp.json()["access_token"])


def _hdr(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_migration_0046_downgrade_upgrade_and_db_constraints(
    sales_pg_env: SalesPgTestContext,
) -> None:
    """Verify migration 20261215_0046 upgrade -> downgrade -> upgrade and DB constraints."""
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

            insp_up = inspect(conn)
            tables_up = set(insp_up.get_table_names(schema=sales_pg_env.schema_name))
            assert {
                "branch_daily_closings",
                "branch_operational_requests",
                "branch_price_overrides",
            }.issubset(tables_up)

            # Downgrade 0046 -> 0045
            command.downgrade(cfg, "20261214_0045")
            conn.commit()
            insp_down = inspect(conn)
            tables_down = set(insp_down.get_table_names(schema=sales_pg_env.schema_name))
            assert "branch_daily_closings" not in tables_down
            assert "branch_operational_requests" not in tables_down
            assert "branch_price_overrides" not in tables_down

            # Re-upgrade 0045 -> head (20261215_0046)
            command.upgrade(cfg, "head")
            conn.commit()
            insp_reup = inspect(conn)
            tables_reup = set(insp_reup.get_table_names(schema=sales_pg_env.schema_name))
            assert {
                "branch_daily_closings",
                "branch_operational_requests",
                "branch_price_overrides",
            }.issubset(tables_reup)

        # DB-level CheckConstraint must reject branch_manager / branch_staff with ALL_LOCATIONS
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            bad_bm = AuthUser(
                username="bad_bm_all",
                display_name="Invalid BM",
                role="branch_manager",
                is_admin=False,
                password_hash=hash_password("ValidPass#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            s.add(bad_bm)
            with pytest.raises(IntegrityError):
                s.flush()
            s.rollback()

            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            bad_staff = AuthUser(
                username="bad_staff_all",
                display_name="Invalid Staff",
                role="branch_staff",
                is_admin=False,
                password_hash=hash_password("ValidPass#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            s.add(bad_staff)
            with pytest.raises(IntegrityError):
                s.flush()
            s.rollback()
    finally:
        engine.dispose()


def test_v5_p3_one_step_provisioning_branch_ops_and_full_403_401_matrix(
    sales_pg_env: SalesPgTestContext,
    tmp_path: Path,
) -> None:
    """
    End-to-end Gate 3 test:
    - Admin 1-step user provisioning + branch assignment + fail-closed 422 checks
    - 4 branch-specific operations (closings, 2-level requests + price override, own staff, branch targets)
    - Complete 403 cross-branch & system-admin boundary matrix + 401 session revocation on reassignment
    """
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

    today = date.today()
    order_day = today - timedelta(days=1)

    engine = create_engine(sales_pg_env.scoped_dsn, poolclass=pool.NullPool, future=True)
    try:
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))

            admin_user = AuthUser(
                username="v5p3_admin",
                display_name="Quản trị hệ thống",
                role="admin",
                is_admin=True,
                password_hash=hash_password("AdminPass#2026"),
                is_active=True,
                must_change_password=False,
                location_access_mode="ALL_LOCATIONS",
            )
            s.add(admin_user)
            s.flush()
            admin_id = admin_user.id

            # Seed 2 active stores, 1 inactive store, 1 system UNKNOWN
            loc_cn1 = OrgLocation(
                public_id="loc_1111111111111111",
                source_namespace=ns,
                location_code="CN-ANBINH",
                location_name="Cửa hàng An Bình",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
                legacy_inventory_location="Cửa hàng An Bình",
            )
            loc_cn2 = OrgLocation(
                public_id="loc_2222222222222222",
                source_namespace=ns,
                location_code="CN-BINHMINH",
                location_name="Cửa hàng Bình Minh",
                location_type="STORE",
                status="ACTIVE",
                is_system_unknown=False,
                legacy_inventory_location="Cửa hàng Bình Minh",
            )
            loc_inactive = OrgLocation(
                public_id="loc_3333333333333333",
                source_namespace=ns,
                location_code="CN-DONG",
                location_name="Cửa hàng Đã đóng",
                location_type="STORE",
                status="INACTIVE",
                is_system_unknown=False,
            )
            loc_unknown = OrgLocation(
                public_id="loc_9999999999999999",
                source_namespace=ns,
                location_code="UNKNOWN",
                location_name="Chưa gán chi nhánh",
                location_type="UNKNOWN",
                status="ACTIVE",
                is_system_unknown=True,
            )
            s.add_all([loc_cn1, loc_cn2, loc_inactive, loc_unknown])
            s.flush()

            cat = ProductCategory(
                public_id="cat_1111111111111111",
                source_namespace=ns,
                name="Đồ uống",
                normalized_name="do uong",
            )
            s.add(cat)
            s.flush()

            p1 = Product(
                public_id="prd_1111111111111111",
                source_namespace=ns,
                external_product_id="SP-001",
                product_name="Trà xanh chai 500ml",
                category_id=cat.id,
                unit="Chai",
                selling_price=Decimal("15000.00"),
                cost_price=Decimal("10000.00"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            p2 = Product(
                public_id="prd_2222222222222222",
                source_namespace=ns,
                external_product_id="SP-002",
                product_name="Cà phê sữa lon",
                category_id=cat.id,
                unit="Lon",
                selling_price=Decimal("22000.00"),
                cost_price=Decimal("14000.00"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
            )
            s.add_all([p1, p2])
            s.flush()

            profile = resolve_sales_source_profile(test_settings, None)
            batch = SalesImportBatch(
                public_id="imp_1111111111111111",
                source_namespace=profile.source_namespace,
                source_profile=profile.profile_id,
                data_classification=profile.data_classification,
                currency=profile.currency,
                original_filename="seed_v5p3.csv",
                file_checksum_sha256="f" * 64,
                file_size_bytes=512,
                raw_artifact_relpath="bronze/seed_v5p3.csv",
                import_status="COMMITTED",
                publish_status="PENDING",
                created_by_user_id=admin_id,
            )
            s.add(batch)
            s.flush()

            # 10 days of orders across CN1 and CN2 so Gold + analytics + daily closing preview have data
            cn1_order_pub = ""
            cn2_order_pub = ""
            for day_offset in range(10):
                d = order_day - timedelta(days=day_offset)
                ord1 = SalesOrder(
                    public_id=f"ord_11111111111111{day_offset:02x}",
                    source_namespace=ns,
                    external_order_id=f"CN1-ORD-{day_offset:03d}",
                    order_date=d,
                    channel="Tại cửa hàng",
                    location_id=loc_cn1.id,
                    branch_attribution_basis="EXPLICIT_ORDER",
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    item_count=1,
                    total_quantity=4,
                    total_revenue=Decimal("60000"),
                    content_hash_sha256=f"{day_offset:064x}",
                    import_batch_id=batch.id,
                )
                ord2 = SalesOrder(
                    public_id=f"ord_22222222222222{day_offset:02x}",
                    source_namespace=ns,
                    external_order_id=f"CN2-ORD-{day_offset:03d}",
                    order_date=d,
                    channel="Tại cửa hàng",
                    location_id=loc_cn2.id,
                    branch_attribution_basis="EXPLICIT_ORDER",
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    item_count=1,
                    total_quantity=5,
                    total_revenue=Decimal("110000"),
                    content_hash_sha256=f"{(day_offset + 100):064x}",
                    import_batch_id=batch.id,
                )
                s.add_all([ord1, ord2])
                s.flush()
                if day_offset == 0:
                    cn1_order_pub = ord1.public_id
                    cn2_order_pub = ord2.public_id
                s.add_all(
                    [
                        SalesOrderItem(
                            order_id=ord1.id,
                            product_id=p1.external_product_id,
                            product_name=p1.product_name,
                            category="Đồ uống",
                            quantity=4,
                            unit_price=Decimal("15000"),
                            line_revenue=Decimal("60000"),
                            unit_cost_snapshot=Decimal("10000.00"),
                            line_cogs=Decimal("40000"),
                            line_gross_profit=Decimal("20000"),
                            cost_basis_source="CATALOG_REFERENCE_COST",
                            source_row_number=2,
                        ),
                        SalesOrderItem(
                            order_id=ord2.id,
                            product_id=p2.external_product_id,
                            product_name=p2.product_name,
                            category="Đồ uống",
                            quantity=5,
                            unit_price=Decimal("22000"),
                            line_revenue=Decimal("110000"),
                            unit_cost_snapshot=Decimal("14000.00"),
                            line_cogs=Decimal("70000"),
                            line_gross_profit=Decimal("40000"),
                            cost_basis_source="CATALOG_REFERENCE_COST",
                            source_row_number=3,
                        ),
                    ]
                )
            s.add(
                SalesImportJob(
                    public_id="job_1111111111111111",
                    batch_id=batch.id,
                    job_type="PUBLISH_ONLY",
                    status="QUEUED",
                    checkpoint="DB_COMMITTED",
                )
            )
            s.commit()

        # Publish Gold snapshot with direct location_id column
        worker = SalesImportWorker(lambda: test_settings)
        assert worker.run_once(test_settings) is True

        client = TestClient(app)
        admin_token = _login_token(client, "v5p3_admin", "AdminPass#2026")
        admin_hdr = _hdr(admin_token)

        # ------------------------------------------------------------------
        # 1. Fail-closed 422 checks on 1-step provisioning
        # ------------------------------------------------------------------
        r_empty = client.post(
            "/api/v1/auth/users",
            headers=admin_hdr,
            json={
                "username": "bm_fail_empty",
                "display_name": "BM Rỗng",
                "role": "branch_manager",
                "temporary_password": "TempPassword#2026",
                "location_ids": [],
            },
        )
        assert r_empty.status_code == 422, r_empty.text

        r_all = client.post(
            "/api/v1/auth/users",
            headers=admin_hdr,
            json={
                "username": "bm_fail_all",
                "display_name": "BM All",
                "role": "branch_manager",
                "temporary_password": "TempPassword#2026",
                "location_access_mode": "ALL_LOCATIONS",
                "location_ids": ["loc_1111111111111111"],
            },
        )
        assert r_all.status_code == 422, r_all.text

        r_unknown = client.post(
            "/api/v1/auth/users",
            headers=admin_hdr,
            json={
                "username": "bm_fail_unk",
                "display_name": "BM Unknown",
                "role": "branch_manager",
                "temporary_password": "TempPassword#2026",
                "location_ids": ["loc_9999999999999999"],
            },
        )
        assert r_unknown.status_code == 422, r_unknown.text

        r_inactive = client.post(
            "/api/v1/auth/users",
            headers=admin_hdr,
            json={
                "username": "bm_fail_inact",
                "display_name": "BM Inactive",
                "role": "branch_manager",
                "temporary_password": "TempPassword#2026",
                "location_ids": ["loc_3333333333333333"],
            },
        )
        assert r_inactive.status_code == 422, r_inactive.text

        # ------------------------------------------------------------------
        # 2. Admin 1-step provisioning of CN1/CN2 branch_manager, branch_staff, scoped legacy manager
        # ------------------------------------------------------------------
        r_bm1 = client.post(
            "/api/v1/auth/users",
            headers=admin_hdr,
            json={
                "username": "bm_anbinh",
                "display_name": "Quản lý An Bình",
                "role": "branch_manager",
                "temporary_password": "BranchMgr1#2026",
                "location_ids": ["loc_1111111111111111"],
            },
        )
        assert r_bm1.status_code == 201, r_bm1.text
        bm1_data = r_bm1.json()
        assert bm1_data["role"] == "branch_manager"
        assert bm1_data["location_access_mode"] == "SCOPED"
        assert [loc["location_id"] for loc in bm1_data["assigned_locations"]] == [
            "loc_1111111111111111"
        ]
        bm1_user_id = bm1_data["id"]

        r_bm2 = client.post(
            "/api/v1/auth/users",
            headers=admin_hdr,
            json={
                "username": "bm_binhminh",
                "display_name": "Quản lý Bình Minh",
                "role": "branch_manager",
                "temporary_password": "BranchMgr2#2026",
                "location_ids": ["loc_2222222222222222"],
            },
        )
        assert r_bm2.status_code == 201, r_bm2.text
        bm2_user_id = r_bm2.json()["id"]

        r_staff1 = client.post(
            "/api/v1/auth/users",
            headers=admin_hdr,
            json={
                "username": "staff_anbinh",
                "display_name": "Nhân viên An Bình",
                "role": "branch_staff",
                "temporary_password": "BranchStf1#2026",
                "location_ids": ["loc_1111111111111111"],
            },
        )
        assert r_staff1.status_code == 201, r_staff1.text

        r_legacy_mgr = client.post(
            "/api/v1/auth/users",
            headers=admin_hdr,
            json={
                "username": "legacy_scoped_mgr",
                "display_name": "Quản lý cũ giới hạn",
                "role": "manager",
                "temporary_password": "LegacyMgr1#2026",
                "location_access_mode": "SCOPED",
                "location_ids": ["loc_1111111111111111"],
            },
        )
        assert r_legacy_mgr.status_code == 201, r_legacy_mgr.text

        # Filter users directory by branch
        r_dir_cn1 = client.get(
            "/api/v1/auth/users",
            headers=admin_hdr,
            params={"location_id": "loc_1111111111111111"},
        )
        assert r_dir_cn1.status_code == 200, r_dir_cn1.text
        cn1_usernames = {u["username"] for u in r_dir_cn1.json()["items"]}
        assert {"bm_anbinh", "staff_anbinh", "legacy_scoped_mgr"}.issubset(cn1_usernames)
        assert "bm_binhminh" not in cn1_usernames

        # Clear must_change_password for test users so API calls proceed cleanly
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            for uname in ("bm_anbinh", "bm_binhminh", "staff_anbinh", "legacy_scoped_mgr"):
                u = s.scalar(select(AuthUser).where(AuthUser.username == uname))
                assert u is not None
                u.must_change_password = False
            s.commit()

        bm1_token = _login_token(client, "bm_anbinh", "BranchMgr1#2026")
        bm1_hdr = _hdr(bm1_token)
        staff1_token = _login_token(client, "staff_anbinh", "BranchStf1#2026")
        staff1_hdr = _hdr(staff1_token)
        legacy_mgr_token = _login_token(client, "legacy_scoped_mgr", "LegacyMgr1#2026")
        legacy_mgr_hdr = _hdr(legacy_mgr_token)

        # Verify /auth/me permissions & assigned_locations
        me_bm1 = client.get("/api/v1/auth/me", headers=bm1_hdr)
        assert me_bm1.status_code == 200, me_bm1.text
        bm1_perms = set(me_bm1.json()["permissions"])
        assert {
            "dashboard:view",
            "finance:view_cost",
            "assistant:use",
            "branch_closing:submit",
            "branch_requests:create",
            "branch_users:manage_own",
        }.issubset(bm1_perms)
        forbidden_for_bm = {
            "users:manage",
            "org:manage",
            "sources:manage",
            "jobs:manage",
            "lakehouse:manage",
            "assistant:manage",
            "ops:view",
            "ops:manage",
            "audit:view",
            "audit:manage",
            "backup:manage",
            "identity:manage",
            "saas:view",
            "saas:manage",
            "branch_closing:review",
            "branch_requests:approve",
        }
        assert bm1_perms.isdisjoint(forbidden_for_bm)
        assert [loc["location_id"] for loc in me_bm1.json()["assigned_locations"]] == [
            "loc_1111111111111111"
        ]

        # Verify SCOPED legacy manager has system permissions stripped
        me_legacy = client.get("/api/v1/auth/me", headers=legacy_mgr_hdr)
        assert me_legacy.status_code == 200
        legacy_perms = set(me_legacy.json()["permissions"])
        assert legacy_perms.isdisjoint(
            {"org:manage", "sources:manage", "jobs:manage", "lakehouse:manage", "assistant:manage"}
        )

        # ------------------------------------------------------------------
        # 3. Happy paths: Daily Closing, 2-Level Request + Price Override, Own Staff
        # ------------------------------------------------------------------
        # 3a. Daily closing preview + submit by bm_anbinh
        r_prev = client.post(
            "/api/v1/branch-ops/closings/preview",
            headers=bm1_hdr,
            json={
                "location_id": "loc_1111111111111111",
                "closing_date": order_day.isoformat(),
            },
        )
        assert r_prev.status_code == 200, r_prev.text
        prev_body = r_prev.json()
        assert prev_body["system_orders_count"] == 1
        assert Decimal(prev_body["system_net_revenue_vnd"]) == Decimal("60000")
        assert Decimal(prev_body["system_cogs_vnd"]) == Decimal("40000")
        assert Decimal(prev_body["system_gross_profit_vnd"]) == Decimal("20000")

        r_close = client.post(
            "/api/v1/branch-ops/closings",
            headers=bm1_hdr,
            json={
                "location_id": "loc_1111111111111111",
                "closing_date": order_day.isoformat(),
                "declared_cash_vnd": "40000",
                "declared_transfer_vnd": "20000",
                "operational_notes": "Khớp toàn bộ doanh thu cuối ca.",
                "submit_now": True,
            },
        )
        assert r_close.status_code == 201, r_close.text
        closing_id = r_close.json()["closing_id"]
        assert r_close.json()["status"] == "SUBMITTED"
        assert Decimal(r_close.json()["variance_vnd"]) == Decimal("0")

        # Admin sees today status & verifies closing
        r_admin_closings = client.get(
            "/api/v1/branch-ops/closings",
            headers=admin_hdr,
            params={"closing_date": order_day.isoformat()},
        )
        assert r_admin_closings.status_code == 200, r_admin_closings.text
        status_by_loc = {
            row["location_id"]: row["status"]
            for row in r_admin_closings.json()["today_board"]
        }
        assert status_by_loc["loc_1111111111111111"] == "SUBMITTED"
        assert status_by_loc["loc_2222222222222222"] == "NOT_SUBMITTED"

        r_verify = client.post(
            f"/api/v1/branch-ops/closings/{closing_id}/review",
            headers=admin_hdr,
            json={"decision": "VERIFIED", "review_note": "Đã đối soát khớp sổ quỹ."},
        )
        assert r_verify.status_code == 200, r_verify.text
        assert r_verify.json()["status"] == "VERIFIED"

        # 3b. Operational request: LOCAL_PRICE_CHANGE + Admin approval creates BranchPriceOverride
        r_req = client.post(
            "/api/v1/branch-ops/requests",
            headers=bm1_hdr,
            json={
                "location_id": "loc_1111111111111111",
                "request_type": "LOCAL_PRICE_CHANGE",
                "title": "Điều chỉnh giá bán cục bộ Trà xanh 500ml",
                "reason_vi": "Cạnh tranh khuyến mãi khu vực An Bình cuối tuần.",
                "payload": {
                    "product_id": "SP-001",
                    "proposed_selling_price": "16500",
                    "effective_from": today.isoformat(),
                },
            },
        )
        assert r_req.status_code == 201, r_req.text
        req_body = r_req.json()
        req_id = req_body["request_id"]
        assert req_body["status"] == "PENDING_APPROVAL"
        assert req_body["payload"]["proposed_margin_pct"] is not None

        r_approve = client.post(
            f"/api/v1/branch-ops/requests/{req_id}/decide",
            headers=admin_hdr,
            json={"decision": "APPROVED", "decision_note": "Đồng ý áp dụng tại CN An Bình."},
        )
        assert r_approve.status_code == 200, r_approve.text
        assert r_approve.json()["status"] == "APPROVED"
        assert r_approve.json()["linked_artifact_type"] == "BRANCH_PRICE_OVERRIDE"

        # Re-deciding same request returns 409 idempotent guard
        r_dup_decide = client.post(
            f"/api/v1/branch-ops/requests/{req_id}/decide",
            headers=admin_hdr,
            json={"decision": "APPROVED", "decision_note": "Duplicate"},
        )
        assert r_dup_decide.status_code == 409, r_dup_decide.text

        # Verify BranchPriceOverride persisted AND master Product cost/price untouched!
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            ov = s.scalar(select(BranchPriceOverride))
            assert ov is not None
            assert ov.override_selling_price == Decimal("16500.00")
            master_p1 = s.scalar(select(Product).where(Product.external_product_id == "SP-001"))
            assert master_p1 is not None
            assert master_p1.selling_price == Decimal("15000.00")
            assert master_p1.cost_price == Decimal("10000.00")

        # 3c. Own-branch staff management by bm_anbinh
        r_new_stf = client.post(
            "/api/v1/branch-ops/staff",
            headers=bm1_hdr,
            json={
                "username": "staff_cn1_ca2",
                "display_name": "Nhân viên Ca 2",
                "temporary_password": "StaffCa2#2026",
                "location_id": "loc_1111111111111111",
            },
        )
        assert r_new_stf.status_code == 201, r_new_stf.text
        new_stf_id = r_new_stf.json()["id"]
        assert r_new_stf.json()["role"] == "branch_staff"

        r_list_stf = client.get("/api/v1/branch-ops/staff", headers=bm1_hdr)
        assert r_list_stf.status_code == 200
        assert {u["username"] for u in r_list_stf.json()["items"]} >= {
            "staff_anbinh",
            "staff_cn1_ca2",
        }

        r_patch_stf = client.patch(
            f"/api/v1/branch-ops/staff/{new_stf_id}",
            headers=bm1_hdr,
            json={"is_active": False},
        )
        assert r_patch_stf.status_code == 200
        assert r_patch_stf.json()["is_active"] is False

        # Own-branch permitted reads work cleanly
        assert (
            client.get(
                "/api/v1/sales/orders",
                headers=bm1_hdr,
                params={"location_id": "loc_1111111111111111"},
            ).status_code
            == 200
        )
        assert client.get(f"/api/v1/sales/orders/{cn1_order_pub}", headers=bm1_hdr).status_code == 200
        assert (
            client.get(
                "/api/v1/reports/preview",
                headers=bm1_hdr,
                params={"report_type": "daily_revenue", "location_id": "loc_1111111111111111"},
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/api/v1/recommendations/overview",
                headers=bm1_hdr,
                params={"location_id": "loc_1111111111111111"},
            ).status_code
            == 200
        )

        # ------------------------------------------------------------------
        # 4. FULL 403 SECURITY MATRIX — CROSS-BRANCH (bm_anbinh -> CN2)
        # ------------------------------------------------------------------
        cn2 = "loc_2222222222222222"
        cross_branch_checks = [
            ("GET", "/api/v1/products", {"params": {"location_id": cn2}}),
            ("GET", "/api/v1/sales/orders", {"params": {"location_id": cn2}}),
            ("GET", f"/api/v1/sales/orders/{cn2_order_pub}", {}),
            ("GET", "/api/v1/dashboard/summary", {"params": {"location_id": cn2}}),
            ("GET", "/api/v1/dashboard/revenue-trend", {"params": {"location_id": cn2}}),
            ("GET", "/api/v1/dashboard/branch-overview", {"params": {"location_id": cn2}}),
            ("GET", "/api/v1/analytics/overview", {"params": {"location_id": cn2}}),
            (
                "GET",
                "/api/v1/reports/preview",
                {"params": {"report_type": "daily_revenue", "location_id": cn2}},
            ),
            ("GET", "/api/v1/recommendations/overview", {"params": {"location_id": cn2}}),
            ("GET", "/api/v1/forecast/latest", {}),
            (
                "GET",
                "/api/v1/forecast/scoped/latest",
                {"params": {"scope_type": "location", "location_id": cn2}},
            ),
            ("GET", "/api/v1/branch-ops/closings", {"params": {"location_id": cn2}}),
            (
                "POST",
                "/api/v1/branch-ops/closings/preview",
                {"json": {"location_id": cn2, "closing_date": order_day.isoformat()}},
            ),
            (
                "POST",
                "/api/v1/branch-ops/closings",
                {
                    "json": {
                        "location_id": cn2,
                        "closing_date": order_day.isoformat(),
                        "declared_cash_vnd": "0",
                        "declared_transfer_vnd": "0",
                    }
                },
            ),
            ("GET", "/api/v1/branch-ops/requests", {"params": {"location_id": cn2}}),
            (
                "POST",
                "/api/v1/branch-ops/requests",
                {
                    "json": {
                        "location_id": cn2,
                        "request_type": "REPLENISHMENT_REQUEST",
                        "title": "Xin nhập chéo chi nhánh",
                        "reason_vi": "Thử vượt phạm vi sang Bình Minh.",
                        "payload": {"requested_quantity": 10},
                    }
                },
            ),
            (
                "POST",
                "/api/v1/ai/insights",
                {
                    "json": {
                        "question": "Doanh thu chi nhánh Bình Minh thế nào?",
                        "location_id": cn2,
                    }
                },
            ),
        ]
        for method, path, kwargs in cross_branch_checks:
            resp = client.request(method, path, headers=bm1_hdr, **kwargs)
            assert resp.status_code == 403, (
                f"Expected 403 for bm_anbinh {method} {path}, got {resp.status_code}: {resp.text}"
            )

        # AI Conversational BI cross-branch checks (/ai/conversations & /ai/chat)
        conv_cross = client.post(
            "/api/v1/ai/conversations",
            headers=bm1_hdr,
            json={"title": "Kiểm tra phân quyền", "scope": {"location_id": cn2}},
        )
        assert conv_cross.status_code == 403, conv_cross.text

        chat_cross = client.post(
            "/api/v1/ai/chat",
            headers=bm1_hdr,
            json={
                "question": "Tóm tắt doanh thu chi nhánh Bình Minh giúp tôi",
                "scope_override": {"location_id": cn2},
            },
        )
        assert chat_cross.status_code == 403, chat_cross.text

        # ------------------------------------------------------------------
        # 5. FULL 403 SECURITY MATRIX — SYSTEM ADMIN BOUNDARY (bm_anbinh)
        # ------------------------------------------------------------------
        admin_only_checks = [
            (
                "POST",
                "/api/v1/org/locations",
                {
                    "json": {
                        "location_code": "CN-NEW",
                        "location_name": "Chi nhánh tự mở",
                        "location_type": "STORE",
                    }
                },
            ),
            ("GET", "/api/v1/ops/overview", {}),
            ("GET", "/api/v1/audit/workspace", {}),
            ("GET", "/api/v1/auth/users", {}),
            (
                "POST",
                "/api/v1/auth/users",
                {
                    "json": {
                        "username": "hack_admin",
                        "display_name": "Hack",
                        "role": "admin",
                        "temporary_password": "HackPass#2026",
                    }
                },
            ),
            ("GET", "/api/v1/ai/llmops/workspace", {}),
            (
                "POST",
                f"/api/v1/branch-ops/closings/{closing_id}/review",
                {"json": {"decision": "VERIFIED"}},
            ),
            (
                "POST",
                f"/api/v1/branch-ops/requests/{req_id}/decide",
                {"json": {"decision": "APPROVED"}},
            ),
            # Escalation via /branch-ops/staff
            (
                "POST",
                "/api/v1/branch-ops/staff",
                {
                    "json": {
                        "username": "escalate_admin",
                        "display_name": "Escalate",
                        "temporary_password": "Escalate#2026",
                        "location_id": "loc_1111111111111111",
                        "role": "admin",
                    }
                },
            ),
            (
                "POST",
                "/api/v1/branch-ops/staff",
                {
                    "json": {
                        "username": "escalate_bm",
                        "display_name": "Escalate BM",
                        "temporary_password": "Escalate#2026",
                        "location_id": "loc_1111111111111111",
                        "role": "branch_manager",
                    }
                },
            ),
            (
                "POST",
                "/api/v1/branch-ops/staff",
                {
                    "json": {
                        "username": "cross_branch_stf",
                        "display_name": "Cross Branch",
                        "temporary_password": "CrossStf#2026",
                        "location_id": cn2,
                        "role": "branch_staff",
                    }
                },
            ),
            (
                "PATCH",
                f"/api/v1/branch-ops/staff/{bm2_user_id}",
                {"json": {"is_active": False}},
            ),
        ]
        for method, path, kwargs in admin_only_checks:
            resp = client.request(method, path, headers=bm1_hdr, **kwargs)
            assert resp.status_code == 403, (
                f"Expected 403 for bm_anbinh {method} {path}, got {resp.status_code}: {resp.text}"
            )

        # ------------------------------------------------------------------
        # 6. BRANCH STAFF BOUNDARY (staff_anbinh): hidden cost_price + 403 ops
        # ------------------------------------------------------------------
        r_stf_prods = client.get("/api/v1/products", headers=staff1_hdr)
        assert r_stf_prods.status_code == 200, r_stf_prods.text
        stf_prods_body = r_stf_prods.json()
        assert stf_prods_body["summary"]["cost_visibility"] == "RESTRICTED"
        assert len(stf_prods_body["items"]) >= 2
        for item in stf_prods_body["items"]:
            assert item["cost_price"] is None
            assert item["unit_profit"] is None
            assert item["gross_margin_pct"] is None

        staff_forbidden = [
            (
                "POST",
                "/api/v1/branch-ops/closings",
                {
                    "json": {
                        "location_id": "loc_1111111111111111",
                        "closing_date": today.isoformat(),
                        "declared_cash_vnd": "0",
                        "declared_transfer_vnd": "0",
                    }
                },
            ),
            (
                "POST",
                "/api/v1/branch-ops/requests",
                {
                    "json": {
                        "location_id": "loc_1111111111111111",
                        "request_type": "REPLENISHMENT_REQUEST",
                        "title": "Nhân viên xin nhập",
                        "reason_vi": "Thử gửi đề xuất",
                        "payload": {"requested_quantity": 5},
                    }
                },
            ),
            ("GET", "/api/v1/ai/status", {}),
            ("POST", "/api/v1/ai/insights", {"json": {"question": "Doanh thu hôm nay?"}}),
            ("GET", "/api/v1/reports/preview", {"params": {"report_type": "daily_revenue"}}),
        ]
        for method, path, kwargs in staff_forbidden:
            resp = client.request(method, path, headers=staff1_hdr, **kwargs)
            assert resp.status_code == 403, (
                f"Expected 403 for staff_anbinh {method} {path}, got {resp.status_code}: {resp.text}"
            )

        # ------------------------------------------------------------------
        # 7. SESSION REVOCATION (401) ON ADMIN BRANCH REASSIGNMENT
        # ------------------------------------------------------------------
        r_reassign = client.patch(
            f"/api/v1/auth/users/{bm1_user_id}",
            headers=admin_hdr,
            json={"location_ids": [cn2]},
        )
        assert r_reassign.status_code == 200, r_reassign.text
        assert [loc["location_id"] for loc in r_reassign.json()["assigned_locations"]] == [cn2]

        # Old token must immediately receive 401
        r_old_tok = client.get("/api/v1/auth/me", headers=bm1_hdr)
        assert r_old_tok.status_code == 401, r_old_tok.text

        # Re-login gets CN2 scope; CN2 now allowed, CN1 now 403!
        bm1_new_token = _login_token(client, "bm_anbinh", "BranchMgr1#2026")
        bm1_new_hdr = _hdr(bm1_new_token)
        assert (
            client.get(
                "/api/v1/sales/orders",
                headers=bm1_new_hdr,
                params={"location_id": cn2},
            ).status_code
            == 200
        )
        assert (
            client.get(
                "/api/v1/sales/orders",
                headers=bm1_new_hdr,
                params={"location_id": "loc_1111111111111111"},
            ).status_code
            == 403
        )

        # Verify CentralAuditEvents logged across provisioning, closings, requests & reassignment
        with Session(engine) as s:
            s.execute(text(f'SET search_path TO "{sales_pg_env.schema_name}"'))
            audit_actions = set(s.scalars(select(CentralAuditEvent.event_action)).all())
            assert {
                "USER_CREATED",
                "USER_UPDATED",
                "BRANCH_DAILY_CLOSING_SUBMITTED",
                "BRANCH_DAILY_CLOSING_REVIEWED",
                "BRANCH_REQUEST_CREATED",
                "BRANCH_REQUEST_DECIDED",
                "BRANCH_STAFF_CREATED",
                "BRANCH_STAFF_UPDATED",
            }.issubset(audit_actions) or {
                "USER_CREATED",
                "USER_UPDATED",
                "BRANCH_STAFF_CREATED",
                "BRANCH_STAFF_UPDATED",
            }.issubset(audit_actions)
            assert any("CLOSING" in a for a in audit_actions)
            assert any("REQUEST" in a for a in audit_actions)
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
