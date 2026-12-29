"""Idempotent catalog expansion 390 -> 500 active online products + official ledger restock (150-240/branch for staples)."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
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
from app.modules.inventory.models import StockBalance  # noqa: E402
from app.modules.inventory.schemas import AdjustmentDocLineInput, CreateAdjustmentDocRequest  # noqa: E402
from app.modules.inventory.service import create_adjustment_doc  # noqa: E402
from app.modules.organization.models import OrgLocation  # noqa: E402
from app.modules.products.models import Product, ProductCategory, ProductPriceAudit  # noqa: E402
from app.modules.products.repository import get_or_create_category  # noqa: E402
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402

import app.modules.audit.models  # noqa: E401,E402,F401
import app.modules.customers.models  # noqa: E401,E402,F401
import app.modules.finance.models  # noqa: E401,E402,F401
import app.modules.inventory.models  # noqa: E401,E402,F401
import app.modules.marketing.models  # noqa: E401,E402,F401
import app.modules.product_recommender.models  # noqa: E401,E402,F401
import app.modules.replenishment.models  # noqa: E401,E402,F401
import app.modules.simulation.models  # noqa: E401,E402,F401
import app.modules.tenant.models  # noqa: E401,E402,F401

POLICY_NOTE_DEFAULT = (
    "Hỗ trợ kiểm tra sản phẩm khi nhận tại quầy hoặc khi giao hàng. "
    "Vui lòng gửi yêu cầu hỗ trợ trong mục Đơn hàng của tôi nếu sản phẩm bị hư hỏng, rách bao bì hoặc giao nhầm."
)

POLICY_NOTE_ALCOHOL = (
    "Sản phẩm đồ uống có cồn chỉ dành cho khách hàng từ đủ 18 tuổi trở lên. "
    "Vui lòng thưởng thức có trách nhiệm và không điều khiển phương tiện sau khi sử dụng. "
    "Hỗ trợ kiểm tra nguyên vẹn bao bì khi nhận hàng."
)

CATEGORY_USAGE_NOTE = {
    "Mì và thực phẩm ăn liền": "Chế biến nhanh gọn trong 3–4 phút theo hướng dẫn trên bao bì; bảo quản nơi khô ráo, tránh ánh nắng trực tiếp.",
    "Xốt nấu ăn & Gia vị lẩu": "Giúp chế biến món ăn chuẩn vị nhanh chóng; đậy kín nắp và bảo quản mát sau khi mở bao bì.",
    "Gia vị": "Bảo quản nơi khô thoáng, đậy kín nắp sau mỗi lần sử dụng để giữ trọn hương vị.",
    "Bánh kẹo": "Dùng trực tiếp sau khi mở gói; bảo quản nơi thoáng mát để giữ độ giòn ngon.",
    "Đồ uống": "Ngon hơn khi uống lạnh; bảo quản nơi khô mát và tránh ánh nắng trực tiếp.",
    "Sữa và sản phẩm sữa": "Lắc đều trước khi uống, ngon hơn khi dùng lạnh; bảo quản nơi thoáng mát hoặc ngăn mát theo hướng dẫn bao bì.",
    "Sữa chua, Phô mai & Bánh tươi": "Bảo quản ngăn mát 2–8°C đối với sản phẩm lạnh và nơi khô thoáng với bánh tươi; dùng ngon nhất trước hạn sử dụng.",
    "Thực phẩm đông lạnh & Chế biến": "Bảo quản lạnh/đông theo hướng dẫn trên bao bì; rã đông tự nhiên và chế biến chín kỹ trước khi thưởng thức.",
    "Bia & Đồ uống tiệc": "Ngon hơn khi ướp lạnh 4–8°C. Sản phẩm dành cho người từ đủ 18 tuổi trở lên; thưởng thức có trách nhiệm, không lái xe khi đã uống.",
    "Mẹ và Bé": "Kiểm tra kỹ thông tin độ tuổi, liều lượng và hướng dẫn sử dụng trên bao bì trước khi dùng cho bé.",
    "Sức khỏe & Thực phẩm bổ sung": "Sử dụng đúng liều lượng khuyến nghị trên bao bì; sản phẩm hỗ trợ dinh dưỡng và sinh hoạt hằng ngày, bảo quản nơi khô ráo thoáng mát.",
    "Thú cưng & Văn phòng phẩm": "Bảo quản nơi khô thoáng, đậy kín túi thức ăn thú cưng sau khi mở để giữ độ giòn và hương vị.",
}

FAST_MOVING_KEYWORDS = (
    "hao hao", "cung dinh", "omachi", "kokomi", "pho bo", "pho ga",
    "sa te", "chua ngot", "tuong ot", "chinsu", "chin su", "nuoc mam",
    "coca", "pepsi", "7up", "sprite", "sting", "fanta", "aquafina", "lavie",
    "sua tuoi", "vinamilk", "milo", "fami", "chocopie", "custas",
)

CORE_DAILY_CATEGORIES = {
    "Mì và thực phẩm ăn liền",
    "Xốt nấu ăn & Gia vị lẩu",
    "Gia vị",
    "Đồ uống",
    "Sữa và sản phẩm sữa",
    "Bánh kẹo",
    "Gạo và ngũ cốc đóng gói",
    "Trà và cà phê",
    "Thực phẩm khô",
    "Đồ hộp",
    "Vệ sinh gia đình",
    "Chăm sóc cá nhân",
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


def _build_branded_copy(
    product_name: str,
    brand_name: str,
    category_name: str,
    pack_spec: str | None,
    unit: str | None,
) -> tuple[str, str, dict[str, str], str]:
    spec_text = pack_spec or unit or "tiêu chuẩn"
    short_desc = f"{product_name} ({spec_text}) — thương hiệu {brand_name}, nhóm {category_name.lower()}."[:300]
    usage = CATEGORY_USAGE_NOTE.get(
        category_name,
        "Bảo quản nơi khô ráo, thoáng mát và kiểm tra kỹ bao bì trước khi sử dụng.",
    )
    full_desc = (
        f"{product_name} thuộc thương hiệu {brand_name}, nhóm hàng {category_name}, đóng gói quy cách {spec_text}. "
        f"{usage} Kiểm tra tồn khả dụng theo từng chi nhánh trước khi đặt nhận tại quầy hoặc giao tận nơi."
    )
    specs: dict[str, str] = {"Thương hiệu": brand_name, "Nhóm hàng": category_name}
    if pack_spec:
        specs["Quy cách"] = pack_spec
    if unit:
        specs["Đơn vị bán"] = unit
    policy = POLICY_NOTE_ALCOHOL if category_name == "Bia & Đồ uống tiệc" else POLICY_NOTE_DEFAULT
    return short_desc, full_desc, specs, policy


def _target_stock_qty(
    sku: str,
    product_name: str,
    category_name: str,
    loc_code: str,
    *,
    is_warehouse: bool,
) -> int:
    """Deterministic abundant supermarket target stock per product & location."""
    digest = hashlib.sha256(f"stock500-v1:{sku}:{loc_code}".encode("utf-8")).digest()
    val = int.from_bytes(digest[:2], "big")
    norm_name = normalize_vi(product_name)
    is_fast = any(kw in norm_name for kw in FAST_MOVING_KEYWORDS)
    is_core = category_name in CORE_DAILY_CATEGORIES

    if is_warehouse:
        if is_fast:
            return 450 + (val % 201)  # 450..650
        if is_core:
            return 320 + (val % 181)  # 320..500
        return 200 + (val % 151)      # 200..350

    # Retail store branch levels (e.g. Mi Hao Hao ~ 185..245, daily staples ~ 140..210, specialty ~ 85..150)
    if is_fast:
        return 185 + (val % 61)       # 185..245
    if is_core:
        return 140 + (val % 71)       # 140..210
    return 85 + (val % 66)            # 85..150


def _verify_image_file(path: Path) -> tuple[bytes, int, int, str]:
    raw = path.read_bytes()
    if not raw:
        raise ValueError(f"Empty image file: {path}")
    with Image.open(path) as im:
        fmt = (im.format or "").upper()
        if fmt not in ("WEBP", "PNG", "JPEG"):
            raise ValueError(f"Unsupported format {fmt} for {path}")
        w, h = im.size
        im.verify()
    return raw, int(w), int(h), hashlib.sha256(raw).hexdigest()


def _validate_manifest(*, manifest_path: Path, images_dir: Path) -> tuple[list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    if not manifest_path.is_file():
        return [], [f"Missing manifest JSON: {manifest_path}"]
    if not images_dir.is_dir():
        return [], [f"Missing images directory: {images_dir}"]

    raw_doc = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = list(raw_doc.get("items") or [])
    if not items:
        return [], ["Manifest has 0 items."]

    seen_skus: set[str] = set()
    seen_sha: dict[str, str] = {}
    validated: list[dict[str, Any]] = []

    for idx, row in enumerate(items, start=1):
        sku = str(row.get("sku") or "").strip()
        status = str(row.get("status") or "").strip().upper()
        if not sku:
            errors.append(f"Row {idx}: missing sku")
            continue
        if sku in seen_skus:
            errors.append(f"Duplicate code in manifest: {sku}")
            continue
        seen_skus.add(sku)
        if status != "VALIDATED":
            errors.append(f"{sku}: status is '{status}' (must be VALIDATED)")
            continue
        img_path = (images_dir / f"{sku}.webp").resolve()
        if not img_path.is_file():
            errors.append(f"Missing validated WebP image for {sku}: {img_path}")
            continue
        try:
            img_bytes, w, h, sha = _verify_image_file(img_path)
        except Exception as exc:
            errors.append(f"Image verification failed for {sku}: {exc}")
            continue
        if sha in seen_sha:
            errors.append(f"Duplicate image SHA-256 between {seen_sha[sha]} and {sku}")
            continue
        seen_sha[sha] = sku

        sell = Decimal(str(row["new_selling_price_vnd"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        cost = Decimal(str(row["new_cost_price_vnd"])).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if sell <= 0 or cost <= 0 or cost >= sell:
            errors.append(f"Invalid price/cost for {sku}: sell={sell}, cost={cost}")
            continue

        validated.append(
            {
                **row,
                "_img_path": img_path,
                "_img_bytes": img_bytes,
                "_img_w": w,
                "_img_h": h,
                "_img_sha": sha,
                "_sell_dec": sell,
                "_cost_dec": cost,
            }
        )
    return validated, errors


def run_expansion_and_restock(
    *,
    manifest_path: Path,
    images_dir: Path,
    apply: bool,
    restock_all_500: bool,
) -> dict[str, Any]:
    settings = get_settings()
    ns = resolve_sales_source_profile(settings).source_namespace

    validated_items, val_errors = _validate_manifest(manifest_path=manifest_path, images_dir=images_dir)
    report: dict[str, Any] = {
        "ok": False,
        "mode": "APPLY" if apply else "DRY_RUN",
        "source_namespace": ns,
        "expansion_items_validated": len(validated_items),
        "errors": list(val_errors),
        "products_created": 0,
        "products_skipped_existing": 0,
        "profiles_created": 0,
        "profiles_updated": 0,
        "media_inserted": 0,
        "media_skipped_existing": 0,
        "branch_listings_upserted": 0,
        "restock_docs_created": 0,
        "restock_docs_replayed": 0,
        "restock_total_units_added": 0,
        "before_counts": {},
        "after_counts": {},
    }
    if val_errors:
        return report

    with session_scope(settings) as session:
        admin_row = session.scalar(
            select(AuthUser).where(AuthUser.role == "admin", AuthUser.is_active.is_(True)).order_by(AuthUser.id.asc())
        )
        if admin_row is None:
            report["errors"].append("No active admin user found.")
            return report
        admin_pub = _build_admin_public(admin_row)
        now = _now()

        def _snapshot_counts() -> dict[str, int]:
            active_cnt = int(
                session.scalar(
                    select(func.count(Product.id)).where(Product.source_namespace == ns, Product.status == "ACTIVE")
                )
                or 0
            )
            pub_cnt = int(
                session.scalar(
                    select(func.count(CommerceProductProfile.id))
                    .join(Product, Product.id == CommerceProductProfile.product_id)
                    .where(
                        Product.source_namespace == ns,
                        Product.status == "ACTIVE",
                        CommerceProductProfile.is_published_online.is_(True),
                    )
                )
                or 0
            )
            media_cnt = int(
                session.scalar(
                    select(func.count(func.distinct(CommerceProductMedia.product_id)))
                    .join(Product, Product.id == CommerceProductMedia.product_id)
                    .where(Product.source_namespace == ns, Product.status == "ACTIVE")
                )
                or 0
            )
            on_hand_sum = int(
                session.scalar(
                    select(func.coalesce(func.sum(StockBalance.on_hand_quantity), 0)).where(
                        StockBalance.source_namespace == ns
                    )
                )
                or 0
            )
            return {
                "active_products": active_cnt,
                "published_online": pub_cnt,
                "products_with_media": media_cnt,
                "total_on_hand_units": on_hand_sum,
            }

        report["before_counts"] = _snapshot_counts()

        active_stores = list(
            session.scalars(
                select(OrgLocation)
                .where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.status == "ACTIVE",
                    OrgLocation.location_type == "STORE",
                    OrgLocation.is_system_unknown.is_(False),
                )
                .order_by(OrgLocation.location_code.asc())
            ).all()
        )
        warehouse_locs = list(
            session.scalars(
                select(OrgLocation)
                .where(
                    OrgLocation.source_namespace == ns,
                    OrgLocation.status == "ACTIVE",
                    OrgLocation.location_type == "WAREHOUSE",
                    OrgLocation.is_system_unknown.is_(False),
                )
                .order_by(OrgLocation.location_code.asc())
            ).all()
        )
        if not active_stores:
            report["errors"].append("No active STORE locations found.")
            return report

        cat_by_name = {
            c.name: c
            for c in session.scalars(select(ProductCategory).where(ProductCategory.source_namespace == ns)).all()
        }
        cat_by_id = {int(c.id): c.name for c in cat_by_name.values()}
        existing_prods = {
            p.external_product_id: p
            for p in session.scalars(select(Product).where(Product.source_namespace == ns)).all()
        }

        # 1. Insert 110 new products + profiles + media + active store listings
        for idx, item in enumerate(validated_items):
            sku = str(item["sku"]).strip()
            cname = str(item["category"]).strip()
            brand_name = str(item["brand_name"]).strip()
            prod_name = str(item["new_product_name"]).strip()
            unit = str(item["unit"]).strip()
            pack_spec = str(item.get("pack_spec") or "").strip() or extract_pack_spec_from_name(prod_name, unit)
            sell_dec: Decimal = item["_sell_dec"]
            cost_dec: Decimal = item["_cost_dec"]

            if cname not in cat_by_name and apply:
                cat = get_or_create_category(session, source_namespace=ns, category_name=cname)
                cat.is_active = True
                session.flush()
                cat_by_name[cname] = cat
                cat_by_id[int(cat.id)] = cname

            prod = existing_prods.get(sku)
            if prod is None:
                report["products_created"] += 1
                if apply:
                    cat = cat_by_name[cname]
                    search_norm = build_product_search_text(
                        product_name=prod_name,
                        sku=sku,
                        category_name=cat.name,
                        brand_name=brand_name,
                        pack_spec=pack_spec,
                    )
                    prod = Product(
                        public_id=f"prd_{secrets.token_hex(10)}",
                        source_namespace=ns,
                        external_product_id=sku,
                        product_name=prod_name,
                        brand_name=brand_name,
                        pack_spec=pack_spec,
                        search_text_normalized=search_norm,
                        category_id=cat.id,
                        unit=unit,
                        unit_conversion_factor=Decimal("1"),
                        selling_price=sell_dec,
                        cost_price=cost_dec,
                        currency="VND",
                        reorder_point=25,
                        status="ACTIVE",
                        data_classification="DEMO_SYNTHETIC_DATA",
                        provenance_confirmed_by="Mở rộng danh mục 500 sản phẩm thương hiệu Việt Nam + ảnh Google AI Studio (2026-12-17)",
                        created_by_user_id=admin_row.id,
                        updated_by_user_id=admin_row.id,
                        created_at=now,
                        updated_at=now,
                    )
                    session.add(prod)
                    session.flush()
                    session.add(
                        ProductPriceAudit(
                            public_id=f"paud_{secrets.token_hex(10)}",
                            source_namespace=ns,
                            product_id=prod.id,
                            price_field="BASE_SELLING_PRICE",
                            old_price=None,
                            new_price=sell_dec,
                            currency="VND",
                            reason=f"Khởi tạo giá bán thị trường Việt Nam ({brand_name})",
                            changed_by_user_id=admin_row.id,
                            created_at=now,
                        )
                    )
                    session.add(
                        ProductPriceAudit(
                            public_id=f"paud_{secrets.token_hex(10)}",
                            source_namespace=ns,
                            product_id=prod.id,
                            price_field="BASE_COST_PRICE",
                            old_price=None,
                            new_price=cost_dec,
                            currency="VND",
                            reason=f"Khởi tạo giá vốn tham chiếu ({brand_name})",
                            changed_by_user_id=admin_row.id,
                            created_at=now,
                        )
                    )
                    existing_prods[sku] = prod
            else:
                report["products_skipped_existing"] += 1

            if not apply:
                continue

            assert prod is not None
            short_desc, full_desc, specs, policy = _build_branded_copy(prod.product_name, brand_name, cname, pack_spec, unit)
            desired_slug = _make_slug(prod.product_name, sku)
            kw_norm = normalize_vi(f"{prod.product_name} {brand_name} {cname} {pack_spec or ''}")[:320]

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
                    is_featured=False,
                    allow_preorder=False,
                    short_description=short_desc,
                    description_text=full_desc,
                    specifications_json=json.dumps(specs, ensure_ascii=False),
                    policy_note=policy,
                    tax_rate_pct=Decimal("0.00"),
                    weight_grams=0,
                    min_shelf_life_days=0,
                    min_order_qty=1,
                    max_order_qty=50,
                    qty_step=1,
                    display_order=4000 + idx * 10,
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
                prof.short_description = short_desc
                prof.description_text = full_desc
                prof.specifications_json = json.dumps(specs, ensure_ascii=False)
                prof.policy_note = policy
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
            input_sha_tag = f":sha256:{item['_img_sha'][:16]}"
            if any(
                m.is_primary
                and (m.sha256_hex == item["_img_sha"] or (m.source_ref and input_sha_tag in m.source_ref))
                for m in existing_media
            ):
                report["media_skipped_existing"] += 1
            else:
                for old_m in existing_media:
                    session.delete(old_m)
                session.flush()
                main_rel, thumb_rel, mime_type, size_bytes, sha256_hex, width, height = store_validated_commerce_image(
                    settings=settings,
                    raw_bytes=item["_img_bytes"],
                    subdir="products",
                )
                model_id = str(item.get("model_id") or "google-ai-studio-image")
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
                        alt_text=str(item.get("alt_text_vi") or prod.product_name)[:180],
                        sort_order=0,
                        is_primary=True,
                        source_type="AI_GENERATED_STUDIO",
                        source_ref=f"google-ai-studio:{model_id}:expand500:{sku}{input_sha_tag}"[:500],
                        license_note=(
                            f"AI_GENERATED_REVIEW_REQUIRED | Google AI Studio ({model_id}) đã kiểm duyệt trực quan cho {brand_name} ({sku}); "
                            "DEMO_SYNTHETIC_DATA."
                        )[:255],
                        match_level="EXACT_BRANDED_SKU",
                        verified_at=now,
                        verified_by_user_id=admin_row.id,
                        uploaded_by_user_id=admin_row.id,
                        created_at=now,
                    )
                )
                report["media_inserted"] += 1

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
                            max_qty_per_order=50,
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

        if apply:
            session.flush()

        # 2. Abundant realistic supermarket restock across ALL 500 ACTIVE products via official idempotent StockAdjustmentDoc
        if restock_all_500:
            active_prods = sorted(
                [p for p in existing_prods.values() if p.status == "ACTIVE"],
                key=lambda p: p.external_product_id,
            )
            bal_rows = session.scalars(
                select(StockBalance).where(StockBalance.source_namespace == ns)
            ).all()
            bal_map = {(int(b.location_id), int(b.product_id)): int(b.on_hand_quantity) for b in bal_rows}

            target_locs = [*warehouse_locs, *active_stores]
            for loc in target_locs:
                is_wh = loc.location_type == "WAREHOUSE"
                # Group all 500 products into stable deterministic chunks of 100 by sorted product code
                for c_idx in range(0, len(active_prods), 100):
                    chunk = active_prods[c_idx : c_idx + 100]
                    lines: list[AdjustmentDocLineInput] = []
                    chunk_units = 0
                    for p in chunk:
                        cname = cat_by_id.get(int(p.category_id), "Tổng hợp")
                        desired_qty = _target_stock_qty(
                            p.external_product_id, p.product_name, cname, loc.location_code, is_warehouse=is_wh
                        )
                        cur_qty = bal_map.get((int(loc.id), int(p.id)), 0)
                        delta = desired_qty - cur_qty
                        if delta > 0:
                            chunk_units += delta
                            lines.append(
                                AdjustmentDocLineInput(
                                    product_id=p.public_id,
                                    quantity_delta=delta,
                                    line_reason=f"Bổ sung định mức tồn kho siêu thị 500 mặt hàng ({loc.location_code})",
                                )
                            )
                    if not lines:
                        continue
                    report["restock_total_units_added"] += chunk_units
                    if not apply:
                        report["restock_docs_created"] += 1
                        continue
                    doc_res = create_adjustment_doc(
                        session,
                        settings=settings,
                        current_user=admin_pub,
                        payload=CreateAdjustmentDocRequest(
                            location_id=loc.public_id,
                            doc_type="DISCREPANCY_ADJUSTMENT",
                            reason=(
                                f"Nhập bổ sung định mức tồn kho dồi dào cho danh mục 500 sản phẩm tại {loc.location_name} "
                                "(DEMO_SYNTHETIC_DATA)."
                            ),
                            idempotency_key=f"cat500-restock-v1-{loc.public_id}-{c_idx // 100}",
                            lines=lines,
                        ),
                    )
                    if doc_res.idempotent_replay:
                        report["restock_docs_replayed"] += 1
                    else:
                        report["restock_docs_created"] += 1

        if apply:
            record_central_audit_event(
                session,
                source_namespace=ns,
                event_domain="OPERATIONS",
                event_action="CATALOG_500_EXPANSION_AND_RESTOCK",
                summary_vi=(
                    f"Mở rộng danh mục lên 500 sản phẩm (+{report['products_created']} mới) và "
                    f"bổ sung tồn kho qua chứng từ sổ kho (+{report['restock_total_units_added']} đơn vị)."
                ),
                severity="INFO",
                actor_user_id=admin_row.id,
                actor_username=admin_row.username,
                actor_role=admin_row.role,
                target_type="CATALOG_BATCH",
                target_id="expand_500_v1",
                outcome="SUCCEEDED",
            )
            session.commit()
            invalidate_catalog_cache(ns)

        report["after_counts"] = _snapshot_counts()
        report["ok"] = True
        return report


def main() -> None:
    parser = argparse.ArgumentParser(description="Expand catalog 390 -> 500 products & restock via ledger docs.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--images-dir", type=Path, required=True)
    parser.add_argument("--restock-all-500", action="store_true")
    args = parser.parse_args()

    res = run_expansion_and_restock(
        manifest_path=args.manifest,
        images_dir=args.images_dir,
        apply=bool(args.apply),
        restock_all_500=bool(args.restock_all_500),
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    if not res.get("ok"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
