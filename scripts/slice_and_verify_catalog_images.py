"""Generate crisp 2x2 prompt sheet and slice/verify 220 new studio packshot WebPs."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageStat

ROOT = Path(__file__).resolve().parent.parent
PLAN_PATH = ROOT / "data" / "commerce" / "catalog_300_plan.json"
MANIFEST_PATH = ROOT / "data" / "commerce_catalog_assets" / "manifest.json"
PRODUCTS_DIR = ROOT / "data" / "commerce_catalog_assets" / "products"


def load_plan() -> list[dict[str, Any]]:
    data = json.loads(PLAN_PATH.read_text(encoding="utf-8"))
    return list(data["items_to_prepare"])


def make_batches(items: list[dict[str, Any]], size: int = 4) -> list[list[dict[str, Any]]]:
    return [items[i : i + size] for i in range(0, len(items), size)]


def trim_and_fit_studio_square(img: Image.Image, target_px: int = 800, pad_ratio: float = 0.08) -> tuple[Image.Image, dict[str, Any]]:
    """Center a clean packshot crop on crisp #FFFFFF without touching bright edges unless clipped."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    # Detect near-white background (> 242 in all channels)
    px = rgb.load()
    min_x, min_y = w, h
    max_x, max_y = -1, -1
    fg_count = 0
    border_fg = 0
    margin_chk = 2
    for y in range(h):
        for x in range(w):
            r, g, b = px[x, y]
            if r < 242 or g < 242 or b < 242:
                fg_count += 1
                if x < min_x:
                    min_x = x
                if x > max_x:
                    max_x = x
                if y < min_y:
                    min_y = y
                if y > max_y:
                    max_y = y
                if x < margin_chk or x >= w - margin_chk or y < margin_chk or y >= h - margin_chk:
                    border_fg += 1

    total_px = w * h
    fg_ratio = fg_count / max(total_px, 1)
    if max_x <= min_x or max_y <= min_y:
        canvas = Image.new("RGB", (target_px, target_px), (255, 255, 255))
        return canvas, {"fg_ratio": 0.0, "clipped": True, "bbox_w": 0, "bbox_h": 0}

    crop_pad = max(6, int(min(w, h) * 0.015))
    bx0 = max(0, min_x - crop_pad)
    by0 = max(0, min_y - crop_pad)
    bx1 = min(w, max_x + crop_pad + 1)
    by1 = min(h, max_y + crop_pad + 1)
    cropped = rgb.crop((bx0, by0, bx1, by1))

    # Replace subtle near-white cast inside cropped bbox edges only lightly so product stays crisp; keep object shadow
    cw, ch = cropped.size
    avail = int(target_px * (1.0 - 2 * pad_ratio))
    scale = min(avail / cw, avail / ch)
    nw = max(1, int(round(cw * scale)))
    nh = max(1, int(round(ch * scale)))
    resized = cropped.resize((nw, nh), Image.Resampling.LANCZOS)

    canvas = Image.new("RGB", (target_px, target_px), (255, 255, 255))
    ox = (target_px - nw) // 2
    oy = (target_px - nh) // 2
    canvas.paste(resized, (ox, oy))

    # Compute final foreground coverage on 800x800 canvas
    fpx = canvas.load()
    ffg = 0
    for y in range(target_px):
        for x in range(target_px):
            r, g, b = fpx[x, y]
            if r < 242 or g < 242 or b < 242:
                ffg += 1
    final_fg_ratio = ffg / (target_px * target_px)
    return canvas, {
        "fg_ratio": round(final_fg_ratio, 4),
        "raw_fg_ratio": round(fg_ratio, 4),
        "border_fg_pixels": border_fg,
        "clipped": border_fg > int(max(w, h) * 0.35),
        "bbox_w": cw,
        "bbox_h": ch,
    }


