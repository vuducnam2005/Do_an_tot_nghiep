"""Idempotent expansion of Retail + Storefront catalog to ~300 active SKUs (~280 published online).

Safety & unified-inventory guarantees:
1. Reads `data/commerce/catalog_300_plan.json` and `data/commerce_catalog_assets/manifest.json` and validates all 300 images.
2. Never alters prices, names, or stock quantities of the 120 baseline SKUs.
3. Creates the 186 new active SKUs at 0 stock via `Product` ORM (never writes `StockBalance` directly).
4. Ensures categories `Trà và cà phê` and `Thực phẩm khô` exist idempotently via `get_or_create_category`.
5. Upserts `CommerceProductProfile` (280 published + 20 active Retail-only) and imports unique primary images into
   `CommerceProductMedia` with full provenance metadata (`AI_GENERATED_STUDIO`).
6. Upserts `CommerceBranchListing` strictly on `ACTIVE` `STORE` locations (`HN01..HN05`).
7. When `--seed-project-opening-stock` is passed, seeds deterministic project opening balances ONLY for the 186 new SKUs
   strictly through idempotent `StockAdjustmentDoc` (`DISCREPANCY_ADJUSTMENT`), never touching existing baseline SKUs.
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

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER_APP_DIR = Path("/app")
API_ROOT = CONTAINER_APP_DIR if (CONTAINER_APP_DIR / "app").is_dir() else (REPO_ROOT / "services" / "api")
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))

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
)
from app.modules.commerce.search_utils import (  # noqa: E402
    build_product_search_text,
    extract_pack_spec_from_name,
    invalidate_catalog_cache,
    normalize_vi,
)
from app.modules.inventory.schemas import AdjustmentDocLineInput, CreateAdjustmentDocRequest  # noqa: E402
from app.modules.inventory.service import create_adjustment_doc  # noqa: E402
from app.modules.organization.models import OrgLocation  # noqa: E402
from app.modules.products.models import Product, ProductCategory  # noqa: E402
from app.modules.products.repository import get_or_create_category  # noqa: E402
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402

import app.modules.audit.models  # noqa: E401,E402,F401
import app.modules.customers.models  # noqa: E401,E402,F401
import app.modules.inventory.models  # noqa: E401,E402,F401
import app.modules.marketing.models  # noqa: E401,E402,F401
import app.modules.tenant.models  # noqa: E401,E402,F401

POLICY_NOTE_DEFAULT = (
    "Hỗ trợ kiểm tra sản phẩm khi nhận tại quầy hoặc khi giao hàng. "
    "Vui lòng gửi yêu cầu hỗ trợ trong mục Đơn hàng của tôi nếu sản phẩm bị hư hỏng, rách bao bì hoặc giao nhầm."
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
    "Trà và cà phê": "Bảo quản trong hũ kín, nơi khô thoáng và tránh ánh nắng trực tiếp để giữ nguyên hương thơm tự nhiên.",
    "Thực phẩm khô": "Ngâm rửa sạch theo hướng dẫn trước khi chế biến; đậy kín túi và giữ ở nơi khô ráo, thoáng mát.",
}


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


def _build_copy(product_name: str, category_name: str, pack_spec: str | None, unit: str | None) -> tuple[str, str, dict[str, str]]:
    spec_text = pack_spec or unit or "tiêu chuẩn"
    short_desc = f"{product_name} ({spec_text}) — lựa chọn thiết yếu thuộc nhóm {category_name.lower()}."[:300]
    usage = CATEGORY_USAGE_NOTE.get(
        category_name,
        "Bảo quản nơi khô ráo, thoáng mát và kiểm tra kỹ bao bì trước khi sử dụng.",
    )
    full_desc = (
        f"{product_name} là sản phẩm thuộc nhóm {category_name}, đóng gói theo quy cách {spec_text}. "
        f"{usage} Kiểm tra tồn khả dụng theo từng chi nhánh trước khi đặt nhận tại quầy hoặc giao tận nơi."
    )
    specs: dict[str, str] = {"Nhóm hàng": category_name}
    if pack_spec:
        specs["Quy cách"] = pack_spec
    if unit:
        specs["Đơn vị bán"] = unit
    return short_desc, full_desc, specs


def _deterministic_qty(sku: str, loc_code: str, *, is_warehouse: bool) -> int:
    digest = hashlib.sha256(f"{sku}:{loc_code}".encode("utf-8")).digest()
    val = int.from_bytes(digest[:2], "big")
    if is_warehouse:
        return 18 + (val % 15)  # 18..32 in central warehouse
    return 6 + (val % 8)  # 6..13 per retail branch


def _validate_plan_and_manifest(
    *,
    plan_path: Path,
    assets_dir: Path,
) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[str]]:
    errors: list[str] = []
    if not plan_path.is_file():
        return [], {}, [f"Missing plan JSON: {plan_path}"]
    manifest_path = assets_dir / "manifest.json"
    if not manifest_path.is_file():
        return [], {}, [f"Missing manifest.json: {manifest_path}"]

    plan_raw = json.loads(plan_path.read_text(encoding="utf-8"))
    plan_items = list(plan_raw.get("items_to_prepare") or [])
    manifest_raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest_items = list(manifest_raw.get("items") or [])

    if not plan_items or not manifest_items:
        return [], {}, ["Plan items or manifest items empty."]

    seen_skus: set[str] = set()
    seen_sha: dict[str, str] = {}
    manifest_by_sku: dict[str, dict[str, Any]] = {}
    for idx, row in enumerate(manifest_items, start=1):
        sku = str(row.get("sku") or "").strip()
        rel_file = str(row.get("image_file") or "").strip()
        if not sku or not rel_file:
            errors.append(f"Manifest row {idx}: missing sku or image_file.")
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
            errors.append(f"Missing WebP/image file for {sku}: {file_path}")
            continue
        data = file_path.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        if digest in seen_sha:
            errors.append(f"Duplicate image SHA-256 between {seen_sha[digest]} and {sku}")
            continue
        seen_sha[digest] = sku
        try:
            with Image.open(file_path) as im:
                if (im.format or "").upper() not in ("WEBP", "PNG", "JPEG"):
                    errors.append(f"Unsupported format for {sku}: {im.format}")
                    continue
        except Exception as exc:
            errors.append(f"Corrupt image for {sku}: {exc}")
            continue
        manifest_by_sku[sku] = {**row, "_path": file_path, "_bytes": data, "_sha256": digest}

    for item in plan_items:
        sku = str(item.get("sku") or "").strip()
        if sku not in manifest_by_sku:
            errors.append(f"Plan item {sku} does not have a verified image entry in manifest.json")

    return plan_items, manifest_by_sku, errors


def run_expansion(
    *,
    plan_path: Path,
    assets_dir: Path,
    namespace_override: str | None,
    apply: bool,
    seed_project_opening_stock: bool,
) -> dict[str, Any]:
    settings = get_settings()
    ns = (namespace_override or resolve_sales_source_profile(settings).source_namespace).strip()

    plan_items, manifest_by_sku, errors = _validate_plan_and_manifest(
        plan_path=plan_path,
        assets_dir=assets_dir,
    )
    report: dict[str, Any] = {
        "ok": len(errors) == 0,
        "mode": "APPLY" if apply else "DRY_RUN",
        "source_namespace": ns,
        "plan_items_count": len(plan_items),
        "manifest_total_count": len(manifest_by_sku),
        "errors": errors,
        "products_created": 0,
        "products_skipped_existing": 0,
        "categories_ensured": [],
        "profiles_created": 0,
        "profiles_updated": 0,
        "media_inserted": 0,
        "media_skipped_existing": 0,
        "branch_listings_upserted": 0,
        "opening_stock_docs_created": 0,
        "opening_stock_docs_replayed": 0,
    }
    if errors:
        return report

    with session_scope(settings) as session:
        def _snapshot_counts() -> dict[str, int]:
            total_p = int(session.scalar(select(func.count(Product.id)).where(Product.source_namespace == ns)) or 0)
            active_p = int(
                session.scalar(
                    select(func.count(Product.id)).where(
                        Product.source_namespace == ns,
                        Product.status == "ACTIVE",
                    )
                )
                or 0
            )
            published_p = int(
                session.scalar(
                    select(func.count(CommerceProductProfile.id))
                    .join(Product, Product.id == CommerceProductProfile.product_id)
                    .where(
                        CommerceProductProfile.source_namespace == ns,
                        CommerceProductProfile.is_published_online.is_(True),
                        Product.status == "ACTIVE",
                    )
                )
                or 0
            )
            with_media_p = int(
                session.scalar(
                    select(func.count(func.distinct(CommerceProductMedia.product_id))).where(
                        CommerceProductMedia.source_namespace == ns,
                    )
                )
                or 0
            )
            active_stores_cnt = int(
                session.scalar(
                    select(func.count(OrgLocation.id)).where(
                        OrgLocation.source_namespace == ns,
                        OrgLocation.location_type == "STORE",
                        OrgLocation.status == "ACTIVE",
                    )
                )
                or 0
            )
            return {
                "total_skus": total_p,
                "active_skus": active_p,
                "inactive_skus": total_p - active_p,
                "published_online_active_skus": published_p,
                "retail_only_active_skus": active_p - published_p,
                "skus_with_media": with_media_p,
                "active_stores": active_stores_cnt,
            }

        report["before_counts"] = _snapshot_counts()
        if not apply:
            existing_skus = set(
                session.scalars(select(Product.external_product_id).where(Product.source_namespace == ns)).all()
            )
            new_count = sum(1 for item in plan_items if item["action"] == "CREATE_NEW" and item["sku"] not in existing_skus)
            report["dry_run_would_create_new_products"] = new_count
            return report

        admin_row = session.scalar(
            select(AuthUser)
            .where(AuthUser.is_admin.is_(True), AuthUser.is_active.is_(True))
            .order_by(AuthUser.id.asc())
            .limit(1)
        )
        if admin_row is None:
            report["ok"] = False
            report["errors"].append("No active admin AuthUser found.")
            return report
        admin_pub = _build_admin_public(admin_row)
        now = _now()

        # 1. Ensure categories cleanly via normalized_name helper
        cat_by_name: dict[str, ProductCategory] = {}
        for item in plan_items:
            cname = str(item["category"]).strip()
            if cname not in cat_by_name:
                cat = get_or_create_category(session, source_namespace=ns, category_name=cname)
                cat.is_active = True
                cat_by_name[cname] = cat
                report["categories_ensured"].append(cat.name)
        session.flush()

        # Load existing products & active locations
        existing_prods = {
            p.external_product_id: p
            for p in session.scalars(select(Product).where(Product.source_namespace == ns)).all()
        }
        active_stores = list(
            session.scalars(
                select(OrgLocation)
                .where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.location_type == "STORE",
                    OrgLocation.status == "ACTIVE",
                )
                .order_by(OrgLocation.location_code.asc())
            ).all()
        )
        warehouse_locs = list(
            session.scalars(
                select(OrgLocation)
                .where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.location_type == "WAREHOUSE",
                    OrgLocation.status == "ACTIVE",
                )
                .order_by(OrgLocation.id.asc())
            ).all()
        )

        created_new_products: list[Product] = []

        # 2. Create missing products (0 stock!) & upsert profiles/media/listings
        for idx, item in enumerate(plan_items):
            sku = str(item["sku"]).strip()
            cat = cat_by_name[str(item["category"]).strip()]
            pack_spec = item.get("pack_spec") or extract_pack_spec_from_name(item["product_name"], item.get("unit"))
            prod = existing_prods.get(sku)

            if item["action"] == "CREATE_NEW":
                if prod is None:
                    search_norm = build_product_search_text(
                        product_name=str(item["product_name"]),
                        sku=sku,
                        category_name=cat.name,
                        pack_spec=pack_spec,
                    )
                    prod = Product(
                        public_id=f"prd_{secrets.token_hex(10)}",
                        source_namespace=ns,
                        external_product_id=sku,
                        product_name=str(item["product_name"]),
                        pack_spec=pack_spec,
                        search_text_normalized=search_norm,
                        category_id=cat.id,
                        unit=str(item["unit"]),
                        unit_conversion_factor=Decimal("1"),
                        selling_price=Decimal(str(item["selling_price_vnd"])),
                        cost_price=Decimal(str(item["cost_price_vnd"])),
                        currency="VND",
                        reorder_point=10,
                        status="ACTIVE",
                        data_classification="DEMO_SYNTHETIC_DATA",
                        provenance_confirmed_by="Hồ sơ mở rộng danh mục 300 SKU cấu hình đồ án (catalog_300_plan.json)",
                        created_by_user_id=admin_row.id,
                        updated_by_user_id=admin_row.id,
                        created_at=now,
                        updated_at=now,
                    )
                    session.add(prod)
                    session.flush()
                    existing_prods[sku] = prod
                    created_new_products.append(prod)
                    report["products_created"] += 1
                else:
                    report["products_skipped_existing"] += 1
            elif prod is None:
                report["ok"] = False
                report["errors"].append(f"PUBLISH_EXISTING SKU missing in DB: {sku}")
                return report

            # Upsert CommerceProductProfile
            is_pub = bool(item.get("is_published_online", True))
            short_desc, full_desc, specs = _build_copy(prod.product_name, cat.name, prod.pack_spec or pack_spec, prod.unit)
            desired_slug = _make_slug(prod.product_name, sku)
            kw_norm = normalize_vi(f"{prod.product_name} {cat.name} {prod.pack_spec or ''}")[:320]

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
                    is_published_online=is_pub,
                    is_featured=False,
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
                    display_order=1000 + idx * 10,
                    search_keywords_normalized=kw_norm,
                    published_at=now if is_pub else None,
                    updated_by_user_id=admin_row.id,
                    created_at=now,
                    updated_at=now,
                )
                session.add(prof)
                report["profiles_created"] += 1
            else:
                prof.is_published_online = is_pub
                if not prof.short_description:
                    prof.short_description = short_desc
                if not prof.description_text:
                    prof.description_text = full_desc
                if not prof.specifications_json or prof.specifications_json == "{}":
                    prof.specifications_json = json.dumps(specs, ensure_ascii=False)
                if not prof.policy_note:
                    prof.policy_note = POLICY_NOTE_DEFAULT
                if not prof.search_keywords_normalized:
                    prof.search_keywords_normalized = kw_norm
                if is_pub and prof.published_at is None:
                    prof.published_at = now
                prof.updated_by_user_id = admin_row.id
                prof.updated_at = now
                report["profiles_updated"] += 1

            # Import unique verified media if absent
            has_media = session.scalar(
                select(CommerceProductMedia.id).where(
                    CommerceProductMedia.source_namespace == ns,
                    CommerceProductMedia.product_id == prod.id,
                ).limit(1)
            )
            if has_media is not None:
                report["media_skipped_existing"] += 1
            else:
                m_entry = manifest_by_sku[sku]
                main_rel, thumb_rel, mime_type, size_bytes, sha256_hex, width, height = store_validated_commerce_image(
                    settings=settings,
                    raw_bytes=m_entry["_bytes"],
                    subdir="products",
                )
                session.add(
                    CommerceProductMedia(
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
                        source_type=str(m_entry.get("source_type") or "AI_GENERATED_STUDIO"),
                        source_ref=str(m_entry.get("source_ref") or f"manifest:{sku}")[:500],
                        license_note=str(
                            m_entry.get("license_note")
                            or "Ảnh studio tối giản không thương hiệu phục vụ đồ án Retail Decision AI (DEMO_SYNTHETIC_DATA)."
                        )[:255],
                        match_level=str(m_entry.get("match_level") or "GENERIC_UNBRANDED_SKU_EXACT_PACK"),
                        verified_at=now,
                        verified_by_user_id=admin_row.id,
                        uploaded_by_user_id=admin_row.id,
                        created_at=now,
                    )
                )
                report["media_inserted"] += 1

            if is_pub:
                for store in active_stores:
                    bl = session.scalar(
                        select(CommerceBranchListing).where(
                            CommerceBranchListing.source_namespace == ns,
                            CommerceBranchListing.location_id == store.id,
                            CommerceBranchListing.product_id == prod.id,
                        )
                    )
                    if bl is None:
                        session.add(
                            CommerceBranchListing(
                                source_namespace=ns,
                                location_id=store.id,
                                product_id=prod.id,
                                is_listed=True,
                                allow_preorder_local=False,
                                max_qty_per_order=20,
                                updated_by_user_id=admin_row.id,
                                created_at=now,
                                updated_at=now,
                            )
                        )
                    else:
                        bl.is_listed = True
                        bl.updated_by_user_id = admin_row.id
                        bl.updated_at = now
                    report["branch_listings_upserted"] += 1

        session.flush()

        # 3. Optional deterministic opening balances ONLY for the 186 CREATE_NEW SKUs, strictly via StockAdjustmentDoc
        if seed_project_opening_stock:
            new_skus_only = [
                existing_prods[item["sku"]]
                for item in plan_items
                if item["action"] == "CREATE_NEW" and item["sku"] in existing_prods
            ]
            target_locs = [*warehouse_locs, *active_stores]
            for loc in target_locs:
                is_wh = loc.location_type == "WAREHOUSE"
                # Chunk into <= 150 lines (schema limit 200)
                for c_idx in range(0, len(new_skus_only), 150):
                    chunk = new_skus_only[c_idx : c_idx + 150]
                    lines = [
                        AdjustmentDocLineInput(
                            product_id=p.public_id,
                            quantity_delta=_deterministic_qty(p.external_product_id, loc.location_code, is_warehouse=is_wh),
                            line_reason=f"Định mức mở bán cấu hình dự án 300 SKU ({loc.location_code})",
                        )
                        for p in chunk
                    ]
                    doc_res = create_adjustment_doc(
                        session,
                        settings=settings,
                        current_user=admin_pub,
                        payload=CreateAdjustmentDocRequest(
                            location_id=loc.public_id,
                            doc_type="DISCREPANCY_ADJUSTMENT",
                            reason=f"Nạp định mức mở bán cấu hình dự án danh mục 300 SKU tại {loc.location_name} (DEMO_SYNTHETIC_DATA).",
                            idempotency_key=f"cat300-open-{loc.public_id}-{c_idx // 150}",
                            lines=lines,
                        ),
                    )
                    if doc_res.idempotent_replay:
                        report["opening_stock_docs_replayed"] += 1
                    else:
                        report["opening_stock_docs_created"] += 1

        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="CATALOG_300_EXPANSION",
            summary_vi=(
                f"Mở rộng danh mục 300 SKU: tạo mới {report['products_created']} SKU ở tồn 0, "
                f"hồ sơ mới {report['profiles_created']}, ảnh mới {report['media_inserted']}, "
                f"chứng từ tồn mở bán mới {report['opening_stock_docs_created']}."
            ),
            severity="INFO",
            actor_user_id=admin_pub.id,
            actor_username=admin_pub.username,
            actor_role=admin_pub.role,
            target_type="CATALOG_BATCH",
            target_id="catalog_300_expansion",
            outcome="SUCCEEDED",
        )
        session.flush()
        report["after_counts"] = _snapshot_counts()
        session.commit()

    invalidate_catalog_cache(ns)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Expand catalog to ~300 active SKUs safely.")
    mode_grp = parser.add_mutually_exclusive_group(required=True)
    mode_grp.add_argument("--dry-run", action="store_true")
    mode_grp.add_argument("--apply", action="store_true")
    parser.add_argument("--seed-project-opening-stock", action="store_true")
    parser.add_argument("--plan-path", type=Path, default=REPO_ROOT / "data" / "commerce" / "catalog_300_plan.json")
    parser.add_argument("--assets-dir", type=Path, default=REPO_ROOT / "data" / "commerce_catalog_assets")
    parser.add_argument("--namespace", type=str, default=None)
    args = parser.parse_args()

    res = run_expansion(
        plan_path=args.plan_path,
        assets_dir=args.assets_dir,
        namespace_override=args.namespace,
        apply=bool(args.apply),
        seed_project_opening_stock=bool(args.seed_project_opening_stock),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
