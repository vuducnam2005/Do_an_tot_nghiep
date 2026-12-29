"""Verified, bounded, offline-ready product thumbnail embedding for Excel workbooks.

Security & Honesty guarantees:
1. Reads ONLY local files strictly confined under `settings.commerce_storage_dir` via
   `resolve_safe_commerce_path` (blocks path traversal, external SSRF, arbitrary file paths).
2. Validates file size (<= 8 MB), pixel count (<= 25 MP), and Pillow format (WEBP/PNG/JPEG).
3. Enforces SKU/pack-spec accuracy: NEVER embeds a shared single-unit base image onto a
   multi-unit pack/combo/lốc/thùng variant (rows marked `brand-pack-variant:` or secondary
   variants sharing the base product's image file are honestly reported as missing dedicated
   pack imagery and rendered as "Chưa có ảnh").
4. Deduplicates thumbnails across sheets and across requests using a bounded LRU cache and
   bounded ThreadPoolExecutor concurrency (max 4 workers).
5. Embeds PNG bytes directly into the workbook (`object_position: 1` -> Move and size with
   cells) so files open 100% offline with zero URLs/tokens and filter/sort cleanly.
"""

from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
import hashlib
import io
from pathlib import Path
import threading
from typing import Any

from PIL import Image, ImageOps
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.commerce.media_utils import (
    MAX_IMAGE_DIM,
    MAX_PRODUCT_IMAGE_BYTES,
    resolve_safe_commerce_path,
)
from app.modules.commerce.models import CommerceProductMedia
from app.modules.products.models import Product

Image.MAX_IMAGE_PIXELS = 25_000_000

_ALLOWED_PIL_FORMATS = frozenset({"WEBP", "PNG", "JPEG"})
_MAX_THUMB_WORKERS = 4
_THUMB_CACHE_MAX_ENTRIES = 2048
_THUMB_CACHE_LOCK = threading.Lock()
_THUMB_CACHE: OrderedDict[tuple[str, int, int, int], bytes] = OrderedDict()

# Standard Excel thumbnail box: 64x64 px inside 12.5-char col (~92px) x 58pt row (~77px)
DEFAULT_THUMB_BOX_PX = 64
DEFAULT_IMAGE_COL_WIDTH = 12.5
DEFAULT_IMAGE_ROW_HEIGHT_PT = 58.0


@dataclass(frozen=True)
class VerifiedMediaAsset:
    """Validated media reference eligible for offline embedding into Excel."""

    product_db_id: int
    external_product_id: str
    product_code: str
    media_public_id: str
    storage_relpath: str
    thumbnail_relpath: str
    sha256_hex: str
    match_level: str


@dataclass
class PreparedExcelMediaContext:
    """Prepared thumbnail bytes and honest coverage audit for a single Excel export."""

    thumbnails_by_product_id: dict[int, tuple[str, bytes]] = field(default_factory=dict)
    thumbnails_by_external_id: dict[str, tuple[str, bytes]] = field(default_factory=dict)
    thumbnails_by_product_code: dict[str, tuple[str, bytes]] = field(default_factory=dict)
    total_products_checked: int = 0
    valid_embedded_count: int = 0
    missing_media_count: int = 0
    excluded_shared_pack_variant_count: int = 0
    corrupt_or_unreadable_count: int = 0
    missing_product_codes_sample: list[str] = field(default_factory=list)

    def get_for_product(
        self,
        *,
        product_db_id: int | None = None,
        external_product_id: str | None = None,
        product_code: str | None = None,
    ) -> tuple[str, bytes] | None:
        if product_db_id is not None and product_db_id in self.thumbnails_by_product_id:
            return self.thumbnails_by_product_id[product_db_id]
        if product_code and product_code in self.thumbnails_by_product_code:
            return self.thumbnails_by_product_code[product_code]
        if external_product_id and external_product_id in self.thumbnails_by_external_id:
            return self.thumbnails_by_external_id[external_product_id]
        return None


def _is_variant_pack_external_id(external_product_id: str) -> bool:
    """Identify pack-variant rows (e.g. DA22-P-0001-V02) whose inherited single-unit photo would mislead."""
    upper = (external_product_id or "").strip().upper()
    return "-V" in upper and upper.rsplit("-V", 1)[-1].isdigit()


