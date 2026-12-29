"""Audit commerce product media for SHA-256 duplicates, perceptual similarity, dimensions, and pack-vs-image mismatches.

Rules enforced (Section 9):
- Two published SKUs with different quantity_per_package MUST NOT share the same primary image SHA-256.
- Two published SKUs with different volume_ml MUST NOT share the same primary image SHA-256.
- Two published SKUs with different weight_g MUST NOT share the same primary image SHA-256.
- Two published SKUs with different color or flavor MUST NOT share the same primary image SHA-256.
- Single-unit images MUST NOT be used for multi-pack/set/combo/case SKUs.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import sys
from typing import Any

from PIL import Image
from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER_APP_DIR = Path("/app")
API_ROOT = CONTAINER_APP_DIR if (CONTAINER_APP_DIR / "app").is_dir() else (REPO_ROOT / "services" / "api")
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.modules.commerce.models import (  # noqa: E402
    CommerceBranchListing,
    CommerceProductMedia,
    CommerceProductProfile,
)
from app.modules.products.models import Product, ProductCategory, ProductVariant  # noqa: E402

import app.modules.audit.models  # noqa: E401,E402,F401
import app.modules.customers.models  # noqa: E401,E402,F401
import app.modules.finance.models  # noqa: E401,E402,F401
import app.modules.inventory.models  # noqa: E401,E402,F401
import app.modules.marketing.models  # noqa: E401,E402,F401
import app.modules.organization.models  # noqa: E401,E402,F401
import app.modules.product_recommender.models  # noqa: E401,E402,F401
import app.modules.replenishment.models  # noqa: E401,E402,F401
import app.modules.simulation.models  # noqa: E401,E402,F401
import app.modules.tenant.models  # noqa: E401,E402,F401

VOL_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(ml|lít|lit|l)\b", re.IGNORECASE)
WT_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*(kg|g|gr|gram)\b", re.IGNORECASE)
FLAVOR_KEYWORDS = (
    "vị bò", "vị gà", "vị tôm", "vị heo", "vị sườn", "vị cua", "vị hải sản", "vị kim chi",
    "vị chua cay", "vị sa tế", "vị cay", "vị cam", "vị chanh", "vị dâu", "vị socola", "vị sô cô la",
    "vị vani", "vị trà xanh", "vị matcha", "vị đào", "vị vải", "vị nho", "vị táo", "vị xoài",
    "vị dừa", "vị phô mai", "vị truyền thống", "vị nguyên bản", "ít đường", "không đường", "có đường",
    "bạc hà", "hương hoa", "hương chanh", "hương sả", "mật ong", "gừng", "đậu nành",
)
COLOR_KEYWORDS = (
    "màu trắng", "màu đen", "màu xanh dương", "màu xanh lá", "màu xanh", "màu đỏ",
    "màu hồng", "màu vàng", "màu cam", "màu tím", "màu xám", "màu bạc", "trong suốt",
)


def parse_volume_ml(text: str) -> float | None:
    m = VOL_RE.search(text or "")
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    unit = m.group(2).lower()
    return val * 1000.0 if unit in ("l", "lit", "lít") else val


def parse_weight_g(text: str) -> float | None:
    m = WT_RE.search(text or "")
    if not m:
        return None
    val = float(m.group(1).replace(",", "."))
    unit = m.group(2).lower()
    return val * 1000.0 if unit == "kg" else val


def parse_quantity_per_package(name: str, pack_spec: str | None, unit: str | None) -> int:
    combined = f"{pack_spec or ''} | {name}"
    m_multi = re.search(r"(\d+)\s*thùng\s*\((\d+)\s*(chai|lon|hộp|gói|túi|chiếc)\)", combined, re.IGNORECASE)
    if m_multi:
        return int(m_multi.group(2))
    for src in (pack_spec or "", name):
        if not src:
            continue
        m = re.search(
            r"(?:combo|lốc|bộ|thùng|nửa thùng|gói|vỉ|hộp)\s+(\d+)\s*"
            r"(chai|lon|hộp|gói|túi|chiếc|bình|ly|tô|hũ|lọ|tuýp|vỉ|cuộn|thanh|bao|bộ|lốc|thùng|miếng|viên|cây|đôi|cuốn|ram|bánh|can|bịch|sản phẩm)",
            src,
            re.IGNORECASE,
        )
        if m:
            return int(m.group(1))
        m2 = re.search(r"(\d+)\s*(chai|lon|hộp|gói|túi|chiếc|bình|ly|tô|hũ|lọ|cuộn|miếng|viên)\s*[x×]", src, re.IGNORECASE)
        if m2:
            return int(m2.group(1))
        m3 = re.search(r"(?:lốc|bộ|thùng|combo|vỉ)\s+(\d+)\b", src, re.IGNORECASE)
        if m3:
            return int(m3.group(1))
    return 1


def extract_keywords(text: str, keywords: tuple[str, ...]) -> str | None:
    low = (text or "").lower()
    hits = [k for k in keywords if k in low]
    return ", ".join(hits) if hits else None


def compute_dhash_hex(img_path: Path, hash_size: int = 8) -> str | None:
    if not img_path.is_file():
        return None
    try:
        with Image.open(img_path) as im:
            rgb = im.convert("RGB")
            w, h = rgb.size
            # Crop near-white studio margin before hashing so bottle shapes don't collapse
            px = rgb.load()
            min_x, min_y, max_x, max_y = w, h, -1, -1
            for y in range(0, h, 2):
                for x in range(0, w, 2):
                    r, g, b = px[x, y]
                    if r < 245 or g < 245 or b < 245:
                        if x < min_x:
                            min_x = x
                        if x > max_x:
                            max_x = x
                        if y < min_y:
                            min_y = y
                        if y > max_y:
                            max_y = y
            if max_x > min_x and max_y > min_y:
                rgb = rgb.crop((min_x, min_y, max_x + 1, max_y + 1))
            gray = rgb.convert("L").resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
            data = list(gray.getdata())
            bits = 0
            for row in range(hash_size):
                for col in range(hash_size):
                    bits = (bits << 1) | (1 if data[row * (hash_size + 1) + col] > data[row * (hash_size + 1) + col + 1] else 0)
            return f"{bits:016x}"
    except Exception:
        return None


def audit_commerce_media(
    *,
    source_namespace: str,
    published_only: bool = True,
    compute_phash: bool = False,
) -> dict[str, Any]:
    settings = get_settings()
    storage_root = settings.commerce_storage_dir.resolve()
    items: list[dict[str, Any]] = []
    hash_groups: dict[str, list[dict[str, Any]]] = defaultdict(list)

    with session_scope(settings) as session:
        q = (
            select(Product, ProductCategory, CommerceProductProfile)
            .join(ProductCategory, ProductCategory.id == Product.category_id)
            .outerjoin(CommerceProductProfile, CommerceProductProfile.product_id == Product.id)
            .where(Product.source_namespace == source_namespace)
            .order_by(Product.id.asc())
        )
        if published_only:
            q = q.where(Product.status == "ACTIVE", CommerceProductProfile.is_published_online.is_(True))

        prod_rows = session.execute(q).all()
        prod_ids = [int(p.id) for p, _, _ in prod_rows]

        media_by_prod: dict[int, list[CommerceProductMedia]] = defaultdict(list)
        if prod_ids:
            media_rows = session.scalars(
                select(CommerceProductMedia)
                .where(CommerceProductMedia.product_id.in_(prod_ids))
                .order_by(
                    CommerceProductMedia.product_id.asc(),
                    CommerceProductMedia.is_primary.desc(),
                    CommerceProductMedia.sort_order.asc(),
                    CommerceProductMedia.id.asc(),
                )
            ).all()
            for m in media_rows:
                media_by_prod[int(m.product_id)].append(m)

        variants_by_prod: dict[int, list[ProductVariant]] = defaultdict(list)
        if prod_ids:
            v_rows = session.scalars(
                select(ProductVariant).where(ProductVariant.product_id.in_(prod_ids))
            ).all()
            for v in v_rows:
                variants_by_prod[int(v.product_id)].append(v)

        listings_count: dict[int, int] = defaultdict(int)
        if prod_ids:
            l_rows = session.scalars(
                select(CommerceBranchListing).where(
                    CommerceBranchListing.product_id.in_(prod_ids),
                    CommerceBranchListing.is_listed.is_(True),
                )
            ).all()
            for bl in l_rows:
                listings_count[int(bl.product_id)] += 1

        for p, cat, prof in prod_rows:
            medias = media_by_prod.get(int(p.id), [])
            primary = medias[0] if medias else None
            qty = parse_quantity_per_package(p.product_name, p.pack_spec, p.unit)
            vol_ml = parse_volume_ml(f"{p.product_name} {p.pack_spec or ''}")
            wt_g = parse_weight_g(f"{p.product_name} {p.pack_spec or ''}")
            flavor = extract_keywords(p.product_name, FLAVOR_KEYWORDS)
            color = extract_keywords(p.product_name, COLOR_KEYWORDS)
            is_multi = (
                qty > 1
                or (p.unit or "").lower() in ("combo", "lốc", "bộ", "thùng")
                or bool(re.search(r"\b(combo|lốc|bộ|thùng|nửa thùng)\b", f"{p.pack_spec or ''} {p.product_name}", re.IGNORECASE))
            )

            disk_exists = False
            thumb_exists = False
            disk_sha_ok = False
            phash_hex = None
            aspect_ratio = None
            if primary:
                main_path = storage_root / primary.storage_relpath
                thumb_path = storage_root / primary.thumbnail_relpath
                disk_exists = main_path.is_file()
                thumb_exists = thumb_path.is_file()
                if disk_exists:
                    disk_sha = hashlib.sha256(main_path.read_bytes()).hexdigest()
                    disk_sha_ok = (disk_sha == primary.sha256_hex)
                    if compute_phash:
                        phash_hex = compute_dhash_hex(main_path)
                if primary.height > 0:
                    aspect_ratio = round(primary.width / primary.height, 4)

            entry = {
                "product_id": int(p.id),
                "product_public_id": p.public_id,
                "variant_id": int(primary.variant_id) if (primary and primary.variant_id) else None,
                "SKU": p.external_product_id,
                "product_name": p.product_name,
                "category": cat.name,
                "brand": p.brand_name,
                "unit_type": p.unit,
                "quantity_per_package": qty,
                "volume_ml": vol_ml,
                "weight_g": wt_g,
                "color": color,
                "flavor": flavor,
                "package_description": p.pack_spec,
                "is_multipack": is_multi,
                "is_published_online": bool(prof.is_published_online) if prof else False,
                "branch_listings_count": listings_count.get(int(p.id), 0),
                "current_media_ids": [int(m.id) for m in medias],
                "current_image_hashes": [m.sha256_hex for m in medias],
                "primary_media_id": int(primary.id) if primary else None,
                "primary_storage_relpath": primary.storage_relpath if primary else None,
                "primary_mime_type": primary.mime_type if primary else None,
                "primary_width": int(primary.width) if primary else None,
                "primary_height": int(primary.height) if primary else None,
                "primary_aspect_ratio": aspect_ratio,
                "primary_phash_hex": phash_hex,
                "disk_exists": disk_exists,
                "thumb_exists": thumb_exists,
                "disk_sha_ok": disk_sha_ok,
                "image_status": "VALID" if (primary and disk_exists and thumb_exists and disk_sha_ok) else ("MISSING" if not primary else "BROKEN_FILE"),
                "image_generation_required": not bool(primary and disk_exists),
            }
            items.append(entry)
            if primary and primary.sha256_hex:
                hash_groups[primary.sha256_hex].append(entry)

    duplicate_hash_violations: list[dict[str, Any]] = []
    single_image_for_multipack: list[str] = []
    missing_media = [x["SKU"] for x in items if not x["current_media_ids"]]
    broken_files = [x["SKU"] for x in items if x["current_media_ids"] and (not x["disk_exists"] or not x["thumb_exists"] or not x["disk_sha_ok"])]

    for sha, grp in hash_groups.items():
        if len(grp) <= 1:
            continue
        qtys = {x["quantity_per_package"] for x in grp}
        vols = {x["volume_ml"] for x in grp}
        wts = {x["weight_g"] for x in grp}
        flavors = {x["flavor"] for x in grp}
        colors = {x["color"] for x in grp}
        units = {x["unit_type"] for x in grp}
        reasons = []
        if len(qtys) > 1 or len(units) > 1:
            reasons.append("DIFF_QUANTITY_OR_UNIT")
        if len(vols) > 1:
            reasons.append("DIFF_VOLUME")
        if len(wts) > 1:
            reasons.append("DIFF_WEIGHT")
        if len(flavors) > 1 or len(colors) > 1:
            reasons.append("DIFF_FLAVOR_OR_COLOR")
        if not reasons:
            reasons.append("DUPLICATE_PRIMARY_HASH")

        has_single = any(not x["is_multipack"] for x in grp)
        for x in grp:
            if has_single and x["is_multipack"]:
                single_image_for_multipack.append(x["SKU"])
                x["image_status"] = "SINGLE_IMAGE_USED_FOR_MULTIPACK"
                x["image_generation_required"] = True
            elif reasons:
                x["image_status"] = "DUPLICATE_HASH_VIOLATION"
                x["image_generation_required"] = True

        duplicate_hash_violations.append({
            "sha256_hex": sha,
            "reasons": reasons,
            "skus": [
                {
                    "sku": x["SKU"],
                    "product_name": x["product_name"],
                    "qty": x["quantity_per_package"],
                    "unit": x["unit_type"],
                    "vol_ml": x["volume_ml"],
                    "wt_g": x["weight_g"],
                }
                for x in grp
            ],
        })

    ok = (
        len(missing_media) == 0
        and len(broken_files) == 0
        and len(duplicate_hash_violations) == 0
        and len(single_image_for_multipack) == 0
    )

    return {
        "audited_at": datetime.now(timezone.utc).isoformat(),
        "source_namespace": source_namespace,
        "published_only": published_only,
        "ok": ok,
        "summary": {
            "total_skus": len(items),
            "single_unit_skus": sum(1 for x in items if not x["is_multipack"]),
            "multipack_skus": sum(1 for x in items if x["is_multipack"]),
            "distinct_primary_hashes": len(hash_groups),
            "missing_media_count": len(missing_media),
            "broken_files_count": len(broken_files),
            "duplicate_hash_groups_count": len(duplicate_hash_violations),
            "single_image_for_multipack_count": len(single_image_for_multipack),
        },
        "missing_media": missing_media,
        "broken_files": broken_files,
        "single_image_for_multipack": single_image_for_multipack,
        "duplicate_hash_violations": duplicate_hash_violations,
        "items": items,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit commerce product media hashes, integrity, and pack-spec alignment.")
    parser.add_argument("--namespace", default="student_retail_v2_1")
    parser.add_argument("--all", action="store_true", help="Include unpublished/inactive SKUs too.")
    parser.add_argument("--phash", action="store_true", help="Compute cropped foreground dHash for every SKU.")
    parser.add_argument("--out", type=Path, help="Optional JSON report output path.")
    parser.add_argument("--strict", action="store_true", help="Exit non-zero if any audit violation exists.")
    args = parser.parse_args()

    report = audit_commerce_media(
        source_namespace=args.namespace,
        published_only=not args.all,
        compute_phash=args.phash,
    )
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"ok": report["ok"], "summary": report["summary"]}, ensure_ascii=False, indent=2))
    if args.strict and not report["ok"]:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