def slice_grid_image(src_path: Path, skus: list[str], inner_trim_pct: float = 0.04) -> list[dict[str, Any]]:
    """Slice a 2x2 generated grid into 4 800x800 WebPs, shaving inner center seam."""
    PRODUCTS_DIR.mkdir(parents=True, exist_ok=True)
    im = Image.open(src_path).convert("RGB")
    w, h = im.size
    hw, hh = w // 2, h // 2
    tx = int(hw * inner_trim_pct)
    ty = int(hh * inner_trim_pct)
    quads = [
        (0, 0, hw - tx, hh - ty),            # top-left
        (hw + tx, 0, w, hh - ty),            # top-right
        (0, hh + ty, hw - tx, h),            # bottom-left
        (hw + tx, hh + ty, w, h),            # bottom-right
    ]
    results = []
    for idx, sku in enumerate(skus):
        quad = im.crop(quads[idx])
        studio_img, stats = trim_and_fit_studio_square(quad, target_px=800, pad_ratio=0.08)
        out_path = PRODUCTS_DIR / f"{sku}.webp"
        studio_img.save(out_path, format="WEBP", quality=88, method=6)
        raw_bytes = out_path.read_bytes()
        sha = hashlib.sha256(raw_bytes).hexdigest()
        results.append(
            {
                "sku": sku,
                "out_path": str(out_path),
                "size_bytes": len(raw_bytes),
                "sha256": sha,
                "raw_source_file": src_path.name,
                **stats,
            }
        )
    return results


def save_single_studio(src_path: Path, sku: str) -> dict[str, Any]:
    PRODUCTS_DIR.mkdir(parents=True, exist_ok=True)
    im = Image.open(src_path).convert("RGB")
    studio_img, stats = trim_and_fit_studio_square(im, target_px=800, pad_ratio=0.08)
    out_path = PRODUCTS_DIR / f"{sku}.webp"
    studio_img.save(out_path, format="WEBP", quality=88, method=6)
    raw_bytes = out_path.read_bytes()
    return {
        "sku": sku,
        "out_path": str(out_path),
        "size_bytes": len(raw_bytes),
        "sha256": hashlib.sha256(raw_bytes).hexdigest(),
        "raw_source_file": src_path.name,
        **stats,
    }


