"""Regression tests for 390-SKU catalog expansion, safe INACTIVE SKU deletion & sales remap, and orphan media purge."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import io
import json
from pathlib import Path
import secrets
import sys
from unittest.mock import patch

from PIL import Image
from sqlalchemy import func, select

from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.commerce.media_utils import store_validated_commerce_image
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceProductMedia,
    CommerceProductProfile,
)
from app.modules.inventory.models import StockBalance
from app.modules.products.models import Product, ProductCategory, ProductPriceAudit
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from tests.commerce.conftest import CommerceTestEnv

_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _make_webp(path: Path, color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (800, 800), (255, 255, 255))
    for x in range(180, 620):
        for y in range(140, 660):
            img.putpixel((x, y), color)
    img.save(buf, format="WEBP", quality=90)
    raw = buf.getvalue()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return raw


def test_expand_catalog_390_cleanup_inactive_and_orphan_purge_idempotent(
    commerce_env: CommerceTestEnv,
    tmp_path: Path,
) -> None:
    from scripts.expand_catalog_390_and_cleanup import INACTIVE_SKU_REMAP, run_expansion_and_cleanup
    from scripts.reconcile_inventory import run_reconciliation

    env = commerce_env
    now = datetime.now(timezone.utc)
    staged_dir = tmp_path / "exp90_webp"
    audit_out = tmp_path / "purge_audit.json"

    # Seed:
    # 1) A Retail-only active product (no online publish yet)
    # 2) An INACTIVE legacy product matching INACTIVE_SKU_REMAP["DA22-P-0022"] -> "DA22-P-0327" (our new SKU!)
    # 3) A second INACTIVE legacy product matching INACTIVE_SKU_REMAP["DA22-P-0007"] -> "DA22-P-0008" (seeded active)
    # 4) Two historical SalesOrders: one with ONLY old SKU (remap), one with BOTH old & target SKU (merge!)
    # 5) An orphan file inside <commerce_storage_dir>/products/ + a protected cms file inside cms/
    with session_scope(env.settings) as session:
        admin = session.scalar(select(AuthUser).where(AuthUser.is_admin.is_(True)).limit(1))
        assert admin is not None
        cat = session.scalar(select(ProductCategory).where(ProductCategory.source_namespace == env.source_namespace).limit(1))
        assert cat is not None

        # Active target DA22-P-0008
        prod_0008 = Product(
            public_id=f"prd_{secrets.token_hex(10)}",
            source_namespace=env.source_namespace,
            external_product_id="DA22-P-0008",
            product_name="Nước ngọt Fanta Hương Cam chai 330ml",
            brand_name="Fanta",
            pack_spec="Chai 330ml",
            category_id=cat.id,
            unit="Chai",
            unit_conversion_factor=Decimal("1"),
            selling_price=Decimal("10000.00"),
            cost_price=Decimal("7500.00"),
            currency="VND",
            reorder_point=10,
            status="ACTIVE",
            data_classification="DEMO_SYNTHETIC_DATA",
            created_by_user_id=admin.id,
            updated_by_user_id=admin.id,
            created_at=now,
            updated_at=now,
        )
        session.add(prod_0008)
        session.flush()
        # Give prod_0008 valid media, but leave it Retail-only (is_published_online=False) to verify --publish-all-active-online!
        raw_0008 = _make_webp(tmp_path / "m0008.webp", (245, 130, 32))
        m_rel, t_rel, mime, sz, sha, w, h = store_validated_commerce_image(settings=env.settings, raw_bytes=raw_0008, subdir="products")
        session.add(
            CommerceProductMedia(
                public_id=f"cmed_{secrets.token_hex(10)}",
                source_namespace=env.source_namespace,
                product_id=prod_0008.id,
                storage_relpath=m_rel,
                thumbnail_relpath=t_rel,
                mime_type=mime,
                size_bytes=sz,
                sha256_hex=sha,
                width=w,
                height=h,
                alt_text="Fanta 330ml",
                sort_order=0,
                is_primary=True,
                source_type="AI_GENERATED_STUDIO",
                match_level="EXACT_BRANDED_SKU",
                verified_at=now,
                uploaded_by_user_id=admin.id,
                created_at=now,
            )
        )
        session.add(
            CommerceProductProfile(
                source_namespace=env.source_namespace,
                product_id=prod_0008.id,
                slug="fanta-330ml-da22-p-0008",
                is_published_online=False,
                created_at=now,
                updated_at=now,
            )
        )

        # Also make sure env.prod_id has media so reconciliation invariant 7 passes!
        if not session.scalar(select(CommerceProductMedia.id).where(CommerceProductMedia.product_id == env.prod_id).limit(1)):
            raw_env = _make_webp(tmp_path / "menv.webp", (30, 150, 80))
            m2, t2, mi2, sz2, sh2, w2, h2 = store_validated_commerce_image(settings=env.settings, raw_bytes=raw_env, subdir="products")
            session.add(
                CommerceProductMedia(
                    public_id=f"cmed_{secrets.token_hex(10)}",
                    source_namespace=env.source_namespace,
                    product_id=env.prod_id,
                    storage_relpath=m2,
                    thumbnail_relpath=t2,
                    mime_type=mi2,
                    size_bytes=sz2,
                    sha256_hex=sh2,
                    width=w2,
                    height=h2,
                    alt_text="Env Prod",
                    sort_order=0,
                    is_primary=True,
                    source_type="AI_GENERATED_STUDIO",
                    match_level="EXACT_BRANDED_SKU",
                    verified_at=now,
                    uploaded_by_user_id=admin.id,
                    created_at=now,
                )
            )

        # Two INACTIVE legacy SKUs with 0 stock
        for old_sku, old_name in [("DA22-P-0007", "Pepsi cũ 330ml"), ("DA22-P-0022", "Phô mai cũ 8 miếng")]:
            p_old = Product(
                public_id=f"prd_{secrets.token_hex(10)}",
                source_namespace=env.source_namespace,
                external_product_id=old_sku,
                product_name=old_name,
                category_id=cat.id,
                unit="Hộp",
                unit_conversion_factor=Decimal("1"),
                selling_price=Decimal("20000.00"),
                cost_price=Decimal("15000.00"),
                currency="VND",
                reorder_point=5,
                status="INACTIVE",
                data_classification="DEMO_SYNTHETIC_DATA",
                created_by_user_id=admin.id,
                updated_by_user_id=admin.id,
                created_at=now,
                updated_at=now,
            )
            session.add(p_old)
            session.flush()
            session.add(
                StockBalance(
                    source_namespace=env.source_namespace,
                    location_id=env.loc_a_id,
                    product_id=p_old.id,
                    opening_quantity=0,
                    posted_movements_net=0,
                    on_hand_quantity=0,
                    reserved_quantity=0,
                    inbound_in_transit_quantity=0,
                    outbound_in_transit_quantity=0,
                    updated_at=now,
                )
            )

        # Historical orders referencing DA22-P-0007 (with collision on DA22-P-0008!) and DA22-P-0022 (remap to new DA22-P-0327!)
        batch = SalesImportBatch(
            public_id=f"imp_{secrets.token_hex(10)}",
            source_namespace=env.source_namespace,
            source_profile="standard_retail_vnd",
            data_classification="DEMO_SYNTHETIC_DATA",
            currency="VND",
            original_filename="seed_exp.csv",
            file_checksum_sha256="c" * 64,
            file_size_bytes=128,
            raw_artifact_relpath="bronze/seed_exp.csv",
            import_status="COMMITTED",
            publish_status="PUBLISHED",
            created_by_user_id=admin.id,
        )
        session.add(batch)
        session.flush()

        ord_merge = SalesOrder(
            public_id=f"ord_{secrets.token_hex(10)}",
            source_namespace=env.source_namespace,
            external_order_id="ORD-MERGE-01",
            order_date=date(2026, 11, 15),
            channel="POS_HN01",
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
            item_count=2,
            total_quantity=5,
            total_revenue=Decimal("70000"),
            content_hash_sha256="d" * 64,
            import_batch_id=batch.id,
        )
        session.add(ord_merge)
        session.flush()
        session.add_all(
            [
                SalesOrderItem(
                    order_id=ord_merge.id,
                    product_id="DA22-P-0007",
                    product_name="Pepsi cũ 330ml",
                    category="Đồ uống",
                    quantity=2,
                    unit_price=Decimal("20000"),
                    line_revenue=Decimal("40000"),
                    source_row_number=2,
                ),
                SalesOrderItem(
                    order_id=ord_merge.id,
                    product_id="DA22-P-0008",
                    product_name="Nước ngọt Fanta Hương Cam chai 330ml",
                    category="Đồ uống",
                    quantity=3,
                    unit_price=Decimal("10000"),
                    line_revenue=Decimal("30000"),
                    source_row_number=3,
                ),
            ]
        )

        ord_remap = SalesOrder(
            public_id=f"ord_{secrets.token_hex(10)}",
            source_namespace=env.source_namespace,
            external_order_id="ORD-REMAP-02",
            order_date=date(2026, 11, 16),
            channel="POS_HN01",
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
            item_count=1,
            total_quantity=2,
            total_revenue=Decimal("40000"),
            content_hash_sha256="e" * 64,
            import_batch_id=batch.id,
        )
        session.add(ord_remap)
        session.flush()
        session.add(
            SalesOrderItem(
                order_id=ord_remap.id,
                product_id="DA22-P-0022",
                product_name="Phô mai cũ 8 miếng",
                category="Sữa",
                quantity=2,
                unit_price=Decimal("20000"),
                line_revenue=Decimal("40000"),
                source_row_number=4,
            )
        )
        session.commit()

    # Stage 2 new expansion SKUs (including DA22-P-0327 target for DA22-P-0022 + 1 beer SKU)
    _make_webp(staged_dir / "DA22-P-0327.webp", (230, 50, 40))
    _make_webp(staged_dir / "DA22-P-0363.webp", (20, 140, 55))

    # Plant an orphan file in products/ and a protected file in cms/
    orphan_file = env.settings.commerce_storage_dir / "products" / "legacy_orphan_old.webp"
    orphan_file.parent.mkdir(parents=True, exist_ok=True)
    orphan_file.write_bytes(b"RIFF_OLD_ORPHAN")
    cms_file = env.settings.commerce_storage_dir / "cms" / "mb_qr_protected.png"
    cms_file.parent.mkdir(parents=True, exist_ok=True)
    cms_file.write_bytes(b"PNG_MB_QR_KEEP")

    manifest_path = tmp_path / "exp_manifest.json"
    manifest_payload = {
        "items": [
            {
                "sku": "DA22-P-0327",
                "category": "Sữa chua, Phô mai & Bánh tươi",
                "brand_name": "Con Bò Cười",
                "new_product_name": "Phô mai Con Bò Cười vị truyền thống hộp 8 miếng 112g",
                "pack_spec": "Hộp 8 miếng (112g)",
                "unit": "Hộp",
                "new_selling_price_vnd": 36000,
                "new_cost_price_vnd": 27000,
                "alt_text_vi": "Phô mai Con Bò Cười hộp 8 miếng 112g",
                "status": "VALIDATED",
                "model_id": "gemini-3-pro-image",
            },
            {
                "sku": "DA22-P-0363",
                "category": "Bia & Đồ uống tiệc",
                "brand_name": "Heineken",
                "new_product_name": "Bia Heineken Original lon 330ml",
                "pack_spec": "Lon 330ml",
                "unit": "Lon",
                "new_selling_price_vnd": 21000,
                "new_cost_price_vnd": 17000,
                "alt_text_vi": "Bia Heineken Original lon 330ml",
                "status": "VALIDATED",
                "model_id": "gemini-nano-banana-3",
            },
        ]
    }
    manifest_path.write_text(json.dumps(manifest_payload, ensure_ascii=False), encoding="utf-8")
    assert INACTIVE_SKU_REMAP["DA22-P-0022"] == "DA22-P-0327"

    with patch("scripts.expand_catalog_390_and_cleanup.get_settings", return_value=env.settings):
        # 1) Dry-run leaves DB and orphan file completely untouched
        dry = run_expansion_and_cleanup(
            manifest_path=manifest_path,
            images_dir=staged_dir,
            namespace_override=env.source_namespace,
            apply=False,
            seed_opening_stock=True,
            delete_inactive_old=True,
            publish_all_active_online=True,
            purge_orphan_media=True,
            purge_audit_out=audit_out,
            publish_gold=False,
        )
        assert dry["ok"] is True, dry
        assert dry["products_created"] == 2
        assert dry["existing_retail_only_published"] >= 1
        assert dry["orphan_media_purge"]["orphan_files_found"] >= 1
        assert dry["orphan_media_purge"]["orphan_files_deleted"] == 0
        assert orphan_file.is_file()
        assert cms_file.is_file()

        # 2) Apply creates 2 new SKUs, seeds stock via StockAdjustmentDoc, publishes Retail-only, remaps+deletes 2 INACTIVE SKUs, purges orphan!
        applied = run_expansion_and_cleanup(
            manifest_path=manifest_path,
            images_dir=staged_dir,
            namespace_override=env.source_namespace,
            apply=True,
            seed_opening_stock=True,
            delete_inactive_old=True,
            publish_all_active_online=True,
            purge_orphan_media=True,
            purge_audit_out=audit_out,
            publish_gold=False,
        )
        assert applied["ok"] is True, applied
        assert applied["products_created"] == 2
        assert applied["media_inserted"] == 2
        assert applied["opening_stock_docs_created"] >= 1
        assert set(applied["inactive_cleanup"]["inactive_skus_deleted"]) == {"DA22-P-0007", "DA22-P-0022"}
        assert applied["inactive_cleanup"]["sales_items_merged"] == 1
        assert applied["inactive_cleanup"]["sales_items_remapped"] == 1
        assert applied["after_counts"]["inactive_skus"] == 0
        assert applied["after_counts"]["retail_only_active_skus"] == 0
        assert not orphan_file.exists()
        assert cms_file.is_file()  # Protected cms/ file MUST remain intact!
        assert audit_out.is_file()

        # Verify merged & remapped orders + alcohol policy note + price audit + reconciliation invariants!
        with session_scope(env.settings) as session:
            ord_m = session.scalar(select(SalesOrder).where(SalesOrder.external_order_id == "ORD-MERGE-01"))
            assert ord_m is not None
            assert ord_m.item_count == 1
            assert ord_m.total_quantity == 5
            assert Decimal(ord_m.total_revenue) == Decimal("50000")

            ord_r = session.scalar(select(SalesOrder).where(SalesOrder.external_order_id == "ORD-REMAP-02"))
            assert ord_r is not None
            assert ord_r.item_count == 1
            assert ord_r.total_quantity == 2
            assert Decimal(ord_r.total_revenue) == Decimal("72000")

            beer_prod = session.scalar(
                select(Product).where(Product.source_namespace == env.source_namespace, Product.external_product_id == "DA22-P-0363")
            )
            assert beer_prod is not None and beer_prod.brand_name == "Heineken"
            beer_prof = session.scalar(select(CommerceProductProfile).where(CommerceProductProfile.product_id == beer_prod.id))
            assert beer_prof is not None and "18 tuổi" in (beer_prof.policy_note or "")

            audits_cnt = int(
                session.scalar(select(func.count(ProductPriceAudit.id)).where(ProductPriceAudit.product_id == beer_prod.id)) or 0
            )
            assert audits_cnt == 2

            recon = run_reconciliation(session, source_namespace=env.source_namespace)
            assert recon["ok"] is True, recon

        # 3) Idempotent 2nd run: 0 created, 0 media inserted, 0 stock docs created, 0 inactive deleted, 0 orphans deleted!
        replay = run_expansion_and_cleanup(
            manifest_path=manifest_path,
            images_dir=staged_dir,
            namespace_override=env.source_namespace,
            apply=True,
            seed_opening_stock=True,
            delete_inactive_old=True,
            publish_all_active_online=True,
            purge_orphan_media=True,
            purge_audit_out=None,
            publish_gold=False,
        )
        assert replay["ok"] is True, replay
        assert replay["products_created"] == 0
        assert replay["products_skipped_existing"] == 2
        assert replay["media_inserted"] == 0
        assert replay["media_skipped_existing"] == 2
        assert replay["opening_stock_docs_created"] == 0
        assert replay["opening_stock_docs_replayed"] >= 1
        assert replay["existing_retail_only_published"] == 0
        assert replay["inactive_cleanup"]["inactive_skus_deleted"] == []
        assert replay["orphan_media_purge"]["orphan_files_deleted"] == 0