def _render_padded_square_png(abs_path: Path, *, box_px: int = DEFAULT_THUMB_BOX_PX) -> bytes | None:
    """Safely validate & convert a local image file to a centered, aspect-preserved PNG thumbnail."""
    try:
        if not abs_path.is_file():
            return None
        st = abs_path.stat()
        if st.st_size <= 0 or st.st_size > MAX_PRODUCT_IMAGE_BYTES:
            return None
        cache_key = (str(abs_path), int(st.st_mtime_ns), int(st.st_size), int(box_px))
        with _THUMB_CACHE_LOCK:
            cached = _THUMB_CACHE.get(cache_key)
            if cached is not None:
                _THUMB_CACHE.move_to_end(cache_key)
                return cached

        raw_bytes = abs_path.read_bytes()
        if not raw_bytes or len(raw_bytes) > MAX_PRODUCT_IMAGE_BYTES:
            return None
        if raw_bytes.lstrip()[:256].lower().startswith((b"<svg", b"<?xml", b"<!doctype", b"<html")):
            return None

        with Image.open(io.BytesIO(raw_bytes)) as probe:
            fmt = (probe.format or "").upper()
            if fmt not in _ALLOWED_PIL_FORMATS:
                return None
            probe.verify()

        with Image.open(io.BytesIO(raw_bytes)) as img:
            w, h = img.size
            if w <= 0 or h <= 0 or w > MAX_IMAGE_DIM or h > MAX_IMAGE_DIM or w * h > 25_000_000:
                return None
            normalized = ImageOps.exif_transpose(img)
            if normalized.mode not in ("RGB", "RGBA"):
                normalized = normalized.convert("RGBA" if "A" in normalized.getbands() else "RGB")

            inner_box = max(16, box_px - 4)
            contained = ImageOps.contain(
                normalized,
                (inner_box, inner_box),
                method=Image.Resampling.LANCZOS,
            )
            # Composite onto clean white square canvas with subtle neutral 1px border so transparent
            # cutouts and portrait/landscape bottles render consistently centered without clipping.
            canvas = Image.new("RGB", (box_px, box_px), (255, 255, 255))
            offset_x = (box_px - contained.width) // 2
            offset_y = (box_px - contained.height) // 2
            if contained.mode == "RGBA":
                canvas.paste(contained, (offset_x, offset_y), mask=contained.split()[3])
            else:
                canvas.paste(contained, (offset_x, offset_y))

            out_buf = io.BytesIO()
            canvas.save(out_buf, format="PNG", optimize=True)
            png_bytes = out_buf.getvalue()

        with _THUMB_CACHE_LOCK:
            _THUMB_CACHE[cache_key] = png_bytes
            _THUMB_CACHE.move_to_end(cache_key)
            while len(_THUMB_CACHE) > _THUMB_CACHE_MAX_ENTRIES:
                _THUMB_CACHE.popitem(last=False)
        return png_bytes
    except Exception:
        return None