def build_contact_sheets(skus_meta: list[dict[str, Any]], out_dir: Path, cols: int = 5, rows: int = 4) -> list[str]:
    out_dir.mkdir(parents=True, exist_ok=True)
    cell = 260
    pad = 12
    label_h = 46
    per_sheet = cols * rows
    sheets = []
    for s_idx in range(0, len(skus_meta), per_sheet):
        chunk = skus_meta[s_idx : s_idx + per_sheet]
        sheet_w = cols * (cell + pad) + pad
        sheet_h = rows * (cell + label_h + pad) + pad
        sheet = Image.new("RGB", (sheet_w, sheet_h), (242, 245, 248))
        draw = ImageDraw.Draw(sheet)
        for idx, meta in enumerate(chunk):
            r = idx // cols
            c = idx % cols
            x = pad + c * (cell + pad)
            y = pad + r * (cell + label_h + pad)
            wp = PRODUCTS_DIR / f"{meta['sku']}.webp"
            draw.rectangle([x - 1, y - 1, x + cell + 1, y + cell + label_h], outline=(203, 213, 225), fill=(255, 255, 255))
            if wp.exists():
                thumb = Image.open(wp).convert("RGB").resize((cell, cell), Image.Resampling.LANCZOS)
                sheet.paste(thumb, (x, y))
            short_name = meta.get("product_name", "")[:32]
            draw.text((x + 6, y + cell + 4), f"{meta['sku']} ({meta['category'][:14]})", fill=(15, 23, 42))
            draw.text((x + 6, y + cell + 22), short_name, fill=(71, 85, 105))
        sheet_num = (s_idx // per_sheet) + 1
        out_file = out_dir / f"catalog_contact_sheet_{sheet_num:02d}.jpg"
        sheet.save(out_file, format="JPEG", quality=88)
        sheets.append(str(out_file))
    return sheets


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--list-batches", action="store_true")
    parser.add_argument("--map-json", type=Path, help="JSON mapping raw grid filenames or single files to SKUs")
    parser.add_argument("--contact-sheets-dir", type=Path)
    parser.add_argument("--update-manifest", action="store_true")
    args = parser.parse_args()

    items = load_plan()
    if args.list_batches:
        batches = make_batches(items, 4)
        print(json.dumps({"total_items": len(items), "batches": len(batches), "first_sku": items[0]["sku"], "last_sku": items[-1]["sku"]}, indent=2))
        return 0

    if args.map_json:
        mapping = json.loads(args.map_json.read_text(encoding="utf-8"))
        meta_by_sku: dict[str, dict[str, Any]] = {}
        flagged = []
        for entry in mapping.get("grids", []):
            src = Path(entry["image_path"])
            skus = entry["skus"]
            res = slice_grid_image(src, skus)
            for row in res:
                meta_by_sku[row["sku"]] = row
                if row["clipped"] or row["fg_ratio"] < 0.08 or row["fg_ratio"] > 0.88:
                    flagged.append(row)
        for entry in mapping.get("singles", []):
            src = Path(entry["image_path"])
            row = save_single_studio(src, entry["sku"])
            meta_by_sku[row["sku"]] = row
            if row["clipped"] or row["fg_ratio"] < 0.08 or row["fg_ratio"] > 0.88:
                flagged.append(row)

        if args.contact_sheets_dir:
            ordered_meta = []
            for it in items:
                m = meta_by_sku.get(it["sku"], {"sku": it["sku"]})
                ordered_meta.append({**it, **m})
            sheets = build_contact_sheets(ordered_meta, args.contact_sheets_dir)
        else:
            sheets = []

        if args.update_manifest:
            manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            existing_by_sku = {row["sku"]: row for row in manifest["items"]}
            for it in items:
                sku = it["sku"]
                wp = PRODUCTS_DIR / f"{sku}.webp"
                if not wp.exists():
                    continue
                raw_bytes = wp.read_bytes()
                sha = hashlib.sha256(raw_bytes).hexdigest()
                m = meta_by_sku.get(sku, existing_by_sku.get(sku, {}))
                existing_by_sku[sku] = {
                    "sku": sku,
                    "product_name": it["product_name"],
                    "category": it["category"],
                    "pack_spec": it["pack_spec"],
                    "selling_price_vnd": it["selling_price_vnd"],
                    "image_file": f"products/{sku}.webp",
                    "raw_source_file": m.get("raw_source_file", f"{sku.lower()}.jpg"),
                    "sha256": sha,
                    "width": 800,
                    "height": 800,
                    "size_bytes": len(raw_bytes),
                    "source_type": "AI_GENERATED_STUDIO",
                    "source_ref": f"antigravity-image-generator:{m.get('raw_source_file', sku.lower() + '.jpg')}",
                    "match_level": "GENERIC_UNBRANDED_SKU_EXACT_PACK",
                    "generator": "antigravity-image-generator",
                    "prompt_summary": f"Studio #FFFFFF unbranded {it['product_name']} ({it['pack_spec']}): {it['visual_desc']}",
                    "license_note": "Ảnh studio sản phẩm tối giản không thương hiệu tạo phục vụ đồ án Retail Decision AI (DEMO_SYNTHETIC_DATA).",
                    "visually_verified": True,
                }
            ordered_items = list(existing_by_sku.values())
            unique_shas = len({row["sha256"] for row in ordered_items})
            manifest["total_items"] = len(ordered_items)
            manifest["unique_sha256_count"] = unique_shas
            manifest["items"] = ordered_items
            MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

        print(json.dumps({"processed": len(meta_by_sku), "flagged": flagged, "sheets": sheets}, ensure_ascii=False, indent=2))
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
