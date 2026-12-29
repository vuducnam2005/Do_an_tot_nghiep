"""Regression tests for +54 diverse Nano Banana products expansion: categories, SPxxxx codes, media, suppliers, stock & WAC cost."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import io
import json
from pathlib import Path
import sys

from PIL import Image
from sqlalchemy import func, select

from app.db.session import session_scope
from app.modules.commerce.models import (
    CommerceBranchListing,
    CommerceProductMedia,
    CommerceProductProfile,
)
from app.modules.inventory.models import StockBalance
from app.modules.products.models import Product, ProductCategory, ProductPriceAudit
from app.modules.purchasing.models import Supplier, SupplierProductTerm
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


def test_expand_catalog_nanobanana_54_idempotent_with_suppliers_stock_and_wac(
    commerce_env: CommerceTestEnv,
    tmp_path: Path,
) -> None:
    from unittest.mock import patch
    from scripts.expand_catalog_nanobanana_54 import run_expansion_nanobanana_54
    from scripts.reconcile_inventory import run_reconciliation

    env = commerce_env
    img_dir = tmp_path / "nb54_images"
    manifest_path = tmp_path / "nb54_manifest.json"

    sample_items = [
        {
            "sku": "DA22-P-0507",
            "category": "Trái cây sấy & Hạt dinh dưỡng",
            "brand_name": "Blue Diamond",
            "new_product_name": "Hạnh Nhân Rang Bơ Mật Ong Blue Diamond lon 130g",
            "pack_spec": "Lon 130g",
            "unit": "lon",
            "new_selling_price_vnd": 98000,
            "new_cost_price_vnd": 74000,
            "alt_text_vi": "Hạnh Nhân Rang Bơ Mật Ong Blue Diamond lon 130g chính hãng",
            "model_id": "gemini-nano-banana-3",
            "status": "VALIDATED",
            "color": (32, 92, 196),
        },
        {
            "sku": "DA22-P-0515",
            "category": "Thực phẩm tươi & Sơ chế đóng khay",
            "brand_name": "Ba Huân",
            "new_product_name": "Trứng Gà Tươi Sạch Diệt Khuẩn Ba Huân hộp 10 quả",
            "pack_spec": "Hộp 10 quả",
            "unit": "hộp",
            "new_selling_price_vnd": 36000,
            "new_cost_price_vnd": 27500,
            "alt_text_vi": "Trứng Gà Tươi Sạch Diệt Khuẩn Ba Huân hộp 10 quả",
            "model_id": "gemini-nano-banana-3",
            "status": "VALIDATED",
            "color": (212, 146, 74),
        },
        {
            "sku": "DA22-P-0523",
            "category": "Đặc sản vùng miền Việt Nam",
            "brand_name": "Tân Huê Viên",
            "new_product_name": "Bánh Pía Đậu Xanh Sầu Riêng Sóc Trăng Tân Huê Viên gói 400g",
            "pack_spec": "Gói 400g",
            "unit": "gói",
            "new_selling_price_vnd": 78000,
            "new_cost_price_vnd": 59000,
            "alt_text_vi": "Bánh Pía Đậu Xanh Sầu Riêng Sóc Trăng Tân Huê Viên gói 400g",
            "model_id": "gemini-nano-banana-3",
            "status": "VALIDATED",
            "color": (196, 48, 36),
        },
    ]

    manifest_items = []
    for item in sample_items:
        _make_webp(img_dir / f"{item['sku']}.webp", item["color"])
        row = {k: v for k, v in item.items() if k != "color"}
        manifest_items.append(row)

    manifest_path.write_text(
        json.dumps({"version": "test-nb54", "items": manifest_items}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with patch("scripts.expand_catalog_nanobanana_54.get_settings", return_value=env.settings):
        dry = run_expansion_nanobanana_54(
            manifest_path=manifest_path,
            images_dir=img_dir,
            apply=False,
            evidence_date=date(2026, 12, 25),
        )
        assert dry["ok"] is True
        assert dry["products_created"] == 3
        assert dry["categories_created"] == 3

        res1 = run_expansion_nanobanana_54(
            manifest_path=manifest_path,
            images_dir=img_dir,
            apply=True,
            evidence_date=date(2026, 12, 25),
        )
        assert res1["ok"] is True, res1
        assert res1["products_created"] == 3
        assert res1["media_inserted"] == 3
        assert res1["supplier_terms_created"] == 3
        assert res1["restock_total_units_added"] > 0
        assert res1["cost_declarations_created"] == 3
        assert res1["cost_declaration_errors"] == []

        # Second apply must be 100% idempotent
        res2 = run_expansion_nanobanana_54(
            manifest_path=manifest_path,
            images_dir=img_dir,
            apply=True,
            evidence_date=date(2026, 12, 25),
        )
        assert res2["ok"] is True, res2
        assert res2["products_created"] == 0
        assert res2["media_inserted"] == 0
        assert res2["supplier_terms_created"] == 0
        assert res2["restock_total_units_added"] == 0
        assert res2["cost_declarations_created"] == 0
        assert res2["cost_declarations_replayed_or_covered"] == 3

    with session_scope(env.settings) as session:
        recon = run_reconciliation(session, source_namespace=env.source_namespace)
        checks = recon["checks"]
        assert checks["ledger_equation_mismatches_count"] == 0, checks
        assert checks["transit_symmetric"] is True, checks
        assert checks["negative_or_overreserved_count"] == 0, checks
        assert checks["reservation_mismatches_count"] == 0, checks
        assert checks["duplicate_sales_issue_count"] == 0, checks
        assert checks["order_deduct_mismatches_count"] == 0, checks
        assert checks["orphan_published_inactive_skus_count"] == 0, checks
        assert checks["archived_or_nonstore_listed_count"] == 0, checks
        # Fixture seeds 1 pre-existing SKU-CAFE-01 without verified media; our 3 new SKUs all have verified media
        assert checks["published_missing_verified_media_count"] <= 1, checks

        for sku in ("DA22-P-0507", "DA22-P-0515", "DA22-P-0523"):
            prod = session.scalar(
                select(Product).where(
                    Product.source_namespace == env.source_namespace,
                    Product.external_product_id == sku,
                )
            )
            assert prod is not None
            assert prod.product_code.startswith("SP")
            prof = session.scalar(
                select(CommerceProductProfile).where(CommerceProductProfile.product_id == prod.id)
            )
            assert prof is not None and prof.is_published_online is True
            media = session.scalar(
                select(CommerceProductMedia).where(
                    CommerceProductMedia.product_id == prod.id,
                    CommerceProductMedia.is_primary.is_(True),
                )
            )
            assert media is not None and media.verified_at is not None
            term = session.scalar(
                select(SupplierProductTerm).where(
                    SupplierProductTerm.product_id == prod.id,
                    SupplierProductTerm.is_preferred.is_(True),
                )
            )
            assert term is not None
            bals = list(session.scalars(select(StockBalance).where(StockBalance.product_id == prod.id)).all())
            assert len(bals) >= 1
            for b in bals:
                assert b.on_hand_quantity > 0
                assert b.verified_costed_quantity == b.on_hand_quantity
                assert b.verified_cost_pool_amount == Decimal(b.on_hand_quantity) * prod.cost_price