def prepare_excel_media_context(
    session: Session | None,
    *,
    settings: Settings,
    source_namespace: str,
    product_db_ids: Iterable[int] | None = None,
    external_product_ids: Iterable[str] | None = None,
    box_px: int = DEFAULT_THUMB_BOX_PX,
) -> PreparedExcelMediaContext:
    """Resolve official product media from DB and prepare verified offline PNG thumbnails.

    - Strictly excludes inherited single-unit images reused on multi-unit pack variants
      (`brand-pack-variant:` or secondary variants sharing a base SKU's file path).
    - Never reads paths outside `settings.commerce_storage_dir`.
    - Deduplicates image encoding per unique file path with bounded worker pool (<= 4).
    """
    ctx = PreparedExcelMediaContext()
    if session is None:
        return ctx

    target_pids = sorted({int(pid) for pid in (product_db_ids or ()) if pid is not None})
    target_exts = sorted({str(e).strip() for e in (external_product_ids or ()) if e and str(e).strip()})
    if not target_pids and not target_exts:
        return ctx

    # Load target products (id, external_product_id, product_code)
    prod_stmt = select(Product.id, Product.external_product_id, Product.product_code).where(
        Product.source_namespace == source_namespace
    )
    if target_pids:
        prod_stmt = prod_stmt.where(Product.id.in_(target_pids))
    else:
        prod_stmt = prod_stmt.where(Product.external_product_id.in_(target_exts))

    prod_rows = session.execute(prod_stmt).all()
    if not prod_rows:
        return ctx

    ctx.total_products_checked = len(prod_rows)
    prod_info: dict[int, tuple[str, str]] = {
        int(pid): (str(ext_id), str(pcode)) for pid, ext_id, pcode in prod_rows
    }
    resolved_pids = list(prod_info.keys())

    # Fetch primary/first media rows for these products
    media_rows = session.execute(
        select(
            CommerceProductMedia.product_id,
            CommerceProductMedia.public_id,
            CommerceProductMedia.storage_relpath,
            CommerceProductMedia.thumbnail_relpath,
            CommerceProductMedia.sha256_hex,
            CommerceProductMedia.source_ref,
            CommerceProductMedia.match_level,
        )
        .where(
            CommerceProductMedia.source_namespace == source_namespace,
            CommerceProductMedia.product_id.in_(resolved_pids),
            CommerceProductMedia.variant_id.is_(None),
        )
        .order_by(
            CommerceProductMedia.product_id.asc(),
            CommerceProductMedia.is_primary.desc(),
            CommerceProductMedia.sort_order.asc(),
            CommerceProductMedia.id.asc(),
        )
    ).all()

    first_media_by_pid: dict[int, tuple[str, str, str, str, str | None, str]] = {}
    candidate_relpaths: set[str] = set()
    for pid, pub_id, stor_rel, thumb_rel, sha_hex, src_ref, match_lvl in media_rows:
        pid_int = int(pid)
        if pid_int not in first_media_by_pid:
            first_media_by_pid[pid_int] = (
                str(pub_id),
                str(stor_rel),
                str(thumb_rel),
                str(sha_hex or pub_id),
                str(src_ref) if src_ref else None,
                str(match_lvl or "UNVERIFIED"),
            )
            candidate_relpaths.add(str(stor_rel))

    # Determine namespace-wide sharing of each candidate storage_relpath so we NEVER embed a
    # single-unit photo onto a multi-unit pack/combo/thùng variant that reuses the base image.
    shared_relpath_owner: dict[str, tuple[int, int | None]] = {}
    if candidate_relpaths:
        usage_rows = session.execute(
            select(
                CommerceProductMedia.storage_relpath,
                func.count(func.distinct(CommerceProductMedia.product_id)),
                func.min(Product.id),
            )
            .join(Product, Product.id == CommerceProductMedia.product_id)
            .where(
                CommerceProductMedia.source_namespace == source_namespace,
                CommerceProductMedia.storage_relpath.in_(list(candidate_relpaths)),
            )
            .group_by(CommerceProductMedia.storage_relpath)
        ).all()
        for relpath, cnt, min_pid in usage_rows:
            shared_relpath_owner[str(relpath)] = (int(cnt or 0), int(min_pid) if min_pid is not None else None)

    verified_assets: list[VerifiedMediaAsset] = []
    for pid_int, (ext_id, pcode) in prod_info.items():
        m = first_media_by_pid.get(pid_int)
        if m is None:
            ctx.missing_media_count += 1
            if len(ctx.missing_product_codes_sample) < 20:
                ctx.missing_product_codes_sample.append(pcode)
            continue

        pub_id, stor_rel, thumb_rel, sha_hex, src_ref, match_lvl = m
        # Pack-spec integrity guard:
        # 1) Explicit inherited variant placeholder (`brand-pack-variant:...`) -> NOT valid pack image
        # 2) Shared storage_relpath where this product is a pack-variant (`-Vxx`) and not the sole owner
        usage_cnt, owner_pid = shared_relpath_owner.get(stor_rel, (1, pid_int))
        is_inherited_variant_placeholder = bool(
            (src_ref and src_ref.startswith("brand-pack-variant:"))
            or (
                usage_cnt > 1
                and _is_variant_pack_external_id(ext_id)
                and owner_pid is not None
                and pid_int != owner_pid
            )
        )
        if is_inherited_variant_placeholder:
            ctx.excluded_shared_pack_variant_count += 1
            if len(ctx.missing_product_codes_sample) < 20:
                ctx.missing_product_codes_sample.append(pcode)
            continue

        verified_assets.append(
            VerifiedMediaAsset(
                product_db_id=pid_int,
                external_product_id=ext_id,
                product_code=pcode,
                media_public_id=pub_id,
                storage_relpath=stor_rel,
                thumbnail_relpath=thumb_rel,
                sha256_hex=sha_hex,
                match_level=match_lvl,
            )
        )

    if not verified_assets:
        return ctx

    # Resolve safe local paths (preferring 480px thumb if present, fallback to main relpath)
    # and deduplicate by resolved path before parallel Pillow conversion.
    asset_target_path: dict[int, tuple[Path, str]] = {}
    unique_paths: dict[Path, str] = {}
    for asset in verified_assets:
        chosen_path: Path | None = None
        for rel in (asset.thumbnail_relpath, asset.storage_relpath):
            if not rel:
                continue
            try:
                candidate = resolve_safe_commerce_path(settings, rel)
                if candidate.is_file():
                    chosen_path = candidate
                    break
            except Exception:
                # Path traversal or invalid relpath -> safely ignore and count as unreadable
                chosen_path = None
        if chosen_path is None:
            ctx.corrupt_or_unreadable_count += 1
            if len(ctx.missing_product_codes_sample) < 20:
                ctx.missing_product_codes_sample.append(asset.product_code)
            continue
        file_key = hashlib.sha256(str(chosen_path).encode("utf-8")).hexdigest()[:16]
        asset_target_path[asset.product_db_id] = (chosen_path, f"sp_{file_key}.png")
        unique_paths[chosen_path] = f"sp_{file_key}.png"

    # Encode each unique image at most once, with bounded concurrency
    encoded_by_path: dict[Path, bytes | None] = {}
    paths_list = list(unique_paths.keys())
    if len(paths_list) <= 8:
        for p in paths_list:
            encoded_by_path[p] = _render_padded_square_png(p, box_px=box_px)
    else:
        with ThreadPoolExecutor(max_workers=_MAX_THUMB_WORKERS) as pool:
            results = list(pool.map(lambda p: _render_padded_square_png(p, box_px=box_px), paths_list))
        for p, png_b in zip(paths_list, results):
            encoded_by_path[p] = png_b

    for asset in verified_assets:
        target_entry = asset_target_path.get(asset.product_db_id)
        if target_entry is None:
            continue
        chosen_path, fname = target_entry
        png_bytes = encoded_by_path.get(chosen_path)
        if not png_bytes:
            ctx.corrupt_or_unreadable_count += 1
            if len(ctx.missing_product_codes_sample) < 20:
                ctx.missing_product_codes_sample.append(asset.product_code)
            continue
        entry = (fname, png_bytes)
        ctx.thumbnails_by_product_id[asset.product_db_id] = entry
        ctx.thumbnails_by_external_id[asset.external_product_id] = entry
        ctx.thumbnails_by_product_code[asset.product_code] = entry
        ctx.valid_embedded_count += 1

    return ctx


def write_product_image_cell(
    ws: Any,
    row: int,
    col: int,
    *,
    thumb_entry: tuple[str, bytes] | None,
    img_cell_fmt: Any,
    missing_img_fmt: Any,
    x_offset: int = 13,
    y_offset: int = 6,
) -> bool:
    """Embed a verified product thumbnail into `(row, col)` or write a clean 'Chưa có ảnh' cell.

    Uses `object_position: 1` (Move and size with cells) so Excel AutoFilter & Sort move and hide
    images cleanly along with their rows.
    """
    if thumb_entry is None:
        ws.write_string(row, col, "Chưa có ảnh", missing_img_fmt)
        return False

    fname, png_bytes = thumb_entry
    ws.write_blank(row, col, None, img_cell_fmt)
    ws.insert_image(
        row,
        col,
        fname,
        {
            "image_data": io.BytesIO(png_bytes),
            "x_offset": x_offset,
            "y_offset": y_offset,
            "x_scale": 1.0,
            "y_scale": 1.0,
            "object_position": 1,
        },
    )
    return True
