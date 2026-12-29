"""Regression tests for branded catalog/price/media replacement, idempotency, sales sync, and media RBAC."""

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
from sqlalchemy import select

from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.commerce.media_utils import store_validated_commerce_image
from app.modules.commerce.models import CommerceProductMedia, CommerceProductProfile
from app.modules.products.models import Product, ProductPriceAudit
from app.modules.sales.models import SalesImportBatch, SalesOrder, SalesOrderItem
from tests.commerce.conftest import CommerceTestEnv

_REPO_ROOT = Path(__file__).resolve().parents[4]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))


def _make_test_webp(path: Path, color: tuple[int, int, int]) -> bytes:
    buf = io.BytesIO()
    img = Image.new("RGB", (800, 800), (255, 255, 255))
    # Draw centered colored product box occupying ~75% of frame
    for x in range(150, 650):
        for y in range(120, 680):
            img.putpixel((x, y), color)
    img.save(buf, format="WEBP", quality=90)
    raw = buf.getvalue()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)
    return raw


def test_replace_catalog_brands_prices_media_and_sales_sync_idempotent(
    commerce_env: CommerceTestEnv,
    tmp_path: Path,
) -> None:
    from scripts.replace_catalog_brands_and_media import run_update

    env = commerce_env
    staged_dir = tmp_path / "staged_webp"
    new_webp = staged_dir / f"{env.prod_sku}.webp"
    _make_test_webp(new_webp, (220, 45, 35))

    # Seed an old media record + one historical sales order referencing env.prod_sku
    with session_scope(env.settings) as session:
        admin = session.scalar(select(AuthUser).where(AuthUser.is_admin.is_(True)).limit(1))
        assert admin is not None
        old_raw = _make_test_webp(tmp_path / "old.webp", (80, 120, 200))
        main_rel, thumb_rel, mime, sz, old_sha, w, h = store_validated_commerce_image(
            settings=env.settings,
            raw_bytes=old_raw,
            subdir="products",
        )
        old_media = CommerceProductMedia(
            public_id=f"cmed_{secrets.token_hex(10)}",
            source_namespace=env.source_namespace,
            product_id=env.prod_id,
            storage_relpath=main_rel,
            thumbnail_relpath=thumb_rel,
            mime_type=mime,
            size_bytes=sz,
            sha256_hex=old_sha,
            width=w,
            height=h,
            alt_text="Ảnh cũ",
            sort_order=0,
            is_primary=True,
            source_type="PROJECT_ASSET",
            match_level="CATEGORY_ILLUSTRATION",
            uploaded_by_user_id=admin.id,
            created_at=datetime.now(timezone.utc),
        )
        session.add(old_media)

        batch = SalesImportBatch(
            public_id=f"imp_{secrets.token_hex(10)}",
            source_namespace=env.source_namespace,
            source_profile="standard_retail_vnd",
            data_classification="DEMO_SYNTHETIC_DATA",
            currency="VND",
            original_filename="seed.csv",
            file_checksum_sha256="a" * 64,
            file_size_bytes=128,
            raw_artifact_relpath="bronze/seed.csv",
            import_status="COMMITTED",
            publish_status="PUBLISHED",
            created_by_user_id=admin.id,
        )
        session.add(batch)
        session.flush()
        order = SalesOrder(
            public_id=f"ord_{secrets.token_hex(10)}",
            source_namespace=env.source_namespace,
            external_order_id="EXT-ORD-001",
            order_date=date(2026, 11, 10),
            channel="POS_HN01",
            currency="VND",
            data_classification="DEMO_SYNTHETIC_DATA",
            item_count=1,
            total_quantity=3,
            total_revenue=Decimal("150000"),
            content_hash_sha256="b" * 64,
            import_batch_id=batch.id,
        )
        session.add(order)
        session.flush()
        session.add(
            SalesOrderItem(
                order_id=order.id,
                product_id=env.prod_sku,
                product_name="Tên cũ chưa chuẩn hóa",
                category="Đồ uống",
                quantity=3,
                unit_price=Decimal("50000"),
                line_revenue=Decimal("150000"),
                source_row_number=2,
            )
        )
        session.commit()
        old_media_pub = old_media.public_id

    manifest_path = tmp_path / "manifest.json"
    archive_path = tmp_path / "archive.json"
    manifest_payload = {
        "model_id": "gemini-nano-banana-3",
        "prompt_version": "branded-vn-v1",
        "items": [
            {
                "sku": env.prod_sku,
                "product_public_id": env.prod_pub,
                "category": "Đồ uống",
                "brand_name": "Aquafina",
                "new_product_name": "Nước tinh khiết Aquafina chai 500ml",
                "pack_spec": "Chai 500ml",
                "unit": "Chai",
                "new_selling_price_vnd": 6000,
                "new_cost_price_vnd": 4500,
                "alt_text_vi": "Nước tinh khiết Aquafina chai 500ml chính hãng",
                "status": "VALIDATED",
                "model_id": "gemini-3-pro-image",
                "prompt_version": "branded-vn-v1",
            }
        ],
    }
    manifest_path.write_text(json.dumps(manifest_payload, ensure_ascii=False), encoding="utf-8")

    with patch("scripts.replace_catalog_brands_and_media.get_settings", return_value=env.settings):
        # 1) Dry-run must NOT mutate DB
        dry = run_update(
            manifest_path=manifest_path,
            images_dir=staged_dir,
            namespace_override=env.source_namespace,
            apply=False,
            update_names=True,
            update_prices=True,
            replace_media=True,
            sync_sales_revenue=True,
            publish_gold=False,
            only_skus=None,
            archive_out=None,
        )
        assert dry["ok"] is True
        assert dry["names_updated"] == 1
        assert dry["prices_updated"] == 1
        assert dry["media_replaced"] == 1
        assert dry["sales_sync"]["sales_orders_updated"] == 1
        assert dry["sales_sync"]["new_total_revenue_vnd"] == 18000

        with session_scope(env.settings) as session:
            prod = session.scalar(select(Product).where(Product.id == env.prod_id))
            assert prod is not None and prod.brand_name != "Aquafina"

        # 2) Apply updates names, prices, media, archives old media, syncs sales
        applied = run_update(
            manifest_path=manifest_path,
            images_dir=staged_dir,
            namespace_override=env.source_namespace,
            apply=True,
            update_names=True,
            update_prices=True,
            replace_media=True,
            sync_sales_revenue=True,
            publish_gold=False,
            only_skus=None,
            archive_out=archive_path,
        )
        assert applied["ok"] is True, applied
        assert applied["media_replaced"] == 1
        assert applied["media_old_records_archived"] == 1
        assert applied["models_used_counts"] == {"gemini-3-pro-image": 1}
        assert archive_path.is_file()
        archived_doc = json.loads(archive_path.read_text(encoding="utf-8"))
        assert archived_doc["items"][0]["old_media_id"] == old_media_pub

        with session_scope(env.settings) as session:
            prod = session.scalar(select(Product).where(Product.id == env.prod_id))
            assert prod is not None
            assert prod.product_name == "Nước tinh khiết Aquafina chai 500ml"
            assert prod.brand_name == "Aquafina"
            assert prod.selling_price == Decimal("6000.00")
            assert prod.cost_price == Decimal("4500.00")

            audits = list(
                session.scalars(
                    select(ProductPriceAudit).where(ProductPriceAudit.product_id == env.prod_id)
                ).all()
            )
            assert len(audits) >= 1

            medias = list(
                session.scalars(
                    select(CommerceProductMedia).where(CommerceProductMedia.product_id == env.prod_id)
                ).all()
            )
            assert len(medias) == 1
            assert medias[0].public_id != old_media_pub
            assert medias[0].source_type == "AI_GENERATED_STUDIO"
            assert "gemini-3-pro-image" in (medias[0].license_note or "")
            new_media_pub = medias[0].public_id

            ord_after = session.scalar(select(SalesOrder).where(SalesOrder.external_order_id == "EXT-ORD-001"))
            assert ord_after is not None
            assert Decimal(ord_after.total_revenue) == Decimal("18000")

        # 3) Idempotent second run skips everything cleanly without duplicating media
        replay = run_update(
            manifest_path=manifest_path,
            images_dir=staged_dir,
            namespace_override=env.source_namespace,
            apply=True,
            update_names=True,
            update_prices=True,
            replace_media=True,
            sync_sales_revenue=True,
            publish_gold=False,
            only_skus=None,
            archive_out=None,
        )
        assert replay["ok"] is True
        assert replay["names_updated"] == 0
        assert replay["prices_updated"] == 0
        assert replay["media_replaced"] == 0
        assert replay["media_skipped_idempotent"] == 1
        assert replay["sales_sync"]["sales_orders_updated"] == 0

    # 4) Verify Retail /api/v1/products & /api/v1/products/media RBAC + Storefront unpublished protection
    r_list = env.client.get("/api/v1/products", headers=env.admin_user)
    assert r_list.status_code == 200, r_list.text
    matched = [x for x in r_list.json()["items"] if x["external_product_id"] == env.prod_sku]
    assert len(matched) == 1
    assert matched[0]["brand_name"] == "Aquafina"
    assert matched[0]["primary_thumbnail_url"] == f"/api/v1/products/media/{new_media_pub}/thumb"

    # Unauthenticated cannot fetch internal products media
    r_unauth = env.client.get(f"/api/v1/products/media/{new_media_pub}/thumb")
    assert r_unauth.status_code == 401

    # Customer cannot fetch internal products media
    r_cust = env.client.get(f"/api/v1/products/media/{new_media_pub}/thumb", headers=env.customer_a)
    assert r_cust.status_code in (401, 403)

    # Internal staff (even non-admin staff_a_user) can fetch product thumbnail cleanly
    r_staff = env.client.get(f"/api/v1/products/media/{new_media_pub}/thumb", headers=env.staff_a_user)
    assert r_staff.status_code == 200
    assert r_staff.headers.get("content-type", "").startswith("image/webp")
    assert r_staff.headers.get("x-content-type-options") == "nosniff"

    # Public storefront serves media ONLY while published online
    r_pub_ok = env.client.get(f"/api/v1/storefront/media/{new_media_pub}/main")
    assert r_pub_ok.status_code == 200

    with session_scope(env.settings) as session:
        prof = session.scalar(
            select(CommerceProductProfile).where(CommerceProductProfile.product_id == env.prod_id)
        )
        assert prof is not None
        prof.is_published_online = False
        session.commit()

    r_pub_hidden = env.client.get(f"/api/v1/storefront/media/{new_media_pub}/main")
    assert r_pub_hidden.status_code == 404
    # Internal staff STILL sees unpublished product thumbnail on Retail /products
    r_staff_still_ok = env.client.get(f"/api/v1/products/media/{new_media_pub}/thumb", headers=env.admin_user)
    assert r_staff_still_ok.status_code == 200
