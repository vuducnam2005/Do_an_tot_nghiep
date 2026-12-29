"""Unit & safety tests for SKU pack-spec parsing and commerce media duplicate-hash auditing."""

from __future__ import annotations

import importlib.util
from pathlib import Path
import sys

REPO_ROOT = Path(__file__).resolve().parents[4]


def _load_script(name: str, relpath: str):
    path = REPO_ROOT / relpath
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_parse_quantity_volume_and_weight_pack_specs() -> None:
    audit_mod = _load_script("audit_commerce_media_mod", "scripts/audit_commerce_media.py")

    assert audit_mod.parse_quantity_per_package("Bình nước thể thao nhựa Tritan LocknLock 750ml", "Chiếc 750 ml", "chiếc") == 1
    assert audit_mod.parse_quantity_per_package("Bình nước thể thao nhựa Tritan LocknLock 750ml (Bộ 4 chiếc)", "Bộ 4 chiếc", "bộ") == 4
    assert audit_mod.parse_quantity_per_package("Bình nước thể thao nhựa Tritan LocknLock 750ml (Combo 10 chiếc văn phòng)", "Combo 10 chiếc", "combo") == 10
    assert audit_mod.parse_quantity_per_package("Nước tinh khiết Aquafina chai 500ml (Lốc 6 chai tiêu chuẩn)", "Lốc 6 chai", "lốc") == 6
    assert audit_mod.parse_quantity_per_package("Nước tinh khiết Aquafina chai 500ml (Lốc 8 chai)", "Lốc 8 chai", "lốc") == 8
    assert audit_mod.parse_quantity_per_package("Bia Heineken Silver lon cao 330ml (Thùng 24 lon chính hãng)", "Thùng 24 lon", "thùng") == 24
    assert audit_mod.parse_quantity_per_package("Sữa tươi Vinamilk 100% Không Đường thùng 48 hộp 180ml", "Thùng 48 hộp", "thùng") == 48

    assert audit_mod.parse_volume_ml("Trà xanh Không Độ chai 450ml") == 450.0
    assert audit_mod.parse_volume_ml("Nước Tương Maggi Đậu Nành Đậm Đặc chai 700ml") == 700.0
    assert audit_mod.parse_volume_ml("Bình nước thể thao nhựa Tritan LocknLock 750ml") == 750.0
    assert audit_mod.parse_volume_ml("Nước khoáng thiên nhiên LaVie chai 1.5L") == 1500.0
    assert audit_mod.parse_volume_ml("Dầu Ăn Thực Vật Tường An Cooking Oil chai 1L") == 1000.0

    assert audit_mod.parse_weight_g("Gạo trắng thơm A An túi 5kg") == 5000.0
    assert audit_mod.parse_weight_g("Mì khoai tây Omachi Xốt Bò Hầm gói 80g") == 80.0


def test_pack_spec_24_manifest_integrity_and_unique_hashes() -> None:
    import json

    manifest_path = REPO_ROOT / "data" / "commerce" / "pack_spec_24_manifest.json"
    assert manifest_path.is_file()
    doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = doc["items"]
    assert len(items) == 24
    assert doc["total_validated"] == 24

    shas = [x["sha256_hex"] for x in items]
    assert len(set(shas)) == 24, "Every validated multi-pack SKU must have a unique SHA-256"

    for item in items:
        assert item["status"] == "VALIDATED"
        assert item["quantity_per_package"] >= 2
        assert item["width"] == 800 and item["height"] == 800
        assert item["sha256_hex"] != item.get("old_sha256"), f"{item['sku']} must not reuse parent single-unit hash"


def test_pack_spec_84_manifest_integrity_and_zero_cross_manifest_overlap() -> None:
    import json

    m24_path = REPO_ROOT / "data" / "commerce" / "pack_spec_24_manifest.json"
    m84_path = REPO_ROOT / "data" / "commerce" / "pack_spec_84_manifest.json"
    assert m84_path.is_file()

    m24 = json.loads(m24_path.read_text(encoding="utf-8"))
    m84 = json.loads(m84_path.read_text(encoding="utf-8"))
    items24 = [x for x in m24["items"] if x["status"] == "VALIDATED"]
    items84 = [x for x in m84["items"] if x["status"] == "VALIDATED"]

    assert len(items84) >= 77
    assert m84["total_validated"] == len(items84)

    all_items = items24 + items84
    all_skus = [x["sku"] for x in all_items]
    all_shas = [x["sha256_hex"] for x in all_items]
    assert len(set(all_skus)) == len(all_items), "No duplicate SKU across pack-spec manifests"
    assert len(set(all_shas)) == len(all_items), "Every validated multi-pack SKU across all manifests must have a unique SHA-256"

    categories_covered = {x["category"] for x in all_items if x.get("category")}
    assert len(categories_covered) == 19, f"Expected all 19 categories covered, got {len(categories_covered)}"

    for item in items84:
        assert item["quantity_per_package"] >= 2
        assert item["width"] == 800 and item["height"] == 800
        assert item["sha256_hex"] != item.get("old_sha256"), f"{item['sku']} must not reuse parent single-unit hash"
