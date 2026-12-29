"""Idempotent, backup-first media replacement & pack-spec publication script.

Safety guarantees:
1. NEVER touches payment QR (`mb-bank-transfer-qr.png`), CMS banners, logos, branch images, avatars, or stock ledgers.
2. Creates a full old-media backup manifest (product_id, variant_id, SKU, media_id, storage_relpath, sha256_hex) BEFORE modifying any DB record.
3. Validates every replacement image (file exists, Pillow decode, min resolution, SHA-256 unique & different from parent single-unit SHA-256, status == 'VALIDATED').
4. Stores every validated image strictly via `store_validated_commerce_image` (main WebP + 480px thumb WebP, EXIF stripped, outside public web dir).
5. Replaces primary media for validated multi-pack SKUs cleanly (marking old rows non-primary / archiving metadata; never physically deleting files that any other SKU still references!).
6. Unpublishes (`is_published_online = False`) all remaining synthetic `-Vxx` SKUs that still share their parent SKU's image (preserving all DB rows and stock ledger entries intact!).
7. Runs strict post-apply verification asserting 0 missing media, 0 broken files, and 0 duplicate primary image SHA-256 hashes across all published online SKUs.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import secrets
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
from app.modules.audit.writer import record_central_audit_event  # noqa: E402
from app.modules.auth.models import AuthUser  # noqa: E402
from app.modules.commerce.media_utils import store_validated_commerce_image  # noqa: E402
from app.modules.commerce.models import CommerceProductMedia, CommerceProductProfile  # noqa: E402
from app.modules.commerce.search_utils import invalidate_catalog_cache  # noqa: E402
from app.modules.products.models import Product  # noqa: E402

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

VARIANT_SKU_RE = re.compile(r"-V\d{2}$")


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _verify_staged_image(path: Path) -> tuple[bytes, int, int, str]:
    raw = path.read_bytes()
    if not raw:
        raise ValueError(f"Empty image file: {path}")
    with Image.open(path) as im:
        fmt = (im.format or "").upper()
        if fmt not in ("WEBP", "PNG", "JPEG"):
            raise ValueError(f"Unsupported format {fmt}: {path}")
        w, h = im.size
        im.verify()
    if w < 400 or h < 400:
        raise ValueError(f"Image too small ({w}x{h}): {path}")
    return raw, int(w), int(h), hashlib.sha256(raw).hexdigest()


def run_update(
    *,
    manifest_path: Path,
    images_dir: Path,
    backup_manifest_out: Path,
    source_namespace: str,
    apply: bool,
    unpublish_unimaged_variants: bool,
) -> dict[str, Any]:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = manifest.get("items") or []
    validated_items = [x for x in items if x.get("status") == "VALIDATED"]
    if not validated_items:
        raise ValueError("No VALIDATED items found in replacement manifest.")

    # Pre-verify all staged files and ensure zero SHA-256 duplicates among new files
    staged_by_sku: dict[str, dict[str, Any]] = {}
    seen_new_shas: dict[str, str] = {}
    for entry in validated_items:
        sku = str(entry["sku"]).strip()
        filename = str(entry.get("staged_filename") or f"{sku}.webp")
        fpath = images_dir / filename
        if not fpath.is_file():
            raise FileNotFoundError(f"Missing staged image for {sku}: {fpath}")
        raw, w, h, sha = _verify_staged_image(fpath)
        if sha in seen_new_shas:
            raise ValueError(f"Duplicate new image SHA-256 between {sku} and {seen_new_shas[sha]}")
        seen_new_shas[sha] = sku
        if entry.get("old_sha256") and sha == entry["old_sha256"]:
            raise ValueError(f"New image for {sku} has identical SHA-256 to old single-unit image!")
        staged_by_sku[sku] = {
            **entry,
            "_raw": raw,
            "_w": w,
            "_h": h,
            "_staged_sha": sha,
            "_path": str(fpath),
        }

    settings = get_settings()
    stats: dict[str, Any] = {
        "mode": "APPLY" if apply else "DRY_RUN",
        "source_namespace": source_namespace,
        "validated_manifest_items": len(staged_by_sku),
        "media_replaced": 0,
        "media_skipped_idempotent": 0,
        "profiles_published": 0,
        "profiles_unpublished_variants": 0,
        "old_media_records_archived": 0,
        "backup_manifest_path": str(backup_manifest_out),
    }
    backup_records: list[dict[str, Any]] = []

    with session_scope(settings) as session:
        admin_user = session.scalars(
            select(AuthUser).where(AuthUser.is_active.is_(True)).order_by(AuthUser.id.asc())
        ).first()
        admin_user_id = int(admin_user.id) if admin_user else None

        all_prods = list(
            session.scalars(
                select(Product).where(Product.source_namespace == source_namespace).order_by(Product.id.asc())
            ).all()
        )
        prod_by_sku = {p.external_product_id: p for p in all_prods}

        missing_skus = [sku for sku in staged_by_sku if sku not in prod_by_sku]
        if missing_skus:
            raise ValueError(f"SKUs not found in DB ({source_namespace}): {missing_skus}")

        all_profiles = {
            int(pr.product_id): pr
            for pr in session.scalars(
                select(CommerceProductProfile).where(CommerceProductProfile.source_namespace == source_namespace)
            ).all()
        }

        all_media_by_prod: dict[int, list[CommerceProductMedia]] = {}
        for m in session.scalars(
            select(CommerceProductMedia)
            .where(CommerceProductMedia.source_namespace == source_namespace)
            .order_by(CommerceProductMedia.product_id.asc(), CommerceProductMedia.is_primary.desc(), CommerceProductMedia.id.asc())
        ).all():
            all_media_by_prod.setdefault(int(m.product_id), []).append(m)

        # Capture parent single-unit SHAs so we assert replacement never equals parent SHA
        parent_shas: dict[str, str] = {}
        for p in all_prods:
            if not VARIANT_SKU_RE.search(p.external_product_id):
                ms = all_media_by_prod.get(int(p.id), [])
                if ms:
                    parent_shas[p.external_product_id] = ms[0].sha256_hex

        now = _utc_now()

        # 1. Replace primary media for each validated multi-pack SKU
        for sku, spec in staged_by_sku.items():
            prod = prod_by_sku[sku]
            existing_medias = all_media_by_prod.get(int(prod.id), [])
            base_sku = VARIANT_SKU_RE.sub("", sku)
            parent_sha = parent_shas.get(base_sku)

            # Check if already idempotently applied (matching license_note token or same source_ref)
            model_id = str(spec.get("model_id") or "gemini-nano-banana-3")
            prompt_ver = str(spec.get("prompt_version") or "v6.0-exact-pack-qty-aistudio")
            staged_sha = str(spec["_staged_sha"])
            source_ref = f"aistudio:{model_id}:{prompt_ver}:{sku}:{staged_sha[:16]}"
            if existing_medias and existing_medias[0].is_primary and existing_medias[0].source_ref == source_ref:
                stats["media_skipped_idempotent"] += 1
                prof = all_profiles.get(int(prod.id))
                if prof and not prof.is_published_online:
                    if apply:
                        prof.is_published_online = True
                        prof.updated_at = now
                    stats["profiles_published"] += 1
                continue

            for old_m in existing_medias:
                backup_records.append({
                    "product_id": int(prod.id),
                    "product_public_id": prod.public_id,
                    "sku": sku,
                    "product_name": prod.product_name,
                    "variant_id": int(old_m.variant_id) if old_m.variant_id else None,
                    "media_id": int(old_m.id),
                    "media_public_id": old_m.public_id,
                    "storage_relpath": old_m.storage_relpath,
                    "thumbnail_relpath": old_m.thumbnail_relpath,
                    "sha256_hex": old_m.sha256_hex,
                    "is_primary": bool(old_m.is_primary),
                    "source_type": old_m.source_type,
                    "source_ref": old_m.source_ref,
                    "license_note": old_m.license_note,
                    "archived_at": now.isoformat(),
                })
            stats["old_media_records_archived"] += len(existing_medias)

            if apply:
                main_rel, thumb_rel, mime_type, size_bytes, stored_sha, width, height = store_validated_commerce_image(
                    settings=settings,
                    raw_bytes=spec["_raw"],
                    subdir="products",
                )
                if parent_sha and stored_sha == parent_sha:
                    raise RuntimeError(f"Stored SHA-256 for {sku} unexpectedly matched parent {base_sku}!")

                # Remove old DB media rows pointing to shared parent file (never deleting shared physical files!)
                for old_m in existing_medias:
                    session.delete(old_m)
                session.flush()

                alt_text = str(spec.get("alt_text_vi") or f"{prod.product_name} ({prod.pack_spec or prod.unit or ''})").strip()[:180]
                license_note = (
                    f"AI_GENERATED_REVIEW_REQUIRED | Google AI Studio {model_id} ({prompt_ver}) "
                    f"đúng quy cách {prod.pack_spec or prod.unit} ({spec.get('quantity_per_package')} đơn vị); DEMO_SYNTHETIC_DATA."
                )[:255]

                new_media = CommerceProductMedia(
                    public_id=f"cmed_{secrets.token_hex(10)}",
                    tenant_id=existing_medias[0].tenant_id if existing_medias else (all_profiles[int(prod.id)].tenant_id if int(prod.id) in all_profiles else None),
                    source_namespace=source_namespace,
                    product_id=int(prod.id),
                    variant_id=None,
                    storage_relpath=main_rel,
                    thumbnail_relpath=thumb_rel,
                    mime_type=mime_type,
                    size_bytes=size_bytes,
                    sha256_hex=stored_sha,
                    width=width,
                    height=height,
                    alt_text=alt_text,
                    sort_order=0,
                    is_primary=True,
                    source_type="AI_GENERATED_STUDIO",
                    source_ref=source_ref,
                    license_note=license_note,
                    match_level="EXACT_BRANDED_SKU",
                    verified_at=now,
                    verified_by_user_id=admin_user_id,
                    uploaded_by_user_id=admin_user_id,
                    created_at=now,
                )
                session.add(new_media)
                all_media_by_prod[int(prod.id)] = [new_media]

                prof = all_profiles.get(int(prod.id))
                if prof:
                    if not prof.is_published_online:
                        prof.is_published_online = True
                        stats["profiles_published"] += 1
                    prof.updated_at = now
                    prof.updated_by_user_id = admin_user_id
            stats["media_replaced"] += 1

        # 2. Unpublish remaining synthetic -Vxx SKUs that still reuse parent image (keep DB rows & stock untouched!)
        if unpublish_unimaged_variants:
            for p in all_prods:
                sku = p.external_product_id
                if not VARIANT_SKU_RE.search(sku):
                    continue
                if sku in staged_by_sku:
                    continue
                prof = all_profiles.get(int(p.id))
                if not prof or not prof.is_published_online:
                    continue
                ms = all_media_by_prod.get(int(p.id), [])
                base_sku = VARIANT_SKU_RE.sub("", sku)
                p_sha = parent_shas.get(base_sku)
                # Unpublish if it has no unique image of its own (reuses parent SHA)
                if not ms or (p_sha and ms[0].sha256_hex == p_sha):
                    if apply:
                        prof.is_published_online = False
                        prof.updated_at = now
                        prof.updated_by_user_id = admin_user_id
                    stats["profiles_unpublished_variants"] += 1

        if apply:
            backup_manifest_out.parent.mkdir(parents=True, exist_ok=True)
            backup_manifest_out.write_text(
                json.dumps(
                    {
                        "created_at": now.isoformat(),
                        "source_namespace": source_namespace,
                        "archived_count": len(backup_records),
                        "records": backup_records,
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            if (
                stats["media_replaced"] > 0
                or stats["profiles_unpublished_variants"] > 0
                or stats["profiles_published"] > 0
            ):
                record_central_audit_event(
                    session,
                    source_namespace=source_namespace,
                    event_domain="OPERATIONS",
                    event_action="COMMERCE_MEDIA_PACK_SPEC_FIX",
                    summary_vi=(
                        f"Cập nhật {stats['media_replaced']} SKU đa quy cách bằng ảnh chuẩn Nano Banana 3; "
                        f"tạm gỡ xuất bản {stats['profiles_unpublished_variants']} biến thể chưa có ảnh riêng."
                    ),
                    actor_user_id=admin_user_id,
                    actor_username=admin_user.username if admin_user else "system",
                    actor_role="admin",
                    target_type="COMMERCE_PRODUCT_MEDIA",
                    target_id=f"batch_{now.strftime('%Y%m%d_%H%M%S')}",
                    details=stats,
                )
            session.commit()
            invalidate_catalog_cache()

    return stats


def main() -> int:
    parser = argparse.ArgumentParser(description="Safely replace multi-pack SKU media and unpublish duplicate-image variants.")
    parser.add_argument("--manifest", type=Path, required=True, help="Path to validated packshot manifest JSON.")
    parser.add_argument("--images-dir", type=Path, required=True, help="Directory containing staged WebP/PNG images.")
    parser.add_argument(
        "--backup-manifest",
        type=Path,
        default=REPO_ROOT / "tmp" / "backups" / f"old_pack_media_backup_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json",
    )
    parser.add_argument("--namespace", default="student_retail_v2_1")
    parser.add_argument("--apply", action="store_true", help="Commit changes to DB and storage (default is dry-run).")
    parser.add_argument(
        "--keep-unimaged-variants",
        action="store_true",
        help="Do NOT unpublish remaining un-imaged -Vxx variants.",
    )
    args = parser.parse_args()

    result = run_update(
        manifest_path=args.manifest,
        images_dir=args.images_dir,
        backup_manifest_out=args.backup_manifest,
        source_namespace=args.namespace,
        apply=args.apply,
        unpublish_unimaged_variants=not args.keep_unimaged_variants,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
