"""Tests for the 4 real-time operational AI tools, natural Vietnamese routing, and RBAC/PII isolation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
from pathlib import Path
import secrets

import pytest

from app.ai.conversational_schemas import AssistantScopeState
from app.ai.tools import (
    AllowlistedToolExecutor,
    ToolExecutionBundle,
    plan_initial_tool_calls,
)
from app.ai.verifier import evaluate_pre_generation_abstain
from app.core.business_time import vietnam_today
from app.core.config import Settings
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import ROLE_PERMISSIONS, AuthUserPublic
from app.modules.auth.service import hash_password
from app.modules.commerce.models import (
    CommerceOrder,
    CommerceOrderServiceReview,
    StorefrontCustomerAccount,
)
from app.modules.cskh.models import CskhConversation
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockBalance
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product, ProductCategory
from app.modules.purchasing.models import GoodsReceipt, PurchaseOrder, Supplier
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from tests.sales.test_sales_postgres_integration import SalesPgTestContext, sales_pg_env  # noqa: F401


def _auth_pub(
    user_id: int,
    username: str,
    role: str,
    *,
    is_admin: bool = False,
    location_access_mode: str = "ALL_LOCATIONS",
    extra_remove_perms: set[str] | None = None,
) -> AuthUserPublic:
    perms = [p for p in ROLE_PERMISSIONS[role] if not extra_remove_perms or p not in extra_remove_perms]
    return AuthUserPublic(
        id=user_id,
        username=username,
        display_name=username,
        role=role,  # type: ignore[arg-type]
        is_admin=is_admin,
        location_access_mode=location_access_mode,  # type: ignore[arg-type]
        is_active=True,
        must_change_password=False,
        permissions=perms,
    )


@pytest.mark.parametrize(
    ("question", "expected_tool"),
    [
        ("hôm nay bán được cái gì nhiều nhất", "query_live_sales_and_products_snapshot"),
        ("hom nay ban duoc cai gi nhieu nhat", "query_live_sales_and_products_snapshot"),
        ("món nào bán chạy nhất hôm nay?", "query_live_sales_and_products_snapshot"),
        ("hàng nào bán chậm nhất tuần qua?", "query_live_sales_and_products_snapshot"),
        ("sữa tươi Vinamilk còn tồn bao nhiêu?", "query_live_inventory_and_product_lookup"),
        ("lô hàng nào sắp hết hạn cận date?", "query_live_inventory_and_product_lookup"),
        ("dòng tiền hôm nay thu chi thế nào?", "query_purchasing_and_cashflow_overview"),
        ("công nợ nhà cung cấp còn phải trả bao nhiêu?", "query_purchasing_and_cashflow_overview"),
        ("đơn online đang giao bao nhiêu, khách đánh giá mấy sao?", "query_online_orders_reviews_and_cskh"),
        ("có phiếu CSKH nào đang mở cần xử lý không?", "query_online_orders_reviews_and_cskh"),
        ("hôm nay cửa hàng tình hình ra sao?", "query_live_sales_and_products_snapshot"),
    ],
)
def test_natural_vietnamese_questions_route_to_live_tools(question: str, expected_tool: str) -> None:
    planned = [
        inv.tool_name
        for inv in plan_initial_tool_calls(
            question=question,
            scope=AssistantScopeState(),
            origin_surface="assistant",
        )
    ]
    assert expected_tool in planned, f"Expected {expected_tool} in {planned} for question={question!r}"


def test_verifier_unlocks_purchasing_only_with_cost_evidence() -> None:
    q = "Công nợ nhà cung cấp hiện còn bao nhiêu?"
    blocked = evaluate_pre_generation_abstain(q, has_profit_evidence=False, has_purchasing_evidence=False)
    assert blocked.should_abstain is True
    assert blocked.abstain_code == "DOMAIN_NOT_AVAILABLE"

    allowed = evaluate_pre_generation_abstain(q, has_profit_evidence=True, has_purchasing_evidence=True)
    assert allowed.should_abstain is False

    # True out-of-ledger domains (lợi nhuận ròng / tiền lương / ROAS) remain strictly blocked
    net_profit = evaluate_pre_generation_abstain(
        "Lợi nhuận ròng sau khi trừ chi phí mặt bằng và lương nhân viên là bao nhiêu?",
        has_profit_evidence=True,
        has_purchasing_evidence=True,
    )
    assert net_profit.should_abstain is True
    assert net_profit.abstain_code == "DOMAIN_NOT_AVAILABLE"


@pytest.mark.postgres_integration
def test_live_ops_tools_end_to_end_with_rbac_branch_and_pii_isolation(
    tmp_path: Path,
    sales_pg_env: SalesPgTestContext,  # noqa: F811
) -> None:
    ns = f"ns_ai_omni_{secrets.token_hex(4)}"
    today = vietnam_today()
    now = datetime.now(timezone.utc)
    settings = Settings(
        data_source_path=tmp_path / "unused.csv",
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

    with session_scope(settings) as s:
        u_admin = AuthUser(
            username="omni_admin",
            display_name="Admin Chuỗi",
            password_hash=hash_password("TestPass#2026"),
            role="admin",
            is_admin=True,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        u_mgr1 = AuthUser(
            username="omni_mgr1",
            display_name="QL Phố Xốm",
            password_hash=hash_password("TestPass#2026"),
            role="branch_manager",
            is_admin=False,
            is_active=True,
            location_access_mode="SCOPED",
            must_change_password=False,
        )
        u_nocost = AuthUser(
            username="omni_nocost",
            display_name="Nhân viên phân tích",
            password_hash=hash_password("TestPass#2026"),
            role="analyst",
            is_admin=False,
            is_active=True,
            location_access_mode="ALL_LOCATIONS",
            must_change_password=False,
        )
        loc1 = OrgLocation(
            public_id="loc_omni_1",
            source_namespace=ns,
            location_code="HN01",
            location_name="Cơ sở Phố Xốm",
            location_type="STORE",
            status="ACTIVE",
        )
        loc2 = OrgLocation(
            public_id="loc_omni_2",
            source_namespace=ns,
            location_code="HN02",
            location_name="Cơ sở Cầu Giấy",
            location_type="STORE",
            status="ACTIVE",
        )
        cat = ProductCategory(
            source_namespace=ns,
            name="Sữa & Đồ uống",
            normalized_name="sua & do uong",
            is_active=True,
        )
        s.add_all([u_admin, u_mgr1, u_nocost, loc1, loc2, cat])
        s.flush()

        s.add(
            UserLocationMembership(
                user_id=u_mgr1.id,
                location_id=loc1.id,
                source_namespace=ns,
                is_active=True,
            )
        )

        p_high_rev = Product(
            public_id="prd_omni_1",
            source_namespace=ns,
            external_product_id="SKU-OMNI-1",
            product_code="SP9001",
            product_name="Hộp quà sữa hạt cao cấp",
            brand_name="TH True",
            search_text_normalized="hop qua sua hat cao cap th true",
            category_id=cat.id,
            unit="Hộp",
            selling_price=Decimal("500000"),
            cost_price=Decimal("320000"),
            reorder_point=5,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        p_high_qty = Product(
            public_id="prd_omni_2",
            source_namespace=ns,
            external_product_id="SKU-OMNI-2",
            product_code="SP9002",
            product_name="Sữa tươi Vinamilk 180ml",
            brand_name="Vinamilk",
            search_text_normalized="sua tuoi vinamilk 180ml",
            category_id=cat.id,
            unit="Hộp",
            selling_price=Decimal("10000"),
            cost_price=Decimal("7000"),
            reorder_point=10,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
        )
        s.add_all([p_high_rev, p_high_qty])
        s.flush()

        batch = SalesImportBatch(
            public_id="sb_omni_1",
            source_namespace=ns,
            source_profile="demo_retail",
            data_classification="DEMO_SYNTHETIC_DATA",
            currency="VND",
            original_filename="omni_seed.csv",
            file_checksum_sha256="a" * 64,
            file_size_bytes=128,
            raw_artifact_relpath="omni_seed.csv",
            import_status="COMMITTED",
            created_by_user_id=u_admin.id,
        )
        s.add(batch)
        s.flush()

        # Live today's sales: Loc 1 sells 2 Hộp quà (1,000,000đ) + 30 Sữa tươi (300,000đ);
        # Loc 2 sells 5 Hộp quà (2,500,000đ) — must be hidden from u_mgr1!
        so1 = SalesOrder(
            public_id="so_omni_1",
            source_namespace=ns,
            external_order_id="ORD-LIVE-SECRET-1",
            order_date=today,
            channel="POS",
            location_id=loc1.id,
            branch_attribution_basis="EXPLICIT_ORDER",
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
            item_count=2,
            total_revenue=Decimal("1300000"),
            total_quantity=32,
            content_hash_sha256="b" * 64,
            import_batch_id=batch.id,
        )
        so2 = SalesOrder(
            public_id="so_omni_2",
            source_namespace=ns,
            external_order_id="ORD-LIVE-SECRET-2",
            order_date=today,
            channel="ONLINE_STOREFRONT",
            location_id=loc2.id,
            branch_attribution_basis="EXPLICIT_ORDER",
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
            item_count=1,
            total_revenue=Decimal("2500000"),
            total_quantity=5,
            content_hash_sha256="c" * 64,
            import_batch_id=batch.id,
        )
        s.add_all([so1, so2])
        s.flush()
        s.add_all(
            [
                SalesOrderItem(
                    order_id=so1.id,
                    product_id="SKU-OMNI-1",
                    product_name="Hộp quà sữa hạt cao cấp",
                    category="Sữa & Đồ uống",
                    quantity=2,
                    unit_price=Decimal("500000"),
                    line_revenue=Decimal("1000000"),
                    line_cogs=Decimal("640000"),
                    source_row_number=2,
                ),
                SalesOrderItem(
                    order_id=so1.id,
                    product_id="SKU-OMNI-2",
                    product_name="Sữa tươi Vinamilk 180ml",
                    category="Sữa & Đồ uống",
                    quantity=30,
                    unit_price=Decimal("10000"),
                    line_revenue=Decimal("300000"),
                    line_cogs=Decimal("210000"),
                    source_row_number=3,
                ),
                SalesOrderItem(
                    order_id=so2.id,
                    product_id="SKU-OMNI-1",
                    product_name="Hộp quà sữa hạt cao cấp",
                    category="Sữa & Đồ uống",
                    quantity=5,
                    unit_price=Decimal("500000"),
                    line_revenue=Decimal("2500000"),
                    line_cogs=Decimal("1600000"),
                    source_row_number=4,
                ),
            ]
        )

        # Stock balances + near-expiry lot
        s.add_all(
            [
                StockBalance(
                    source_namespace=ns,
                    location_id=loc1.id,
                    product_id=p_high_qty.id,
                    opening_quantity=40,
                    posted_movements_net=0,
                    on_hand_quantity=40,
                    reserved_quantity=2,
                    verified_costed_quantity=40,
                    verified_cost_pool_amount=Decimal("280000"),
                    latest_verified_unit_cost=Decimal("7000"),
                    reorder_level=15,
                ),
                StockBalance(
                    source_namespace=ns,
                    location_id=loc2.id,
                    product_id=p_high_qty.id,
                    opening_quantity=0,
                    posted_movements_net=0,
                    on_hand_quantity=0,
                    reserved_quantity=0,
                    reorder_level=15,
                ),
                InventoryLot(
                    public_id="lot_omni_1",
                    source_namespace=ns,
                    location_id=loc1.id,
                    product_id=p_high_qty.id,
                    lot_code="LOT-NEAR-01",
                    received_date=today - timedelta(days=5),
                    expiry_date=today + timedelta(days=7),
                    initial_quantity=12,
                    remaining_quantity=12,
                    status="ACTIVE",
                ),
            ]
        )

        # Supplier + PO + GoodsReceipt with unpaid payable
        sup = Supplier(
            public_id="sup_omni_1",
            source_namespace=ns,
            supplier_code="NCC-VNM",
            supplier_name="Nhà phân phối Sữa Miền Bắc",
            default_lead_time_days=2,
            status="ACTIVE",
        )
        s.add(sup)
        s.flush()
        po = PurchaseOrder(
            public_id="po_omni_1",
            source_namespace=ns,
            po_code="PO-OMNI-001",
            supplier_id=sup.id,
            destination_location_id=loc1.id,
            status="RECEIVED",
            order_date=today,
            expected_delivery_date=today + timedelta(days=2),
            payment_settlement_status="PARTIALLY_PAID",
            total_ordered_amount=Decimal("1000000"),
            total_received_actual_amount=Decimal("1000000"),
            created_by_user_id=u_admin.id,
        )
        s.add(po)
        s.flush()
        s.add(
            GoodsReceipt(
                public_id="grn_omni_1",
                source_namespace=ns,
                receipt_code="PNM-OMNI-001",
                purchase_order_id=po.id,
                supplier_id=sup.id,
                destination_location_id=loc1.id,
                status="POSTED",
                total_accepted_base_qty=100,
                total_actual_cost_amount=Decimal("1000000"),
                payment_settlement_status="PARTIALLY_PAID",
                paid_amount_vnd=Decimal("400000"),
                received_by_user_id=u_admin.id,
                received_at=now,
            )
        )

        # Online order + service review + CSKH ticket containing customer PII (must NEVER appear in AI output!)
        cust = StorefrontCustomerAccount(
            public_id="cust_omni_1",
            source_namespace=ns,
            email_normalized="secret.customer@private.vn",
            password_hash=hash_password("CustPass#2026"),
            full_name="Nguyễn Văn Bí Mật",
            phone_normalized="0988777666",
            status="ACTIVE",
            created_at=now,
            updated_at=now,
        )
        s.add(cust)
        s.flush()
        corder = CommerceOrder(
            public_id="cord_omni_1",
            order_code="DH-SECRET-999",
            source_namespace=ns,
            customer_account_id=cust.id,
            fulfilling_location_id=loc1.id,
            fulfillment_mode="DELIVERY",
            order_status="PAID",
            payment_status="PAID",
            fulfillment_status="HANDED_TO_CARRIER",
            subtotal_vnd=Decimal("500000"),
            total_payable_vnd=Decimal("500000"),
            paid_amount_vnd=Decimal("500000"),
            idempotency_key="idemp_omni_1",
            created_at=now,
            updated_at=now,
        )
        s.add(corder)
        s.flush()
        s.add(
            CommerceOrderServiceReview(
                public_id="osrv_omni_1",
                source_namespace=ns,
                order_id=corder.id,
                customer_account_id=cust.id,
                location_id=loc1.id,
                overall_service_rating=5,
                packaging_rating=5,
                delivery_speed_rating=4,
                created_at=now,
                updated_at=now,
            )
        )
        s.add(
            CskhConversation(
                public_id="cskh_omni_1",
                source_namespace=ns,
                customer_account_id=cust.id,
                location_id=loc1.id,
                order_id=corder.id,
                subject="Hỏi lịch giao hàng bí mật",
                contact_phone="0988777666",
                ticket_status="OPEN",
                priority="URGENT",
                staff_unread_count=2,
                last_message_at=now,
                created_at=now,
                updated_at=now,
            )
        )

        admin_pub = _auth_pub(u_admin.id, u_admin.username, "admin", is_admin=True)
        mgr1_pub = _auth_pub(u_mgr1.id, u_mgr1.username, "branch_manager", location_access_mode="SCOPED")
        nocost_pub = _auth_pub(
            u_nocost.id,
            u_nocost.username,
            "analyst",
            extra_remove_perms={"finance:view_cost"},
        )
        s.commit()

    # 1. Admin runs all 4 new tools -> gets complete accurate live facts with ZERO PII!
    admin_exec = AllowlistedToolExecutor(settings=settings, current_user=admin_pub)
    admin_bundle = ToolExecutionBundle(max_calls=5)
    a1 = admin_exec.execute_call(
        admin_bundle,
        tool_name="query_live_sales_and_products_snapshot",
        raw_arguments={"start_date": today, "end_date": today},
    )
    a2 = admin_exec.execute_call(
        admin_bundle,
        tool_name="query_live_inventory_and_product_lookup",
        raw_arguments={"search_query": "sữa tươi Vinamilk còn tồn bao nhiêu"},
    )
    a3 = admin_exec.execute_call(
        admin_bundle,
        tool_name="query_purchasing_and_cashflow_overview",
        raw_arguments={"start_date": today, "end_date": today},
    )
    a4 = admin_exec.execute_call(
        admin_bundle,
        tool_name="query_online_orders_reviews_and_cskh",
        raw_arguments={"start_date": today, "end_date": today},
    )
    assert all(a.status == "SUCCEEDED" for a in (a1, a2, a3, a4)), [a.model_dump() for a in (a1, a2, a3, a4)]

    sales_fact = admin_bundle.facts_payloads[0]
    assert sales_fact["tong_quan"]["doanh_thu_thuan_vnd"] == 3_800_000
    assert sales_fact["ban_chay_nhat_theo_doanh_thu"][0]["ten_mat_hang"] == "Hộp quà sữa hạt cao cấp"
    assert sales_fact["ban_nhieu_nhat_theo_so_luong"][0]["ten_mat_hang"] == "Sữa tươi Vinamilk 180ml"
    assert sales_fact["ban_nhieu_nhat_theo_so_luong"][0]["so_luong_ban"] == 30

    inv_fact = admin_bundle.facts_payloads[1]
    assert any("Vinamilk" in m["ten_mat_hang"] for m in inv_fact["ket_qua_tim_mat_hang_theo_cau_hoi"])
    assert len(inv_fact["lo_hang_sap_het_han_30_ngay"]) == 1
    assert inv_fact["lo_hang_sap_het_han_30_ngay"][0]["so_luong_lo"] == 12

    cf_fact = admin_bundle.facts_payloads[2]
    assert cf_fact["cong_no_va_nhap_hang"]["tong_cong_no_phai_tra"] == "600.000 ₫"
    assert cf_fact["nha_cung_cap_noi_bat"][0]["nha_cung_cap"] == "Nhà phân phối Sữa Miền Bắc"

    online_fact = admin_bundle.facts_payloads[3]
    assert online_fact["tien_do_xu_ly_don_hien_tai"]["dang_giao_hang"] == 1
    assert online_fact["danh_gia_khach_hang"]["diem_sao_dich_vu_trung_binh"] == 5.0
    assert online_fact["ho_tro_khach_hang_cskh"]["phieu_uu_tien_cao_khan"] == 1

    # Strict zero-PII check across ALL emitted payloads!
    serialized_all = json.dumps(admin_bundle.facts_payloads, ensure_ascii=False)
    for forbidden in ("0988777666", "secret.customer@private.vn", "Nguyễn Văn Bí Mật", "DH-SECRET-999", "ORD-LIVE-SECRET"):
        assert forbidden not in serialized_all, f"PII/secret leaked: {forbidden}"

    # 2. Scoped branch manager ONLY sees Cơ sở Phố Xốm (1,300,000đ), NEVER Cơ sở Cầu Giấy (2,500,000đ)!
    mgr_exec = AllowlistedToolExecutor(settings=settings, current_user=mgr1_pub)
    mgr_bundle = ToolExecutionBundle(max_calls=5)
    m1 = mgr_exec.execute_call(
        mgr_bundle,
        tool_name="query_live_sales_and_products_snapshot",
        raw_arguments={"start_date": today, "end_date": today},
    )
    assert m1.status == "SUCCEEDED"
    assert mgr_bundle.facts_payloads[0]["tong_quan"]["doanh_thu_thuan_vnd"] == 1_300_000
    assert "Cầu Giấy" not in json.dumps(mgr_bundle.facts_payloads[0], ensure_ascii=False)

    # 3. Account without finance:view_cost is DENIED cashflow/purchasing tool and sees ZERO gross profit/cost!
    nc_exec = AllowlistedToolExecutor(settings=settings, current_user=nocost_pub)
    nc_bundle = ToolExecutionBundle(max_calls=5)
    nc_cf = nc_exec.execute_call(
        nc_bundle,
        tool_name="query_purchasing_and_cashflow_overview",
        raw_arguments={"start_date": today, "end_date": today},
    )
    assert nc_cf.status == "ACCESS_DENIED"
    nc_sales = nc_exec.execute_call(
        nc_bundle,
        tool_name="query_live_sales_and_products_snapshot",
        raw_arguments={"start_date": today, "end_date": today},
    )
    assert nc_sales.status == "SUCCEEDED"
    assert "lai_gop" not in nc_bundle.facts_payloads[0]["tong_quan"]
