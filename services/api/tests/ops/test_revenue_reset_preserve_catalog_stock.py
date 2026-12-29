"""Comprehensive real-PostgreSQL & DuckDB tests for atomic revenue reset, preservation, and rollback."""

from __future__ import annotations

from collections.abc import Iterator
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import secrets
import sys

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, pool, select, text
from sqlalchemy.engine import Engine

from app.core.config import Settings, get_settings
from app.data_pipeline.aggregation.gold import build_and_publish_gold
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.ingestion.bronze import ingest_csv_to_bronze
from app.data_pipeline.transformation.silver import transform_bronze_to_silver
from app.db.session import dispose_cached_engines, session_scope
from app.main import app
from app.ai.llmops_models import AiPromptVersion, AiResponseCache
from app.ai.models import AiConversation, AiConversationMessage
from app.modules.alerts.models import AlertEvent
from app.modules.analytics.models import ReportExportRun
from app.modules.anomalies.models import AnomalyDetectorRun
from app.modules.auth.service import bootstrap_admin_user
from app.modules.commerce.customer_auth import register_customer_account
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceOrder,
    CommerceOrderItem,
    CommercePaymentAttempt,
    CommerceProductMedia,
    CommerceProductProfile,
    CommerceStockReservation,
    CommerceStoreConfig,
)
from app.modules.commerce.search_utils import SUGGEST_SEARCH_CACHE
from app.modules.cskh.models import CskhConversation, CskhMessage
from app.modules.inventory.models import StockBalance, StockLedgerEntry
from app.modules.marketing.models import (
    MarketingCampaign,
    MarketingCampaignLocation,
    MarketingCampaignTarget,
)
from app.modules.ops.revenue_reset import (
    apply_revenue_reset,
    capture_preservation_bundle,
    inspect_revenue_state,
    preview_revenue_reset,
    rollback_revenue_reset,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import (
    InventoryItem,
    Product,
    ProductCategory,
    ProductPriceAudit,
    ProductVariant,
)
from app.modules.sales.models import (
    OperationalSaleCollection,
    OperationalSaleLine,
    OperationalSaleOrder,
    SalesImportBatch,
    SalesOrder,
    SalesOrderItem,
    SalesPublishState,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from tests.auth.pg_test_guard import (
    OwnedSchemaRegistry,
    build_schema_scoped_dsn,
    create_owned_test_schema,
    drop_owned_test_schema,
    validate_test_database_url,
)

_API_DIR = Path(__file__).resolve().parents[2]
_REPO_ROOT = _API_DIR.parents[1]
if str(_REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "scripts"))

from reconcile_inventory import run_reconciliation  # type: ignore[import-not-found]  # noqa: E402


@dataclass
class RevenueResetTestEnv:
    settings: Settings
    client: TestClient
    engine: Engine
    schema_name: str
    source_namespace: str
    other_namespace: str
    admin_headers: dict[str, str]
    backup_root: Path
    loc_a_id: int
    loc_a_pub: str
    prod_id: int
    prod_sku: str
    cskh_conv_id: int
    inv_alert_id: int
    inv_report_id: int


def _make_alembic_config(connection, target_schema: str, dsn: str) -> Config:
    cfg = Config(str(_API_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_API_DIR / "migrations"))
    cfg.attributes["skip_logging_config"] = True
    cfg.attributes["connection"] = connection
    cfg.attributes["target_schema"] = target_schema
    cfg.attributes["database_url"] = dsn
    return cfg


@pytest.fixture
def reset_env(tmp_path: Path) -> Iterator[RevenueResetTestEnv]:
    raw_test_url = os.getenv("TEST_DATABASE_URL", "").strip()
    if not raw_test_url:
        pytest.fail("TEST_DATABASE_URL is required for real PostgreSQL revenue reset tests.")

    target = validate_test_database_url(raw_test_url, raw_app_url=os.getenv("DATABASE_URL", ""))
    run_id = secrets.token_hex(6)
    registry = OwnedSchemaRegistry()
    admin_engine = create_engine(target.dsn, poolclass=pool.NullPool, future=True)
    schema_name: str | None = None
    prev_overrides = app.dependency_overrides.copy()

    try:
        with admin_engine.connect() as conn:
            schema_name = create_owned_test_schema(
                conn,
                target=target,
                registry=registry,
                run_id=run_id,
                prefix="sales_test_",
            )
            command.upgrade(_make_alembic_config(conn, schema_name, target.dsn), "head")
            conn.commit()

        scoped_dsn = build_schema_scoped_dsn(target.dsn, schema_name)
        models_dir = tmp_path / "models"
        models_dir.mkdir(parents=True, exist_ok=True)
        settings = Settings(
            database_url=scoped_dsn,
            lakehouse_dir=tmp_path / "lakehouse",
            metadata_dir=tmp_path / "metadata",
            forecast_models_dir=models_dir,
            analytics_source_mode="gold",
            messaging_storage_dir=tmp_path / "messaging",
            commerce_storage_dir=tmp_path / "commerce",
            cskh_storage_dir=tmp_path / "cskh",
            sales_worker_enabled=False,
            platform_job_worker_enabled=False,
            commerce_worker_enabled=False,
            source_secret_key="RevenueResetTestKeyForSecretEncryption0123456789AB=",
            storefront_app_origin="http://127.0.0.1:3100",
        )
        ns = resolve_sales_source_profile(settings).source_namespace
        other_ns = "isolated_other_tenant_v1"
        now = datetime.now(timezone.utc)

        with session_scope(settings) as s:
            admin, _ = bootstrap_admin_user(
                s,
                username="reset_admin",
                password="ResetAdminPassword!123",
                display_name="Quản trị viên",
            )
            admin.must_change_password = False
            s.flush()

            # Primary namespace branch, category, product, variant, profile, media, campaign, stock, ledger
            loc_a = OrgLocation(
                public_id=f"loc_{secrets.token_hex(8)}",
                source_namespace=ns,
                location_code="HN01",
                location_name="Cửa hàng Hoàn Kiếm",
                location_type="STORE",
                region_name="Hà Nội",
                address="10 Đinh Tiên Hoàng, Hoàn Kiếm, Hà Nội",
                status="ACTIVE",
                is_system_unknown=False,
                created_at=now,
                updated_at=now,
            )
            loc_other = OrgLocation(
                public_id=f"loc_{secrets.token_hex(8)}",
                source_namespace=other_ns,
                location_code="SG01",
                location_name="Cửa hàng Quận 1",
                location_type="STORE",
                region_name="TP. Hồ Chí Minh",
                address="12 Nguyễn Huệ, Quận 1",
                status="ACTIVE",
                is_system_unknown=False,
                created_at=now,
                updated_at=now,
            )
            s.add_all([loc_a, loc_other])
            s.flush()

            s.add(
                CommerceStoreConfig(
                    source_namespace=ns,
                    location_id=loc_a.id,
                    is_online_enabled=True,
                    accepting_new_orders=True,
                    pickup_enabled=True,
                    delivery_enabled=True,
                    open_time_hhmm="08:00",
                    close_time_hhmm="22:00",
                    order_cutoff_hhmm="23:59",
                    prep_time_minutes=30,
                    pickup_hold_hours=48,
                    max_daily_online_orders=100,
                    base_shipping_fee_vnd=Decimal("15000"),
                    delivery_districts_json='["Hoàn Kiếm"]',
                    created_at=now,
                    updated_at=now,
                )
            )

            cat = ProductCategory(
                public_id=f"cat_{secrets.token_hex(8)}",
                source_namespace=ns,
                name="Đồ uống",
                normalized_name="do uong",
                is_active=True,
                sort_order=1,
                created_at=now,
                updated_at=now,
            )
            cat_other = ProductCategory(
                public_id=f"cat_{secrets.token_hex(8)}",
                source_namespace=other_ns,
                name="Ngành hàng khác",
                normalized_name="nganh hang khac",
                is_active=True,
                sort_order=1,
                created_at=now,
                updated_at=now,
            )
            s.add_all([cat, cat_other])
            s.flush()

            prod = Product(
                public_id=f"prd_{secrets.token_hex(8)}",
                source_namespace=ns,
                external_product_id="SKU-MILK-01",
                barcode="8930000001118",
                product_name="Sữa tươi tiệt trùng 1L",
                category_id=cat.id,
                brand_name="Vinamilk",
                unit="Hộp",
                pack_spec="1L",
                selling_price=Decimal("36000.00"),
                cost_price=Decimal("28000.00"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
                created_by_user_id=admin.id,
                updated_by_user_id=admin.id,
                created_at=now,
                updated_at=now,
            )
            prod_other = Product(
                public_id=f"prd_{secrets.token_hex(8)}",
                source_namespace=other_ns,
                external_product_id="SKU-OTHER-99",
                barcode="8939999999991",
                product_name="Sản phẩm Tenant B",
                category_id=cat_other.id,
                brand_name="OtherBrand",
                unit="Gói",
                selling_price=Decimal("50000.00"),
                cost_price=Decimal("30000.00"),
                currency="VND",
                status="ACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
                created_by_user_id=admin.id,
                updated_by_user_id=admin.id,
                created_at=now,
                updated_at=now,
            )
            s.add_all([prod, prod_other])
            s.flush()

            s.add(
                ProductVariant(
                    public_id=f"var_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    product_id=prod.id,
                    variant_sku="SKU-MILK-01-1L",
                    variant_name="Hộp 1L",
                    selling_unit="Hộp",
                    purchase_unit="Thùng",
                    unit_conversion_factor=Decimal("1"),
                    selling_price=Decimal("36000.00"),
                    cost_price=Decimal("28000.00"),
                    currency="VND",
                    status="ACTIVE",
                    created_at=now,
                    updated_at=now,
                )
            )
            s.add(
                ProductPriceAudit(
                    public_id=f"paud_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    product_id=prod.id,
                    price_field="BASE_SELLING_PRICE",
                    old_price=Decimal("35000.00"),
                    new_price=Decimal("36000.00"),
                    currency="VND",
                    reason="Niêm yết giá chuẩn",
                    changed_by_user_id=admin.id,
                    created_at=now,
                )
            )

            media_file = (settings.commerce_storage_dir / "media" / "sku-milk-01.webp")
            media_file.parent.mkdir(parents=True, exist_ok=True)
            media_bytes = b"RIFF\x24\x00\x00\x00WEBPVP8 " + b"\x00" * 24
            media_file.write_bytes(media_bytes)
            import hashlib

            media_sha = hashlib.sha256(media_bytes).hexdigest()
            s.add(
                CommerceProductProfile(
                    source_namespace=ns,
                    product_id=prod.id,
                    slug="sua-tuoi-tiet-trung-1l",
                    is_published_online=True,
                    is_featured=True,
                    allow_preorder=False,
                    short_description="Hộp 1L thơm ngon",
                    tax_rate_pct=Decimal("0"),
                    weight_grams=1050,
                    published_at=now,
                    updated_by_user_id=admin.id,
                    created_at=now,
                    updated_at=now,
                )
            )
            s.add(
                CommerceProductMedia(
                    public_id=f"med_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    product_id=prod.id,
                    storage_relpath="media/sku-milk-01.webp",
                    thumbnail_relpath="media/sku-milk-01.webp",
                    mime_type="image/webp",
                    size_bytes=len(media_bytes),
                    sha256_hex=media_sha,
                    width=600,
                    height=600,
                    alt_text="Sữa tươi tiệt trùng 1L",
                    sort_order=0,
                    is_primary=True,
                    source_type="UPLOAD_STAFF",
                    match_level="EXACT_BRANDED_SKU",
                    verified_at=now,
                    verified_by_user_id=admin.id,
                    uploaded_by_user_id=admin.id,
                    created_at=now,
                )
            )
            s.add(
                CommerceBranchListing(
                    source_namespace=ns,
                    product_id=prod.id,
                    location_id=loc_a.id,
                    is_listed=True,
                    allow_preorder_local=False,
                    updated_by_user_id=admin.id,
                    created_at=now,
                    updated_at=now,
                )
            )

            # Active Sale campaign (10% discount) — must remain 100% intact!
            camp = MarketingCampaign(
                public_id=f"cmp_{secrets.token_hex(8)}",
                source_namespace=ns,
                campaign_code="SALE-MILK-10",
                campaign_name="Ưu đãi sữa tươi 10%",
                campaign_type="PERCENT_DISCOUNT",
                status="ACTIVE",
                start_date=now.date() - timedelta(days=5),
                end_date=now.date() + timedelta(days=20),
                currency="VND",
                discount_value=Decimal("10.00"),
                min_order_subtotal_vnd=0,
                conflict_policy="BEST_DISCOUNT_WINS",
                priority_rank=10,
                max_stack_discount_pct=Decimal("50.00"),
                location_scope_mode="SELECTED_LOCATIONS",
                target_scope_mode="PRODUCT",
                exposure_channel="OMNICHANNEL",
                delivery_execution_mode="NO_AUTO_CUSTOMER_DELIVERY",
                data_classification="DEMO_SYNTHETIC_DATA",
                is_featured_sale=True,
                created_by_user_id=admin.id,
                created_at=now,
                updated_at=now,
            )
            s.add(camp)
            s.flush()
            s.add(
                MarketingCampaignTarget(
                    public_id=f"cmpt_{secrets.token_hex(8)}",
                    campaign_id=camp.id,
                    target_type="PRODUCT",
                    product_id=prod.id,
                    min_quantity=1,
                    created_at=now,
                )
            )
            s.add(
                MarketingCampaignLocation(
                    campaign_id=camp.id,
                    location_id=loc_a.id,
                    created_at=now,
                )
            )

            # Inventory & Stock Ledger (opening=100, SALE_ISSUE=-2 => on_hand=98, reserved=0)
            s.add(
                InventoryItem(
                    source_namespace=ns,
                    product_id=prod.id,
                    on_hand_quantity=98,
                    updated_at=now,
                )
            )
            s.add(
                StockBalance(
                    source_namespace=ns,
                    location_id=loc_a.id,
                    product_id=prod.id,
                    opening_quantity=100,
                    posted_movements_net=-2,
                    on_hand_quantity=98,
                    reserved_quantity=0,
                    updated_at=now,
                )
            )
            s.add(
                StockBalance(
                    source_namespace=other_ns,
                    location_id=loc_other.id,
                    product_id=prod_other.id,
                    opening_quantity=50,
                    posted_movements_net=0,
                    on_hand_quantity=50,
                    reserved_quantity=0,
                    updated_at=now,
                )
            )
            com_ord_pub = f"cord_{secrets.token_hex(8)}"
            s.add(
                StockLedgerEntry(
                    public_id=f"sled_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    location_id=loc_a.id,
                    product_id=prod.id,
                    movement_type="SALE_ISSUE",
                    quantity_before=100,
                    quantity_delta=-2,
                    quantity_after=98,
                    unit_cost=Decimal("28000.00"),
                    cost_basis_status="VERIFIED_RECEIPT_COST",
                    reference_doc_type="OPERATIONAL_SALE",
                    reference_doc_id=com_ord_pub,
                    reference_code="ONL-HIST-001",
                    reason="Xuất bán đơn online",
                    idempotency_key=f"idem_ledger_{secrets.token_hex(6)}",
                    created_by_user_id=admin.id,
                    occurred_at=now - timedelta(days=1),
                    created_at=now - timedelta(days=1),
                )
            )

            # Customer account + address
            cust_acc, *_ = register_customer_account(
                s,
                settings=settings,
                email="khach_milk@example.test",
                password="CustomerPw!123",
                full_name="Nguyễn Văn Minh",
                phone="0912345678",
            )
            s.flush()

            # Historical sales_import_batch + sales_orders (in both primary ns and other_ns!)
            batch_main = SalesImportBatch(
                public_id=f"sbat_{secrets.token_hex(8)}",
                source_namespace=ns,
                source_profile="default",
                data_classification="DEMO_SYNTHETIC_DATA",
                currency="VND",
                original_filename="seed_sales.csv",
                file_checksum_sha256="a" * 64,
                file_size_bytes=256,
                raw_artifact_relpath="bronze/seed.csv",
                import_status="COMMITTED",
                publish_status="PUBLISHED",
                total_rows=2,
                valid_rows=2,
                inserted_orders_count=2,
                inserted_items_count=2,
                created_by_user_id=admin.id,
            )
            batch_other = SalesImportBatch(
                public_id=f"sbat_{secrets.token_hex(8)}",
                source_namespace=other_ns,
                source_profile="default",
                data_classification="DEMO_SYNTHETIC_DATA",
                currency="VND",
                original_filename="other_sales.csv",
                file_checksum_sha256="b" * 64,
                file_size_bytes=256,
                raw_artifact_relpath="bronze/other.csv",
                import_status="COMMITTED",
                publish_status="PUBLISHED",
                total_rows=1,
                valid_rows=1,
                inserted_orders_count=1,
                inserted_items_count=1,
                created_by_user_id=admin.id,
            )
            s.add_all([batch_main, batch_other])
            s.flush()

            so1 = SalesOrder(
                public_id=f"sord_{secrets.token_hex(8)}",
                source_namespace=ns,
                external_order_id="ORD-MAIN-001",
                order_date=date(2026, 11, 10),
                channel="Cửa hàng",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=1,
                total_quantity=3,
                total_revenue=Decimal("108000"),
                content_hash_sha256="1" * 64,
                import_batch_id=batch_main.id,
                location_id=loc_a.id,
            )
            so2 = SalesOrder(
                public_id=f"sord_{secrets.token_hex(8)}",
                source_namespace=ns,
                external_order_id="ONL-HIST-001",
                order_date=date(2026, 11, 11),
                channel="Online",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=1,
                total_quantity=2,
                total_revenue=Decimal("72000"),
                content_hash_sha256="2" * 64,
                import_batch_id=batch_main.id,
                location_id=loc_a.id,
            )
            so_other = SalesOrder(
                public_id=f"sord_{secrets.token_hex(8)}",
                source_namespace=other_ns,
                external_order_id="ORD-OTHER-999",
                order_date=date(2026, 11, 11),
                channel="Cửa hàng",
                currency="VND",
                data_classification="DEMO_SYNTHETIC_DATA",
                item_count=1,
                total_quantity=5,
                total_revenue=Decimal("250000"),
                content_hash_sha256="9" * 64,
                import_batch_id=batch_other.id,
                location_id=loc_other.id,
            )
            s.add_all([so1, so2, so_other])
            s.flush()

            s.add_all(
                [
                    SalesOrderItem(
                        order_id=so1.id,
                        product_id="SKU-MILK-01",
                        product_name="Sữa tươi tiệt trùng 1L",
                        category="Đồ uống",
                        quantity=3,
                        unit_price=Decimal("36000"),
                        line_revenue=Decimal("108000"),
                        unit_cost_snapshot=Decimal("28000.00"),
                        line_cogs=Decimal("84000"),
                        line_gross_profit=Decimal("24000"),
                        cost_basis_source="VERIFIED_LEDGER_WAC",
                        source_row_number=2,
                    ),
                    SalesOrderItem(
                        order_id=so2.id,
                        product_id="SKU-MILK-01",
                        product_name="Sữa tươi tiệt trùng 1L",
                        category="Đồ uống",
                        quantity=2,
                        unit_price=Decimal("36000"),
                        line_revenue=Decimal("72000"),
                        unit_cost_snapshot=Decimal("28000.00"),
                        line_cogs=Decimal("56000"),
                        line_gross_profit=Decimal("16000"),
                        cost_basis_source="VERIFIED_LEDGER_WAC",
                        source_row_number=3,
                    ),
                    SalesOrderItem(
                        order_id=so_other.id,
                        product_id="SKU-OTHER-99",
                        product_name="Sản phẩm Tenant B",
                        category="Ngành hàng khác",
                        quantity=5,
                        unit_price=Decimal("50000"),
                        line_revenue=Decimal("250000"),
                        source_row_number=2,
                    ),
                ]
            )

            # POS operational_sale_orders + lines
            pos_ord = OperationalSaleOrder(
                public_id=f"ops_{secrets.token_hex(8)}",
                source_namespace=ns,
                sale_code="POS-0001",
                location_id=loc_a.id,
                sales_channel_snapshot="POS",
                status="DRAFT",
                sale_date=date(2026, 11, 11),
                currency="VND",
                customer_mode="ANONYMOUS",
                order_discount_type="NONE",
                order_discount_value=Decimal("0"),
                tax_mode="TAX_EXEMPT_OR_EXCLUDED",
                tax_rate_pct=Decimal("0"),
                rounding_policy="VND_INTEGER_HALF_UP",
                subtotal_amount=Decimal("36000"),
                line_discount_total_amount=Decimal("0"),
                order_discount_amount=Decimal("0"),
                total_discount_amount=Decimal("0"),
                net_revenue_amount=Decimal("36000"),
                tax_amount=Decimal("0"),
                grand_total_amount=Decimal("36000"),
                payment_method="CASH_MANUAL",
                payment_status="UNPAID_MANUAL",
                payment_execution_mode="MANUAL_RECORD_ONLY_NO_LIVE_BANK",
                publish_status="NOT_APPLICABLE",
                total_items_count=1,
                total_quantity_sold=1,
                total_issued_base_qty=1,
                create_idempotency_key="idem_pos_001",
                create_payload_hash="p" * 64,
                created_by_user_id=admin.id,
                created_at=now,
                updated_at=now,
            )
            s.add(pos_ord)
            s.flush()
            s.add(
                OperationalSaleLine(
                    public_id=f"opsl_{secrets.token_hex(8)}",
                    operational_sale_id=pos_ord.id,
                    source_namespace=ns,
                    line_number=1,
                    product_id=prod.id,
                    external_product_id_snapshot=prod.external_product_id,
                    product_name_snapshot=prod.product_name,
                    category_name_snapshot="Đồ uống",
                    selling_unit_snapshot="Hộp",
                    base_stock_unit_snapshot="Hộp",
                    unit_conversion_factor_snapshot=1,
                    price_source_snapshot="PRODUCT_BASE",
                    catalog_unit_price_snapshot=Decimal("36000"),
                    unit_price_snapshot=Decimal("36000"),
                    quantity_sold=1,
                    issued_base_qty=1,
                    line_subtotal_amount=Decimal("36000"),
                    line_discount_type="NONE",
                    line_discount_value=Decimal("0"),
                    line_discount_amount=Decimal("0"),
                    allocated_order_discount_amount=Decimal("0"),
                    line_net_revenue_amount=Decimal("36000"),
                    line_tax_amount=Decimal("0"),
                    line_grand_total_amount=Decimal("36000"),
                    cost_basis_status_at_issue="NOT_ISSUED",
                )
            )

            # A receipt and the one that undoes it: the second row points at the first
            for amount, undone in ((Decimal("36000"), None), (Decimal("-36000"), "PT-1")):
                s.add(
                    OperationalSaleCollection(
                        public_id=f"opsc_{secrets.token_hex(8)}",
                        source_namespace=ns,
                        collection_code="PT-2" if undone else "PT-1",
                        operational_sale_id=pos_ord.id,
                        location_id=loc_a.id,
                        collected_on=date(2026, 11, 11),
                        amount=amount,
                        payment_method="CASH_MANUAL",
                        note="Ghi nhầm đơn" if undone else None,
                        reverses_id=s.scalar(
                            select(OperationalSaleCollection.id).where(OperationalSaleCollection.collection_code == undone)
                        ),
                        idempotency_key=f"receipt-{undone}",
                        created_by_user_id=admin.id,
                        created_at=now,
                    )
                )
                s.flush()

            # Online commerce_orders + item + payment attempt + linked CSKH thread
            com_ord = CommerceOrder(
                public_id=com_ord_pub,
                order_code="ONL-HIST-001",
                source_namespace=ns,
                data_classification="DEMO_SYNTHETIC_DATA",
                environment_mode="SANDBOX_TEST",
                channel="ONLINE_STOREFRONT",
                customer_account_id=cust_acc.id,
                fulfilling_location_id=loc_a.id,
                synced_sales_order_id=so2.id,
                fulfillment_mode="PICKUP_IN_STOCK",
                order_status="COMPLETED",
                payment_status="PAID",
                fulfillment_status="PICKED_UP",
                currency="VND",
                subtotal_vnd=72000,
                discount_vnd=0,
                shipping_fee_vnd=0,
                tax_vnd=0,
                total_payable_vnd=72000,
                paid_amount_vnd=72000,
                settled_amount_vnd=0,
                gateway_fee_vnd=0,
                refunded_amount_vnd=0,
                stock_deducted=True,
                completed_at=now - timedelta(days=1),
                idempotency_key="idem_onl_001",
                selected_payment_method="BANK_TRANSFER_MANUAL",
                checkout_source="CART",
                created_at=now,
                updated_at=now,
            )
            s.add(com_ord)
            s.flush()
            com_item = CommerceOrderItem(
                order_id=com_ord.id,
                product_id=prod.id,
                sku_snapshot=prod.external_product_id,
                product_name_snapshot=prod.product_name,
                category_snapshot="Đồ uống",
                unit_label_snapshot="Hộp",
                unit_conversion_factor=1,
                quantity=2,
                base_quantity=2,
                unit_price_vnd=36000,
                line_subtotal_vnd=72000,
                line_discount_vnd=0,
                line_tax_vnd=0,
                line_net_vnd=72000,
                returned_quantity=0,
            )
            s.add(com_item)
            s.flush()
            s.add(
                CommercePaymentAttempt(
                    public_id=f"cpay_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    order_id=com_ord.id,
                    provider="VNPAY",
                    environment_mode="SANDBOX_TEST",
                    vnp_tmn_code="TEST",
                    vnp_txn_ref=f"TXN{secrets.token_hex(5)}",
                    vnp_create_date="20261111100000",
                    vnp_expire_date="20261111101500",
                    amount_vnd=72000,
                    vnp_amount_x100=7200000,
                    currency="VND",
                    status="PAID",
                    created_at=now,
                    updated_at=now,
                )
            )
            s.add(
                CommerceStockReservation(
                    public_id=f"cres_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    order_id=com_ord.id,
                    order_item_id=com_item.id,
                    location_id=loc_a.id,
                    product_id=prod.id,
                    quantity=2,
                    status="COMMITTED",
                    expires_at=now - timedelta(days=1),
                    committed_at=now - timedelta(days=1),
                    created_at=now - timedelta(days=1),
                )
            )

            cskh_conv = CskhConversation(
                public_id=f"cskh_{secrets.token_hex(8)}",
                source_namespace=ns,
                customer_account_id=cust_acc.id,
                location_id=loc_a.id,
                order_id=com_ord.id,
                subject="Hỏi về bảo quản sữa tươi",
                ticket_status="OPEN",
                priority="NORMAL",
                last_seq=1,
                last_message_preview="Bảo quản ngăn mát 4 độ C",
                last_message_at=now,
                created_at=now,
                updated_at=now,
            )
            s.add(cskh_conv)
            s.flush()
            s.add(
                CskhMessage(
                    public_id=f"cmsg_{secrets.token_hex(8)}",
                    conversation_id=cskh_conv.id,
                    seq=1,
                    sender_type="CUSTOMER",
                    sender_customer_id=cust_acc.id,
                    sender_display_name="Nguyễn Văn Minh",
                    visibility="PUBLIC_THREAD",
                    body_text="Cho mình hỏi cách bảo quản sữa sau khi mở nắp?",
                    created_at=now,
                )
            )

            # Alerts (1 revenue ANOMALY alert to clear, 1 INVENTORY_DECISION alert to preserve!)
            rev_alert = AlertEvent(
                public_id=f"alrt_{secrets.token_hex(8)}",
                source_namespace=ns,
                rule_code="ANOMALY_HIGH_IMPACT",
                source_domain="ANOMALY",
                required_permission="analytics:view",
                dedupe_key="anom_rev_1",
                episode_number=1,
                occurrence_count=1,
                severity="CRITICAL",
                lifecycle_status="OPEN",
                signal_active=True,
                headline_vi="Doanh thu tăng đột biến 180.000 ₫",
                summary_vi="Cảnh báo doanh thu cũ cần xóa",
                source_ref_type="ANOMALY_EVENT",
                source_link_path="/anomalies",
                source_link_label_vi="Xem bất thường",
                evidence_json='{"observed_value": 180000}',
                first_seen_at=now,
                last_seen_at=now,
                created_at=now,
                updated_at=now,
            )
            inv_alert = AlertEvent(
                public_id=f"alrt_{secrets.token_hex(8)}",
                source_namespace=ns,
                rule_code="LOW_STOCK_PRIORITY",
                source_domain="INVENTORY_DECISION",
                required_permission="inventory:view",
                dedupe_key="inv_low_1",
                episode_number=1,
                occurrence_count=1,
                severity="WARNING",
                lifecycle_status="OPEN",
                signal_active=True,
                headline_vi="Theo dõi định mức tồn kho",
                summary_vi="Cảnh báo tồn kho thuần không chứa doanh thu",
                source_ref_type="PRODUCT",
                source_link_path="/products",
                source_link_label_vi="Xem tồn kho",
                evidence_json='{"on_hand_quantity": 98}',
                first_seen_at=now,
                last_seen_at=now,
                created_at=now,
                updated_at=now,
            )
            s.add_all([rev_alert, inv_alert])

            # Reports (1 daily_revenue report run to clear, 1 current_inventory report run to preserve!)
            rev_rep = ReportExportRun(
                public_id=f"rep_{secrets.token_hex(8)}",
                source_namespace=ns,
                report_type="daily_revenue",
                report_title="Báo cáo doanh thu ngày",
                export_format="csv",
                trigger_type="INTERACTIVE",
                filters_json="{}",
                source_layer="gold_parquet",
                data_classification="DEMO_SYNTHETIC_DATA",
                metric_registry_version="v1",
                row_count=2,
                status="SUCCEEDED",
                delivery_status="NOT_REQUESTED",
                requested_by_user_id=admin.id,
                created_at=now,
                completed_at=now,
            )
            inv_rep = ReportExportRun(
                public_id=f"rep_{secrets.token_hex(8)}",
                source_namespace=ns,
                report_type="current_inventory",
                report_title="Báo cáo tồn kho hiện tại",
                export_format="csv",
                trigger_type="INTERACTIVE",
                filters_json="{}",
                source_layer="operational_db",
                data_classification="DEMO_SYNTHETIC_DATA",
                metric_registry_version="v1",
                row_count=1,
                status="SUCCEEDED",
                delivery_status="NOT_REQUESTED",
                requested_by_user_id=admin.id,
                created_at=now,
                completed_at=now,
            )
            s.add_all([rev_rep, inv_rep])

            # AI cache & AI conversation containing old revenue text
            prompt_ver = AiPromptVersion(
                public_id=f"aprm_{secrets.token_hex(8)}",
                source_namespace=ns,
                prompt_key="INSIGHT_SUMMARY",
                version_number=1,
                version_label="v1",
                title_vi="Bản mẫu tổng hợp",
                template_body="Tổng hợp trung thực",
                content_sha256="f" * 64,
                change_note="Khởi tạo",
                status="ACTIVE",
                created_by_user_id=admin.id,
            )
            s.add(prompt_ver)
            s.flush()
            s.add(
                AiResponseCache(
                    public_id=f"acch_{secrets.token_hex(8)}",
                    cache_key_sha256="c" * 64,
                    source_namespace=ns,
                    surface="INSIGHT_SUMMARY",
                    owner_user_id=admin.id,
                    permissions_hash="p" * 64,
                    location_scope_hash="l" * 64,
                    prompt_version_id=prompt_ver.id,
                    model_name="gemini-2.5-flash",
                    snapshot_id="snap_old",
                    source_fingerprint="fp_old",
                    response_payload_json='{"answer": "Doanh thu đạt 180.000 ₫"}',
                    expires_at=now + timedelta(hours=2),
                )
            )
            ai_conv = AiConversation(
                public_id=f"acon_{secrets.token_hex(8)}",
                source_namespace=ns,
                owner_user_id=admin.id,
                title="Hỏi doanh thu tháng 11",
                origin_surface="assistant",
                scope_json="{}",
                scope_summary_text="Toàn chuỗi",
                pinned_snapshot_id="snap_old",
                message_count=1,
                expires_at=now + timedelta(days=7),
            )
            s.add(ai_conv)
            s.flush()
            s.add(
                AiConversationMessage(
                    public_id=f"amsg_{secrets.token_hex(8)}",
                    conversation_id=ai_conv.id,
                    turn_index=1,
                    role="assistant",
                    content_text="Tổng doanh thu hiện tại là 180.000 ₫.",
                    outcome_status="ANSWERED",
                    verification_status="VERIFIED_GROUNDED",
                )
            )
            s.flush()

            cskh_conv_id = int(cskh_conv.id)
            inv_alert_id = int(inv_alert.id)
            inv_report_id = int(inv_rep.id)
            loc_a_id = int(loc_a.id)
            loc_a_pub = str(loc_a.public_id)
            prod_id = int(prod.id)
            s.commit()

        # Publish initial non-empty Gold snapshot (180,000 VND, 2 orders, 5 units) + active ML pointer
        paths = PipelinePaths.from_settings(settings)
        paths.ensure_directories()
        seed_csv = tmp_path / "seed_gold.csv"
        with seed_csv.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(
                [
                    "order_id",
                    "order_date",
                    "product_id",
                    "product_name",
                    "category",
                    "quantity",
                    "unit_price",
                    "line_revenue",
                    "channel",
                    "currency",
                    "location_id",
                    "location_code",
                    "location_name",
                    "location_type",
                    "unit_cost",
                    "line_cogs",
                    "line_gross_profit",
                    "cost_basis_source",
                ]
            )
            w.writerow(
                [
                    "ORD-MAIN-001",
                    "2026-11-10",
                    "SKU-MILK-01",
                    "Sữa tươi tiệt trùng 1L",
                    "Đồ uống",
                    "3",
                    "36000",
                    "108000",
                    "Cửa hàng",
                    "VND",
                    loc_a_pub,
                    "HN01",
                    "Cửa hàng Hoàn Kiếm",
                    "STORE",
                    "28000.00",
                    "84000",
                    "24000",
                    "VERIFIED_LEDGER_WAC",
                ]
            )
            w.writerow(
                [
                    "ONL-HIST-001",
                    "2026-11-11",
                    "SKU-MILK-01",
                    "Sữa tươi tiệt trùng 1L",
                    "Đồ uống",
                    "2",
                    "36000",
                    "72000",
                    "Online",
                    "VND",
                    loc_a_pub,
                    "HN01",
                    "Cửa hàng Hoàn Kiếm",
                    "STORE",
                    "28000.00",
                    "56000",
                    "16000",
                    "VERIFIED_LEDGER_WAC",
                ]
            )
        bronze = ingest_csv_to_bronze(
            source_path=seed_csv,
            paths=paths,
            data_classification="DEMO_SYNTHETIC_DATA",
            force_new_batch=True,
            source_name_override=f"sales_operational:{ns}",
        )
        silver = transform_bronze_to_silver(bronze=bronze, paths=paths, max_rejection_rate=0.0)
        lineage = build_and_publish_gold(
            bronze=bronze,
            silver=silver,
            paths=paths,
            expected_totals=(180000, 2, 5),
            source_namespace=ns,
            snapshot_id="snap_initial_01",
            snapshot_version=1,
            source_origin="postgresql_sales",
        )
        with session_scope(settings) as s:
            s.add(
                SalesPublishState(
                    source_namespace=ns,
                    currency="VND",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    data_version=1,
                    published_version=1,
                    published_gold_run_id=lineage.gold_run_id,
                    published_snapshot_id="snap_initial_01",
                    published_at=now,
                    updated_at=now,
                )
            )
            s.add(
                AnomalyDetectorRun(
                    public_id=f"adr_{secrets.token_hex(8)}",
                    source_namespace=ns,
                    detector_run_id="anom_run_initial",
                    protocol_version="v1",
                    detector_version="v1",
                    lifecycle_status="ACTIVE",
                    trigger_type="AUTO_SNAPSHOT_SYNC",
                    snapshot_id="snap_initial_01",
                    gold_run_id=lineage.gold_run_id,
                    data_fingerprint=lineage.data_fingerprint or "fp_init",
                    data_classification="DEMO_SYNTHETIC_DATA",
                    currency="VND",
                    champion_detector="hybrid_calibrated_champion",
                    baseline_detector="rolling_zscore",
                    sensitivity_mode="BALANCED",
                    validation_threshold=3.5,
                    baseline_validation_threshold=3.5,
                    holdout_precision=0.9,
                    holdout_recall=0.9,
                    holdout_f1=0.9,
                    holdout_false_alert_rate=0.05,
                    holdout_detection_delay_days=0.0,
                    outage_false_drop_rate=0.0,
                    pipeline_gate_status="HEALTHY",
                    detected_events_count=0,
                    benchmark_json="{}",
                    gate_diagnostics_json="{}",
                    created_at=now,
                )
            )
            s.commit()

        # Seed a scoped forecast run + pointer on disk to prove archival & non-resurrection
        scoped_run_dir = models_dir / "scoped" / "runs" / "scoped_20261112_init"
        scoped_run_dir.mkdir(parents=True, exist_ok=True)
        (scoped_run_dir / "suite_manifest.json").write_text(
            json.dumps(
                {
                    "suite_run_id": "scoped_20261112_init",
                    "trained_at": now.isoformat(),
                    "source_namespace": ns,
                    "snapshot_id": "snap_initial_01",
                    "data_fingerprint": lineage.data_fingerprint,
                    "slots": {},
                }
            ),
            encoding="utf-8",
        )
        (models_dir / "scoped" / "active_scoped_suite.json").write_text(
            json.dumps(
                {
                    "active_suite_run_id": "scoped_20261112_init",
                    "snapshot_id": "snap_initial_01",
                    "data_fingerprint": lineage.data_fingerprint,
                }
            ),
            encoding="utf-8",
        )

        SUGGEST_SEARCH_CACHE.set((ns, "stale_key"), "stale")

        app.dependency_overrides[get_settings] = lambda: settings
        with TestClient(app) as client:
            login_res = client.post(
                "/api/v1/auth/login",
                json={"username": "reset_admin", "password": "ResetAdminPassword!123"},
            )
            assert login_res.status_code == 200, login_res.text
            headers = {"Authorization": f"Bearer {login_res.json()['access_token']}"}
            yield RevenueResetTestEnv(
                settings=settings,
                client=client,
                engine=admin_engine,
                schema_name=schema_name,
                source_namespace=ns,
                other_namespace=other_ns,
                admin_headers=headers,
                backup_root=tmp_path / "external_backups",
                loc_a_id=loc_a_id,
                loc_a_pub=loc_a_pub,
                prod_id=prod_id,
                prod_sku="SKU-MILK-01",
                cskh_conv_id=cskh_conv_id,
                inv_alert_id=inv_alert_id,
                inv_report_id=inv_report_id,
            )
    finally:
        app.dependency_overrides.clear()
        app.dependency_overrides.update(prev_overrides)
        dispose_cached_engines()
        if schema_name is not None:
            with admin_engine.connect() as cleanup_conn:
                drop_owned_test_schema(
                    cleanup_conn,
                    target=target,
                    registry=registry,
                    run_id=run_id,
                    schema_name=schema_name,
                )
        admin_engine.dispose()


def test_revenue_reset_full_lifecycle_preservation_isolation_and_rollback(
    reset_env: RevenueResetTestEnv,
) -> None:
    env = reset_env

    # 0. Pre-reset sanity check: dashboard shows 180,000 VND, 2 orders, 5 units
    pre_dash = env.client.get("/api/v1/dashboard/summary", headers=env.admin_headers)
    assert pre_dash.status_code == 200, pre_dash.text
    assert pre_dash.json()["total_revenue"] == 180000
    assert pre_dash.json()["total_orders"] == 2
    assert pre_dash.json()["total_units_sold"] == 5

    # 1. DRY-RUN: reports exact counts and does NOT mutate database
    dry = preview_revenue_reset(settings=env.settings, source_namespace=env.source_namespace)
    assert dry.status == "PREVIEW"
    assert dry.noop_already_clean is False
    assert dry.before_revenue["sales_orders_count"] == 2
    assert dry.before_revenue["sales_orders_revenue_vnd"] == 180000
    assert dry.before_revenue["sales_orders_units_sold"] == 5
    assert dry.before_revenue["sales_orders_gross_profit_vnd"] == 40000
    assert dry.before_revenue["commerce_orders_count"] == 1
    assert dry.before_revenue["operational_sale_orders_count"] == 1
    assert dry.before_preservation["products"]["product_count"] == 1
    assert dry.before_preservation["inventory"]["total_on_hand_qty"] == 98

    # Verify DB untouched after dry-run
    still_dash = env.client.get("/api/v1/dashboard/summary", headers=env.admin_headers)
    assert still_dash.json()["total_revenue"] == 180000

    # 2. ACTIVE RESERVATION GUARDRAIL: fails closed if an ACTIVE stock hold exists
    with session_scope(env.settings) as s:
        active_hold = CommerceStockReservation(
            public_id=f"cres_act_{secrets.token_hex(6)}",
            source_namespace=env.source_namespace,
            order_id=s.scalar(select(CommerceOrder.id).limit(1)),
            order_item_id=s.scalar(select(CommerceOrderItem.id).limit(1)),
            location_id=env.loc_a_id,
            product_id=env.prod_id,
            quantity=1,
            status="ACTIVE",
            expires_at=datetime.now(timezone.utc) + timedelta(minutes=15),
            created_at=datetime.now(timezone.utc),
        )
        s.add(active_hold)
        s.commit()
        hold_id = int(active_hold.id)

    with pytest.raises(ValueError, match="ACTIVE"):
        apply_revenue_reset(
            settings=env.settings,
            backup_root=env.backup_root,
            source_namespace=env.source_namespace,
        )

    with session_scope(env.settings) as s:
        s.execute(text("DELETE FROM commerce_stock_reservations WHERE id = :hid"), {"hid": hold_id})
        s.commit()

    # 3. MID-WAY FAILURE ROLLBACK: simulated error before commit leaves 100% revenue & Gold intact
    def _boom() -> None:
        raise RuntimeError("Simulated mid-way failure before commit")

    with pytest.raises(RuntimeError, match="Simulated mid-way failure"):
        apply_revenue_reset(
            settings=env.settings,
            backup_root=env.backup_root,
            source_namespace=env.source_namespace,
            fail_before_commit_hook=_boom,
        )

    failed_manifests = list(env.backup_root.glob("*/run_manifest.json"))
    assert len(failed_manifests) == 1
    assert json.loads(failed_manifests[0].read_text(encoding="utf-8"))["status"] == "FAILED"
    assert env.client.get("/api/v1/dashboard/summary", headers=env.admin_headers).json()["total_revenue"] == 180000

    # 4. ATOMIC APPLY: clears 100% revenue while preserving 100% products, prices, promotions & stock
    paths = PipelinePaths.from_settings(env.settings)
    bronze_files_before = set(paths.bronze_sales_dir.rglob("*.csv"))

    applied = apply_revenue_reset(
        settings=env.settings,
        backup_root=env.backup_root,
        source_namespace=env.source_namespace,
        idempotency_key="reset-idem-key-001",
        actor_username="reset_admin",
    )
    assert applied.status == "SUCCEEDED"
    assert applied.noop_already_clean is False
    assert applied.preservation_diffs == []
    assert applied.before_preservation["products"] == applied.after_preservation["products"]
    assert applied.before_preservation["prices"] == applied.after_preservation["prices"]
    assert applied.before_preservation["inventory"] == applied.after_preservation["inventory"]
    assert applied.before_preservation["customers_org"] == applied.after_preservation["customers_org"]
    assert applied.audit_event_public_id is not None
    assert applied.archive_dir is not None

    # Historical Bronze files must NEVER be deleted (Medallion rule!)
    bronze_files_after = set(paths.bronze_sales_dir.rglob("*.csv"))
    assert bronze_files_before.issubset(bronze_files_after)

    # In-memory cache invalidated
    assert SUGGEST_SEARCH_CACHE.get((env.source_namespace, "stale_key")) is None

    # 5. RECONCILIATION & NON-REVENUE DATA PRESERVATION
    with session_scope(env.settings) as s:
        inv_rec = run_reconciliation(s, source_namespace=env.source_namespace)
        assert inv_rec["ok"] is True, inv_rec

        # Tenant B (other_namespace) is 100% untouched!
        other_rev = inspect_revenue_state(
            s, settings=env.settings, source_namespace=env.other_namespace
        )
        assert other_rev.sales_orders_count == 1
        assert other_rev.sales_orders_revenue_vnd == 250000
        other_pres = capture_preservation_bundle(s, source_namespace=env.other_namespace)
        assert other_pres.products.product_count == 1
        assert other_pres.inventory.total_on_hand_qty == 50

        # CSKH conversation & message preserved with order_id cleanly unlinked
        cskh_row = s.get(CskhConversation, env.cskh_conv_id)
        assert cskh_row is not None
        assert cskh_row.order_id is None
        msg_cnt = s.execute(
            text("SELECT COUNT(*) FROM cskh_messages WHERE conversation_id = :cid"),
            {"cid": env.cskh_conv_id},
        ).scalar_one()
        assert int(msg_cnt) == 1

        # Inventory alert & inventory report preserved, revenue alert & revenue report cleared
        assert s.get(AlertEvent, env.inv_alert_id) is not None
        assert (
            s.execute(
                text(
                    "SELECT COUNT(*) FROM alert_events WHERE source_namespace = :ns AND source_domain = 'ANOMALY'"
                ),
                {"ns": env.source_namespace},
            ).scalar_one()
            == 0
        )
        assert s.get(ReportExportRun, env.inv_report_id) is not None
        assert (
            s.execute(
                text(
                    "SELECT COUNT(*) FROM report_export_runs WHERE source_namespace = :ns AND report_type = 'daily_revenue'"
                ),
                {"ns": env.source_namespace},
            ).scalar_one()
            == 0
        )
        assert (
            s.execute(
                text("SELECT COUNT(*) FROM ai_response_cache WHERE source_namespace = :ns"),
                {"ns": env.source_namespace},
            ).scalar_one()
            == 0
        )

    # 6. API ENDPOINT VERIFICATION ON 0-REVENUE BASELINE (NO 500/503!)
    # 6a. Dashboard & Analytics
    dash_res = env.client.get("/api/v1/dashboard/summary", headers=env.admin_headers)
    assert dash_res.status_code == 200, dash_res.text
    dash_json = dash_res.json()
    assert dash_json["total_revenue"] == 0
    assert dash_json["total_orders"] == 0
    assert dash_json["total_units_sold"] == 0
    assert dash_json["top_products"] == []

    trend_res = env.client.get("/api/v1/dashboard/revenue-trend", headers=env.admin_headers)
    assert trend_res.status_code == 200, trend_res.text
    assert trend_res.json()["points"] == []

    ana_res = env.client.get("/api/v1/analytics/overview", headers=env.admin_headers)
    assert ana_res.status_code == 200, ana_res.text
    assert ana_res.json()["total_revenue"] == 0
    assert ana_res.json()["total_orders"] == 0
    assert ana_res.json()["product_breakdown"] == []
    assert ana_res.json()["category_breakdown"] == []

    # 6b. Data Quality contracts all COMPLIANT on empty baseline
    qual_res = env.client.get("/api/v1/quality/overview", headers=env.admin_headers)
    assert qual_res.status_code == 200, qual_res.text
    for ev in qual_res.json()["contract_evaluations"]:
        assert ev["compliance_status"] in ("COMPLIANT", "NOT_MATERIALIZED"), ev

    # 6c. Forecast & Research Workspace & Registry (must not resurrect archived run!)
    fc_st = env.client.get("/api/v1/forecast/status", headers=env.admin_headers)
    assert fc_st.status_code == 200, fc_st.text
    assert fc_st.json()["status"] == "NOT_TRAINED"

    fc_cap = env.client.get("/api/v1/forecast/capabilities", headers=env.admin_headers)
    assert fc_cap.status_code == 200, fc_cap.text
    assert fc_cap.json()["store_observed_days"] == 0
    assert len(fc_cap.json()["products"]) == 1

    fc_reg = env.client.get("/api/v1/forecast/registry", headers=env.admin_headers)
    assert fc_reg.status_code == 200, fc_reg.text
    assert fc_reg.json().get("runs", []) == []

    fc_lat = env.client.get("/api/v1/forecast/scoped/latest", headers=env.admin_headers)
    assert fc_lat.status_code == 200, fc_lat.text
    assert fc_lat.json()["status"] == "INSUFFICIENT_DATA"
    assert fc_lat.json()["predictions"] == []

    fc_res_sum = env.client.get(
        "/api/v1/forecast/research/overview-summary", headers=env.admin_headers
    )
    assert fc_res_sum.status_code == 200, fc_res_sum.text
    assert fc_res_sum.json()["status"] == "INSUFFICIENT_DATA"

    # 6d. Anomalies overview returns clean 200 with 0 events
    anom_res = env.client.get("/api/v1/anomalies/overview", headers=env.admin_headers)
    assert anom_res.status_code == 200, anom_res.text
    assert anom_res.json()["counts"]["total_events"] == 0

    # 6e. Reports preview & CSV export return clean 0-row schema
    rep_prev = env.client.get(
        "/api/v1/reports/preview?report_type=daily_revenue", headers=env.admin_headers
    )
    assert rep_prev.status_code == 200, rep_prev.text
    assert rep_prev.json()["pagination"]["total"] == 0
    assert rep_prev.json()["rows"] == []

    rep_csv = env.client.get(
        "/api/v1/reports/export.csv?report_type=daily_revenue", headers=env.admin_headers
    )
    assert rep_csv.status_code == 200, rep_csv.text

    # 6f. AI insights refuses empty context cleanly (HTTP 422 AI_CONTEXT_EMPTY) instead of quoting stale revenue
    ai_res = env.client.post("/api/v1/ai/insights", json={}, headers=env.admin_headers)
    assert ai_res.status_code == 422, ai_res.text
    assert "180.000" not in ai_res.text

    # 6g. Storefront catalog still serves 100% products, active 10% Sale discount (36000 -> 32400), and stock!
    sf_cat = env.client.get("/api/v1/storefront/catalog")
    assert sf_cat.status_code == 200, sf_cat.text
    sf_items = sf_cat.json()["items"]
    assert len(sf_items) == 1
    assert sf_items[0]["sku"] == "SKU-MILK-01"
    assert int(sf_items[0]["original_price_vnd"]) == 36000
    assert int(sf_items[0]["selling_price_vnd"]) == 32400
    assert int(sf_items[0]["promo_discount_pct"]) == 10
    assert int(sf_items[0]["sold_count"]) == 0
    assert int(sf_items[0]["total_sellable_qty"]) > 0

    # 6h. Customer account preserved, derived spend/order count reset to 0
    cust_adm = env.client.get("/api/v1/commerce/admin/customers", headers=env.admin_headers)
    assert cust_adm.status_code == 200, cust_adm.text
    cust_items = cust_adm.json()["items"]
    assert len(cust_items) == 1
    assert cust_items[0]["full_name"] == "Nguyễn Văn Minh"
    assert cust_items[0].get("total_spent_vnd", 0) == 0
    assert cust_items[0].get("paid_orders_count", 0) == 0

    # 7. IDEMPOTENCY ON RE-RUN (with & without idempotency_key)
    idem_same_key = apply_revenue_reset(
        settings=env.settings,
        backup_root=env.backup_root,
        source_namespace=env.source_namespace,
        idempotency_key="reset-idem-key-001",
    )
    assert idem_same_key.status == "SUCCEEDED"
    assert idem_same_key.noop_already_clean is True
    assert idem_same_key.reset_run_id == applied.reset_run_id

    idem_new_call = apply_revenue_reset(
        settings=env.settings,
        backup_root=env.backup_root,
        source_namespace=env.source_namespace,
    )
    assert idem_new_call.status == "SUCCEEDED"
    assert idem_new_call.noop_already_clean is True
    assert idem_new_call.archive_dir is None

    # 8. ATOMIC ROLLBACK: restores 100% pre-reset revenue, FK links, Gold manifest & ML pointers!
    rolled = rollback_revenue_reset(
        settings=env.settings,
        run_dir=Path(applied.archive_dir),
        actor_username="reset_admin",
    )
    assert rolled.status == "ROLLED_BACK"
    assert rolled.preservation_diffs == []

    restored_dash = env.client.get("/api/v1/dashboard/summary", headers=env.admin_headers)
    assert restored_dash.status_code == 200, restored_dash.text
    assert restored_dash.json()["total_revenue"] == 180000
    assert restored_dash.json()["total_orders"] == 2
    assert restored_dash.json()["total_units_sold"] == 5

    with session_scope(env.settings) as s:
        cskh_restored = s.get(CskhConversation, env.cskh_conv_id)
        assert cskh_restored is not None and cskh_restored.order_id is not None
        inv_rec_after_rb = run_reconciliation(s, source_namespace=env.source_namespace)
        assert inv_rec_after_rb["ok"] is True
