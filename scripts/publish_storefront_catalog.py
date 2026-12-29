"""Idempotent CLI publisher for the curated Retail Decision AI storefront catalog.

Run with --dry-run first to validate manifest, SKU eligibility, WebP files, SHA-256 uniqueness,
and current DB state. Run with --apply to:
  1. Apply audited opening stock cutover if not yet applied and inventory_location_stocks exist.
  2. Backfill products.pack_spec & products.search_text_normalized for all SKUs in namespace.
  3. Configure online CommerceStoreConfig for STORE locations (keeping WAREHOUSE offline for transfers).
  4. Upsert CommerceProductProfile for the curated manifest SKUs (preserving customized copy unless --force-overwrite).
  5. Import studio WebP images via store_validated_commerce_image() with provenance metadata.
  6. Upsert CommerceBranchListing for each curated SKU x retail store.
  7. Publish a default light homepage CMS document only if none is currently PUBLISHED.

Usage:
  services/api/.venv/Scripts/python.exe scripts/run-with-env.py --cwd . --env-file services/api/.env.auth.local -- scripts/publish_storefront_catalog.py --dry-run
  ... -- scripts/publish_storefront_catalog.py --apply
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import secrets
import sys
from typing import Any

from PIL import Image
from sqlalchemy import func, select

ROOT = Path(__file__).resolve().parent.parent
CONTAINER_APP_DIR = Path("/app")
API_DIR = CONTAINER_APP_DIR if (CONTAINER_APP_DIR / "app").is_dir() else (ROOT / "services" / "api")
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from app.core.config import get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.modules.audit.writer import record_central_audit_event  # noqa: E402
from app.modules.auth.models import AuthUser  # noqa: E402
from app.modules.auth.schemas import AuthUserPublic  # noqa: E402
from app.modules.commerce.media_utils import store_validated_commerce_image  # noqa: E402
from app.modules.commerce.models import (  # noqa: E402
    CommerceBranchListing,
    CommerceProductMedia,
    CommerceProductProfile,
    CommerceSiteContentVersion,
    CommerceStoreConfig,
)
from app.modules.commerce.search_utils import (  # noqa: E402
    build_product_search_text,
    extract_pack_spec_from_name,
    invalidate_catalog_cache,
    normalize_vi,
)
from app.modules.inventory.schemas import StageCutoverRequest  # noqa: E402
from app.modules.inventory.service import (  # noqa: E402
    apply_opening_cutover,
    has_applied_cutover,
    stage_opening_cutover,
)
from app.modules.organization.models import OrgLocation  # noqa: E402
from app.modules.products.models import InventoryLocationStock, Product, ProductCategory  # noqa: E402
import app.modules.audit.models  # noqa: E401,E402,F401 - register FK targets on Base.metadata
import app.modules.customers.models  # noqa: E401,E402,F401
import app.modules.inventory.models  # noqa: E401,E402,F401
import app.modules.marketing.models  # noqa: E401,E402,F401
import app.modules.tenant.models  # noqa: E401,E402,F401

FEATURED_SKUS = frozenset(
    {
        "DA22-P-0050",  # Gạo trắng túi 5kg
        "DA22-P-0052",  # Gạo thơm túi 5kg
        "DA22-P-0014",  # Sữa tươi hộp 1l
        "DA22-P-0021",  # Sữa hạt hộp 1l
        "DA22-P-0002",  # Nước tinh khiết 1.5l
        "DA22-P-0047",  # Mì lốc 5 gói
        "DA22-P-0061",  # Nước mắm chai 500ml
        "DA22-P-0036",  # Bánh quy hộp 350g
        "DA22-P-0079",  # Cá ngừ hộp 185g
        "DA22-P-0087",  # Sữa tắm chai 250ml
        "DA22-P-0099",  # Nước giặt túi 1l
        "DA22-P-0111",  # Bóng đèn LED chiếc
    }
)

CATEGORY_USAGE_NOTE = {
    "Gạo và ngũ cốc đóng gói": "Bảo quản nơi khô ráo, thoáng mát, đậy kín sau khi mở túi để giữ trọn hương vị và chất lượng hạt.",
    "Sữa và sản phẩm sữa": "Dùng trực tiếp hoặc pha chế theo nhu cầu; bảo quản mát sau khi mở nắp và sử dụng sớm theo hướng dẫn trên bao bì.",
    "Đồ uống": "Ngon hơn khi dùng lạnh. Bảo quản nơi thoáng mát, tránh ánh nắng trực tiếp.",
    "Mì và thực phẩm ăn liền": "Chế biến nhanh chóng bằng nước sôi theo hướng dẫn trên bao bì, có thể kết hợp thêm rau củ hoặc trứng.",
    "Gia vị": "Giúp nêm nếm bữa ăn gia đình đậm đà. Đậy kín nắp và để nơi khô thoáng sau mỗi lần sử dụng.",
    "Bánh kẹo": "Phù hợp dùng kèm trà, cà phê hoặc bữa ăn nhẹ hằng ngày. Đóng kín túi sau khi mở.",
    "Đồ hộp": "Tiện lợi cho bữa ăn nhanh hoặc dự trữ gia đình. Kiểm tra nắp hộp nguyên vẹn trước khi mở dùng.",
    "Chăm sóc cá nhân": "Phù hợp nhu cầu chăm sóc cơ thể hằng ngày. Tránh tiếp xúc trực tiếp với mắt và để xa tầm tay trẻ nhỏ.",
    "Vệ sinh gia đình": "Hỗ trợ giữ gìn không gian sống sạch sẽ, gọn gàng. Đọc kỹ hướng dẫn liều lượng trên bao bì trước khi dùng.",
    "Đồ gia dụng nhỏ": "Vật dụng thiết yếu phục vụ sinh hoạt trong gia đình. Bảo quản nơi khô ráo, đúng cách theo khuyến cáo.",
}

POLICY_NOTE_DEFAULT = (
    "Hỗ trợ kiểm tra sản phẩm khi nhận tại quầy hoặc khi giao hàng. "
    "Vui lòng gửi yêu cầu hỗ trợ trong mục Đơn hàng của tôi nếu sản phẩm bị hư hỏng, rách bao bì hoặc giao nhầm."
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _make_slug(product_name: str, sku: str) -> str:
    name_part = normalize_vi(product_name).replace(" ", "-")[:100].strip("-")
    sku_part = normalize_vi(sku).replace(" ", "-")[:32].strip("-")
    slug = f"{name_part}-{sku_part}".strip("-")
    return slug[:140] or sku_part or "san-pham"


def _build_admin_public(user: AuthUser) -> AuthUserPublic:
    return AuthUserPublic(
        id=int(user.id),
        username=user.username,
        display_name=user.display_name,
        role="admin",
        is_admin=True,
        is_active=bool(user.is_active),
        must_change_password=bool(user.must_change_password),
        location_access_mode="ALL_LOCATIONS",
    )


def _validate_manifest(assets_dir: Path) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    manifest_path = assets_dir / "manifest.json"
    if not manifest_path.is_file():
        return [], [f"Missing manifest.json at {manifest_path}"]
    raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = raw.get("items") if isinstance(raw, dict) else raw
    if not isinstance(entries, list) or not entries:
        return [], ["Manifest must contain a non-empty list of items."]

    seen_skus: set[str] = set()
    seen_sha: dict[str, str] = {}
    validated: list[dict[str, Any]] = []
    for idx, item in enumerate(entries, start=1):
        sku = str(item.get("sku") or "").strip()
        rel_file = str(item.get("image_file") or "").strip()
        if not sku or not rel_file:
            errors.append(f"Row {idx}: missing sku or image_file.")
            continue
        if sku in seen_skus:
            errors.append(f"Duplicate SKU in manifest: {sku}")
            continue
        seen_skus.add(sku)
        file_path = (assets_dir / rel_file).resolve()
        try:
            file_path.relative_to(assets_dir.resolve())
        except ValueError:
            errors.append(f"Path traversal blocked for {sku}: {rel_file}")
            continue
        if not file_path.is_file():
            errors.append(f"Missing image file for {sku}: {file_path}")
            continue
        data = file_path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen_sha:
            errors.append(f"Duplicate SHA-256 between {seen_sha[digest]} and {sku}")
            continue
        seen_sha[digest] = sku
        try:
            with Image.open(file_path) as im:
                fmt = (im.format or "").upper()
                if fmt not in ("WEBP", "PNG", "JPEG"):
                    errors.append(f"Unsupported image format {fmt} for {sku}")
                    continue
        except Exception as exc:
            errors.append(f"Corrupt image for {sku}: {exc}")
            continue
        validated.append({**item, "_path": file_path, "_bytes": data, "_sha256": digest})
    return validated, errors


def _build_copy(product_name: str, category_name: str | None, pack_spec: str | None, unit: str | None) -> tuple[str, str, dict[str, str]]:
    cat = category_name or "Hàng tiêu dùng"
    spec_text = pack_spec or unit or "tiêu chuẩn"
    short_desc = f"{product_name} ({spec_text}) — lựa chọn thiết yếu thuộc nhóm {cat.lower()}."[:300]
    usage = CATEGORY_USAGE_NOTE.get(
        cat,
        "Bảo quản nơi khô ráo, thoáng mát và kiểm tra kỹ bao bì trước khi sử dụng.",
    )
    full_desc = (
        f"{product_name} là sản phẩm thuộc nhóm {cat}, đóng gói theo quy cách {spec_text}. "
        f"{usage} Kiểm tra tồn khả dụng theo từng chi nhánh trước khi đặt nhận tại quầy hoặc giao tận nơi."
    )
    specs: dict[str, str] = {"Nhóm hàng": cat}
    if pack_spec:
        specs["Quy cách"] = pack_spec
    if unit:
        specs["Đơn vị bán"] = unit
    return short_desc, full_desc, specs


def _build_homepage_v2_payload() -> dict[str, object]:
    from urllib.parse import quote

    def cat_href(cat: str) -> str:
        return f"/products?category={quote(cat)}"

    return {
        "hero_title": "Mua sắm dễ dàng\nĐủ đầy mỗi ngày",
        "hero_subtitle": (
            "Thực phẩm, đồ uống, gia vị và đồ dùng gia đình — giá bán rõ ràng, "
            "tồn kho cập nhật theo từng chi nhánh."
        ),
        "cta_label": "Mua sắm ngay",
        "hero_image_url": "/images/banners/hero-desktop-1.webp",
        "slides": [
            {
                "id": "slide-1",
                "eyebrow": "Hàng thiết yếu cho gia đình",
                "title": "Mua sắm dễ dàng\nĐủ đầy mỗi ngày",
                "subtitle": (
                    "Thực phẩm, đồ uống, gia vị và đồ dùng gia đình — giá bán rõ ràng, "
                    "tồn kho cập nhật theo từng chi nhánh."
                ),
                "cta_label": "Mua sắm ngay",
                "cta_href": "/products",
                "secondary_cta_label": "Xem chi nhánh",
                "secondary_cta_href": "/stores",
                "desktop_image_url": "/images/banners/hero-desktop-1.webp",
                "mobile_image_url": "/images/banners/hero-mobile-1.webp",
            },
            {
                "id": "slide-noel-2026",
                "eyebrow": "Mùa Giáng sinh · Hàng thiết yếu & quà tặng",
                "title": "Giáng sinh đủ đầy\nSắm trọn giỏ hàng nhà",
                "subtitle": (
                    "Bánh quy bơ, sô cô la, trà cà phê, gạo thơm và gia vị thiết yếu — "
                    "kiểm tra sẵn hàng và đặt nhanh tại chi nhánh gần bạn."
                ),
                "cta_label": "Sắm quà & bánh kẹo",
                "cta_href": cat_href("Bánh kẹo"),
                "secondary_cta_label": "Tất cả sản phẩm",
                "secondary_cta_href": "/products",
                "desktop_image_url": "/images/banners/hero-noel-desktop.webp",
                "mobile_image_url": "/images/banners/hero-noel-mobile.webp",
            },
        ],
        "promo_banners": [
            {
                "id": "sub-1",
                "title": "Thực phẩm thiết yếu\nCho bữa ăn trọn vẹn",
                "subtitle": "Gạo, ngũ cốc và nguyên liệu nấu ăn hằng ngày.",
                "cta_label": "Mua ngay",
                "cta_href": cat_href("Gạo và ngũ cốc đóng gói"),
                "tone": "mint",
                "image_url": "/images/banners/promo-essentials.webp",
            },
            {
                "id": "sub-2",
                "title": "Sữa & Đồ uống\nDinh dưỡng mỗi ngày",
                "subtitle": "Sữa tươi, sữa hạt, trà và nước giải khát tiện lợi.",
                "cta_label": "Khám phá ngay",
                "cta_href": cat_href("Sữa và sản phẩm sữa"),
                "tone": "amber",
                "image_url": "/images/banners/promo-dairy-drinks.webp",
            },
            {
                "id": "sub-3",
                "title": "Chăm sóc & Vệ sinh\nSạch sẽ mỗi ngày",
                "subtitle": "Nước giặt, nước rửa bát và chăm sóc cá nhân.",
                "cta_label": "Xem nhóm hàng",
                "cta_href": cat_href("Vệ sinh gia đình"),
                "tone": "sage",
                "image_url": "/images/banners/promo-home-care.webp",
            },
        ],
        "section_order": [
            "hero",
            "service_strip",
            "categories",
            "promo_banners",
            "highlights",
            "promotions",
            "shelves",
            "brands",
            "why_us",
            "branches",
        ],
        "hidden_sections": [],
        "shelf_categories": [
            "Gạo và ngũ cốc đóng gói",
            "Sữa và sản phẩm sữa",
            "Đồ uống",
            "Mì và thực phẩm ăn liền",
        ],
    }


def run_publisher(
    *,
    assets_dir: Path,
    namespace_override: str | None,
    apply: bool,
    force_overwrite: bool,
    publish_homepage_v2: bool = False,
) -> int:
    settings = get_settings()
    ns = (namespace_override or settings.sales_default_namespace).strip()
    entries, manifest_errors = _validate_manifest(assets_dir)
    if manifest_errors:
        print(json.dumps({"ok": False, "stage": "manifest_validation", "errors": manifest_errors}, ensure_ascii=False, indent=2))
        return 1

    now = _now()
    report: dict[str, Any] = {
        "ok": True,
        "mode": "APPLY" if apply else "DRY_RUN",
        "source_namespace": ns,
        "manifest_items": len(entries),
        "cutover_status": "SKIPPED",
        "products_backfilled": 0,
        "stores_configured": 0,
        "profiles_created": 0,
        "profiles_updated": 0,
        "media_inserted": 0,
        "media_skipped_existing": 0,
        "branch_listings_upserted": 0,
        "homepage_published": False,
        "errors": [],
    }

    with session_scope(settings) as session:
        all_products = list(
            session.execute(
                select(Product, ProductCategory)
                .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
                .where(Product.source_namespace == ns)
            ).all()
        )
        prod_by_sku = {p.external_product_id: (p, c) for p, c in all_products}

        sku_errors: list[str] = []
        for entry in entries:
            sku = entry["sku"]
            found = prod_by_sku.get(sku)
            if found is None:
                sku_errors.append(f"SKU not found in namespace {ns}: {sku}")
                continue
            prod, _ = found
            if prod.status != "ACTIVE":
                sku_errors.append(f"SKU is not ACTIVE: {sku} (status={prod.status})")
            if prod.selling_price is None or prod.selling_price <= 0:
                sku_errors.append(f"SKU missing positive selling_price: {sku}")

        if sku_errors:
            report["ok"] = False
            report["errors"] = sku_errors
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 1

        locs = list(
            session.scalars(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.status == "ACTIVE",
                    OrgLocation.is_system_unknown.is_(False),
                )
            ).all()
        )
        store_locs = [l for l in locs if l.location_type == "STORE"]
        warehouse_locs = [l for l in locs if l.location_type == "WAREHOUSE"]
        has_cutover = has_applied_cutover(session, source_namespace=ns)
        snap_count = int(
            session.scalar(
                select(func.count(InventoryLocationStock.id)).where(
                    InventoryLocationStock.source_namespace == ns
                )
            )
            or 0
        )
        report["preview"] = {
            "total_products_in_ns": len(all_products),
            "store_locations": [l.location_name for l in store_locs],
            "warehouse_locations": [l.location_name for l in warehouse_locs],
            "has_applied_cutover": has_cutover,
            "inventory_location_stocks_rows": snap_count,
            "featured_count": sum(1 for e in entries if e["sku"] in FEATURED_SKUS),
        }

        if not apply:
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0

        admin_row = session.scalar(
            select(AuthUser)
            .where(AuthUser.is_active.is_(True), AuthUser.is_admin.is_(True))
            .order_by(AuthUser.id.asc())
            .limit(1)
        )
        if admin_row is None:
            report["ok"] = False
            report["errors"] = ["No active admin user found to attribute cutover/publishing."]
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 1
        admin_pub = _build_admin_public(admin_row)

        # 1. Opening stock cutover (idempotent, real stock domain only)
        if not has_cutover and snap_count > 0:
            staged = stage_opening_cutover(
                session,
                settings=settings,
                current_user=admin_pub,
                payload=StageCutoverRequest(
                    notes="Mở sổ tồn kho đầu kỳ tự động phục vụ bán lẻ trực tuyến (publish_storefront_catalog.py)."
                ),
            )
            if staged.cutover is None or staged.issues:
                report["ok"] = False
                report["cutover_status"] = "STAGE_ISSUES"
                report["errors"] = list(staged.issues)
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return 1
            if staged.cutover.unmapped_locations_count > 0:
                report["ok"] = False
                report["cutover_status"] = "UNMAPPED_LOCATIONS"
                report["errors"] = [
                    f"Cutover has {staged.cutover.unmapped_locations_count} unmapped locations; resolve manually before publishing."
                ]
                print(json.dumps(report, ensure_ascii=False, indent=2))
                return 1
            applied = apply_opening_cutover(
                session,
                settings=settings,
                current_user=admin_pub,
                cutover_id=staged.cutover.cutover_id,
            )
            report["cutover_status"] = applied.cutover.status if applied.cutover else "APPLIED"
        elif has_cutover:
            report["cutover_status"] = "ALREADY_APPLIED"

        # 2. Backfill pack_spec & search_text_normalized for ALL products in namespace (never touch prices/names!)
        for prod, cat in all_products:
            changed = False
            if not (prod.pack_spec and prod.pack_spec.strip()):
                derived = extract_pack_spec_from_name(prod.product_name, prod.unit)
                if derived:
                    prod.pack_spec = derived
                    changed = True
            new_search = build_product_search_text(
                product_name=prod.product_name,
                sku=prod.external_product_id,
                category_name=cat.name if cat else None,
                brand_name=prod.brand_name,
                pack_spec=prod.pack_spec,
                barcode=prod.barcode,
            )
            if prod.search_text_normalized != new_search:
                prod.search_text_normalized = new_search
                changed = True
            if changed:
                report["products_backfilled"] += 1

        # 3. Configure STORE & WAREHOUSE locations
        for loc in store_locs:
            cfg = session.scalar(
                select(CommerceStoreConfig).where(
                    CommerceStoreConfig.source_namespace == ns,
                    CommerceStoreConfig.location_id == loc.id,
                )
            )
            if cfg is None:
                cfg = CommerceStoreConfig(
                    source_namespace=ns,
                    location_id=loc.id,
                    created_at=now,
                    updated_at=now,
                )
                session.add(cfg)
            cfg.is_online_enabled = True
            cfg.accepting_new_orders = True
            cfg.pickup_enabled = True
            cfg.delivery_enabled = True
            cfg.open_time_hhmm = "07:30"
            cfg.close_time_hhmm = "21:30"
            cfg.order_cutoff_hhmm = "20:00"
            cfg.prep_time_minutes = 30
            cfg.pickup_hold_hours = 48
            cfg.max_daily_online_orders = 200
            cfg.base_shipping_fee_vnd = Decimal("20000")
            cfg.free_shipping_threshold_vnd = Decimal("300000")
            cfg.updated_by_user_id = admin_row.id
            cfg.updated_at = now
            report["stores_configured"] += 1

        for loc in warehouse_locs:
            cfg = session.scalar(
                select(CommerceStoreConfig).where(
                    CommerceStoreConfig.source_namespace == ns,
                    CommerceStoreConfig.location_id == loc.id,
                )
            )
            if cfg is None:
                cfg = CommerceStoreConfig(
                    source_namespace=ns,
                    location_id=loc.id,
                    created_at=now,
                    updated_at=now,
                )
                session.add(cfg)
            cfg.is_online_enabled = False
            cfg.accepting_new_orders = False
            cfg.pickup_enabled = False
            cfg.delivery_enabled = False
            cfg.updated_by_user_id = admin_row.id
            cfg.updated_at = now

        session.flush()

        # 4-6. Upsert profiles, import media & upsert branch listings for curated SKUs
        for idx, entry in enumerate(entries):
            sku = entry["sku"]
            prod, cat = prod_by_sku[sku]
            pack_spec = prod.pack_spec or entry.get("pack_spec") or extract_pack_spec_from_name(prod.product_name, prod.unit)
            if pack_spec and not prod.pack_spec:
                prod.pack_spec = pack_spec
            short_desc, full_desc, specs = _build_copy(prod.product_name, cat.name if cat else None, pack_spec, prod.unit)
            is_featured = sku in FEATURED_SKUS
            desired_slug = _make_slug(prod.product_name, sku)
            kw_norm = normalize_vi(f"{prod.product_name} {cat.name if cat else ''} {pack_spec or ''}")[:320]

            prof = session.scalar(
                select(CommerceProductProfile).where(
                    CommerceProductProfile.source_namespace == ns,
                    CommerceProductProfile.product_id == prod.id,
                )
            )
            if prof is None:
                prof = CommerceProductProfile(
                    source_namespace=ns,
                    product_id=prod.id,
                    slug=desired_slug,
                    is_published_online=True,
                    is_featured=is_featured,
                    allow_preorder=False,
                    short_description=short_desc,
                    description_text=full_desc,
                    specifications_json=json.dumps(specs, ensure_ascii=False),
                    policy_note=POLICY_NOTE_DEFAULT,
                    tax_rate_pct=Decimal("0.00"),
                    weight_grams=0,
                    min_shelf_life_days=0,
                    min_order_qty=1,
                    max_order_qty=20,
                    qty_step=1,
                    display_order=idx * 10,
                    search_keywords_normalized=kw_norm,
                    published_at=now,
                    updated_by_user_id=admin_row.id,
                    created_at=now,
                    updated_at=now,
                )
                session.add(prof)
                report["profiles_created"] += 1
            else:
                prof.is_published_online = True
                prof.is_featured = is_featured or prof.is_featured
                if force_overwrite or not prof.short_description:
                    prof.short_description = short_desc
                if force_overwrite or not prof.description_text:
                    prof.description_text = full_desc
                if force_overwrite or not prof.specifications_json or prof.specifications_json == "{}":
                    prof.specifications_json = json.dumps(specs, ensure_ascii=False)
                if force_overwrite or not prof.policy_note:
                    prof.policy_note = POLICY_NOTE_DEFAULT
                if not prof.search_keywords_normalized:
                    prof.search_keywords_normalized = kw_norm
                if prof.published_at is None:
                    prof.published_at = now
                prof.updated_by_user_id = admin_row.id
                prof.updated_at = now
                report["profiles_updated"] += 1

            existing_media = list(
                session.scalars(
                    select(CommerceProductMedia).where(
                        CommerceProductMedia.source_namespace == ns,
                        CommerceProductMedia.product_id == prod.id,
                    )
                ).all()
            )
            if existing_media and not force_overwrite:
                report["media_skipped_existing"] += 1
            else:
                main_rel, thumb_rel, mime_type, size_bytes, sha256_hex, width, height = store_validated_commerce_image(
                    settings=settings,
                    raw_bytes=entry["_bytes"],
                    subdir="products",
                )
                for prev in existing_media:
                    prev.is_primary = False
                media_row = CommerceProductMedia(
                    public_id=f"cmed_{secrets.token_hex(10)}",
                    source_namespace=ns,
                    product_id=prod.id,
                    storage_relpath=main_rel,
                    thumbnail_relpath=thumb_rel,
                    mime_type=mime_type,
                    size_bytes=size_bytes,
                    sha256_hex=sha256_hex,
                    width=width,
                    height=height,
                    alt_text=f"{prod.product_name}"[:180],
                    sort_order=0,
                    is_primary=True,
                    source_type=str(entry.get("source_type") or "AI_GENERATED_STUDIO"),
                    source_ref=str(entry.get("source_ref") or f"manifest:{sku}")[:500],
                    license_note=str(
                        entry.get("license_note")
                        or "Ảnh studio sản phẩm tối giản không thương hiệu tạo phục vụ đồ án Retail Decision AI."
                    )[:255],
                    match_level=str(entry.get("match_level") or "GENERIC_UNBRANDED_SKU_EXACT_PACK"),
                    verified_at=now,
                    verified_by_user_id=admin_row.id,
                    uploaded_by_user_id=admin_row.id,
                    created_at=now,
                )
                session.add(media_row)
                report["media_inserted"] += 1

            for loc in store_locs:
                bl = session.scalar(
                    select(CommerceBranchListing).where(
                        CommerceBranchListing.source_namespace == ns,
                        CommerceBranchListing.location_id == loc.id,
                        CommerceBranchListing.product_id == prod.id,
                    )
                )
                if bl is None:
                    bl = CommerceBranchListing(
                        source_namespace=ns,
                        location_id=loc.id,
                        product_id=prod.id,
                        is_listed=True,
                        allow_preorder_local=False,
                        max_qty_per_order=20,
                        updated_by_user_id=admin_row.id,
                        created_at=now,
                        updated_at=now,
                    )
                    session.add(bl)
                else:
                    bl.is_listed = True
                    bl.updated_by_user_id = admin_row.id
                    bl.updated_at = now
                report["branch_listings_upserted"] += 1

        # 7. Default light homepage CMS version (v1 if none published, or v2 upgrade if requested)
        existing_homes = list(
            session.scalars(
                select(CommerceSiteContentVersion)
                .where(
                    CommerceSiteContentVersion.source_namespace == ns,
                    CommerceSiteContentVersion.content_key == "homepage",
                )
                .order_by(CommerceSiteContentVersion.version_number.desc())
            ).all()
        )
        current_published_home = next((r for r in existing_homes if r.status == "PUBLISHED"), None)
        max_ver = max((r.version_number for r in existing_homes), default=0)

        already_has_v2 = False
        if current_published_home is not None:
            try:
                cur_payload = json.loads(current_published_home.payload_json or "{}")
                already_has_v2 = isinstance(cur_payload.get("slides"), list) and len(cur_payload.get("slides", [])) > 0
            except Exception:
                already_has_v2 = False

        if publish_homepage_v2 and (not already_has_v2 or force_overwrite):
            for row_home in existing_homes:
                if row_home.status == "PUBLISHED":
                    row_home.status = "ARCHIVED"
            session.add(
                CommerceSiteContentVersion(
                    public_id=f"cms_{secrets.token_hex(10)}",
                    source_namespace=ns,
                    content_key="homepage",
                    content_type="HOMEPAGE_BLOCKS",
                    location_id=None,
                    version_number=max_ver + 1,
                    status="PUBLISHED",
                    title="Trang chủ bán hàng sáng xanh lá (v2)",
                    payload_json=json.dumps(_build_homepage_v2_payload(), ensure_ascii=False),
                    created_by_user_id=admin_row.id,
                    published_by_user_id=admin_row.id,
                    published_at=now,
                    created_at=now,
                )
            )
            report["homepage_published"] = True
            report["homepage_v2_published"] = True
        elif current_published_home is None:
            home_payload = _build_homepage_v2_payload() if publish_homepage_v2 else {
                "hero_title": "Hàng thiết yếu mỗi ngày, giá rõ ràng theo từng chi nhánh",
                "hero_subtitle": "Chọn nhanh thực phẩm khô, sữa, đồ uống và đồ dùng gia đình — sẵn sàng nhận tại quầy hoặc giao tận nơi.",
                "cta_label": "Xem tất cả sản phẩm",
                "hero_image_url": "/images/storefront-hero.webp",
            }
            session.add(
                CommerceSiteContentVersion(
                    public_id=f"cms_{secrets.token_hex(10)}",
                    source_namespace=ns,
                    content_key="homepage",
                    content_type="HOMEPAGE_BLOCKS",
                    location_id=None,
                    version_number=max_ver + 1,
                    status="PUBLISHED",
                    title="Trang chủ giao diện sáng (v1)",
                    payload_json=json.dumps(home_payload, ensure_ascii=False),
                    created_by_user_id=admin_row.id,
                    published_by_user_id=admin_row.id,
                    published_at=now,
                    created_at=now,
                )
            )
            report["homepage_published"] = True

        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="COMMERCE_CATALOG_BULK_PUBLISH",
            summary_vi=(
                f"Xuất bản danh mục trực tuyến: {len(entries)} SKU "
                f"(mới {report['profiles_created']}, cập nhật {report['profiles_updated']}, "
                f"ảnh mới {report['media_inserted']}, bỏ qua ảnh cũ {report['media_skipped_existing']})."
            ),
            severity="INFO",
            actor_user_id=admin_pub.id,
            actor_username=admin_pub.username,
            actor_role=admin_pub.role,
            target_type="CATALOG_BATCH",
            target_id=f"manifest_{len(entries)}",
            outcome="SUCCEEDED",
        )
        session.commit()

    invalidate_catalog_cache(ns)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Publish curated Retail Decision AI storefront catalog.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--dry-run", action="store_true", help="Validate manifest & DB eligibility without writing.")
    group.add_argument("--apply", action="store_true", help="Apply cutover, profiles, media, listings, and homepage.")
    parser.add_argument("--assets-dir", type=Path, default=ROOT / "data" / "commerce_catalog_assets")
    parser.add_argument("--namespace", type=str, default=None)
    parser.add_argument("--force-overwrite", action="store_true", help="Overwrite existing descriptions and append new primary media.")
    parser.add_argument("--publish-homepage-v2", action="store_true", help="Publish structured v2 homepage CMS slides & promo banners.")
    args = parser.parse_args()
    raise SystemExit(
        run_publisher(
            assets_dir=args.assets_dir,
            namespace_override=args.namespace,
            apply=bool(args.apply),
            force_overwrite=bool(args.force_overwrite),
            publish_homepage_v2=bool(args.publish_homepage_v2),
        )
    )


if __name__ == "__main__":
    main()
