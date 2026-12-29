"""Idempotent Tet 2027 catalog + CMS homepage v5 seeder.

Seeds 12 brand-new Vietnamese Lunar New Year (Tet Dinh Mui 2027) products with verified
Nano Banana 800x800 WebP studio photos under category "Quà Tết & Đặc Sản Xuân" across
Central Warehouse + 5 Hanoi branches via official StockAdjustmentDoc and WAC CostDeclarations,
sets category priority display_order, and publishes CMS homepage v5 for Tet 2027.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import secrets
import sys
from typing import Any

from sqlalchemy import func, select

REPO_ROOT = Path(__file__).resolve().parents[1]
CONTAINER_APP_DIR = Path("/app")
API_ROOT = CONTAINER_APP_DIR if (CONTAINER_APP_DIR / "app").is_dir() else (REPO_ROOT / "services" / "api")
if str(API_ROOT) not in sys.path:
    sys.path.insert(0, str(API_ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import expand_catalog_nanobanana_54 as exp54  # noqa: E402
from app.core.config import get_settings  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.modules.auth.models import AuthUser  # noqa: E402
from app.modules.commerce.models import CommerceSiteContentVersion  # noqa: E402
from app.modules.commerce.search_utils import invalidate_catalog_cache  # noqa: E402
from app.modules.products.models import ProductCategory  # noqa: E402
from app.modules.sales.profiles import resolve_sales_source_profile  # noqa: E402

TET_CATEGORY = "Quà Tết & Đặc Sản Xuân"
TET_CMS_TITLE = "Trang chủ Chào Xuân Đinh Mùi 2027 — Rồng Bay Phượng Múa & Chợ Tết"

exp54.CATEGORY_USAGE_NOTE[TET_CATEGORY] = (
    "Tuyển chọn quà biếu và đặc sản Tết Đinh Mùi 2027 sang trọng, đóng gói chỉn chu; "
    "bảo quản nơi khô ráo thoáng mát (hoặc ngăn mát 2–8°C đối với bánh tét, giò lụa, củ kiệu) "
    "và dùng ngon nhất trước hạn sử dụng in trên bao bì."
)
exp54.CATEGORY_TO_SUPPLIER_CODE[TET_CATEGORY] = "NCC-DACSAN-VN"


def _build_tet_cms_payload() -> dict[str, Any]:
    cat_url = "/products?category=Qu%C3%A0%20T%E1%BA%BFt%20%26%20%C4%90%E1%BA%B7c%20S%E1%BA%A3n%20Xu%C3%A2n"
    return {
        "hero_title": "Khai Xuân Rực Rỡ\nĐủ Đầy Lộc Tết Sum Vầy",
        "hero_subtitle": (
            "Sắm trọn bánh kẹo, giỏ quà biếu, đồ uống tiệc và nguyên liệu mâm cỗ đầu năm. "
            "Đặt trực tuyến nhanh chóng, nhận tại cơ sở gần bạn hoặc giao tận nơi."
        ),
        "cta_label": "Sắm Quà Tết & Đặc Sản",
        "hero_image_url": "/images/banners/hero-tet-2027-desktop.webp",
        "slides": [
            {
                "id": "slide-tet-2027",
                "eyebrow": "Chào Xuân Đinh Mùi · Tết Đoàn Viên 2027",
                "title": "Khai Xuân Rực Rỡ\nĐủ Đầy Lộc Tết Sum Vầy",
                "subtitle": (
                    "Hộp quà biếu Hoàng Gia, bánh tét, giò lụa, mứt Tết bát vị, hạt điều rang củi "
                    "và củ kiệu Huế — sẵn hàng theo từng chi nhánh."
                ),
                "cta_label": "Sắm Quà Tết & Đặc Sản",
                "cta_href": cat_url,
                "secondary_cta_label": "Xem bộ Combo & Đồ uống",
                "secondary_cta_href": "/combos",
                "desktop_image_url": "/images/banners/hero-tet-2027-desktop.webp",
                "mobile_image_url": "/images/banners/hero-tet-2027-mobile.webp",
            },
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
        ],
        "promo_banners": [
            {
                "id": "tet-sub-1",
                "tone": "amber",
                "title": "Hộp & Giỏ Quà Biếu Tết\nSang Trọng Đón Xuân",
                "subtitle": "Hộp quà Hoàng Gia, giỏ mây 8 món và đặc sản biếu tặng cao cấp.",
                "cta_label": "Chọn quà biếu",
                "cta_href": cat_url,
                "image_url": "/images/banners/promo-tet-gifts.webp",
            },
            {
                "id": "tet-sub-2",
                "tone": "sage",
                "title": "Mâm Cỗ Đoàn Viên\nBánh · Giò · Củ Kiệu",
                "subtitle": "Bánh tét miền Tây, giò lụa Ước Lễ, lạp xưởng Cần Đước và củ kiệu Huế.",
                "cta_label": "Sắm mâm cỗ",
                "cta_href": f"{cat_url}&q=B%C3%A1nh",
                "image_url": "/images/banners/promo-tet-feast.webp",
            },
            {
                "id": "tet-sub-3",
                "tone": "mint",
                "title": "Khay Mứt, Hạt & Trà Sen\nĐón Khách Đầu Năm",
                "subtitle": "Mứt bát vị, mứt gừng Huế, hạt điều rang củi, hạt dưa đỏ và nho khô.",
                "cta_label": "Xem đồ tiếp khách",
                "cta_href": f"{cat_url}&q=M%E1%BB%A9t",
                "image_url": "/images/banners/promo-tet-tea-jam.webp",
            },
        ],
        "section_order": [
            "seasonal",
            "service_strip",
            "tet_showcase",
            "vouchers",
            "expiry_deals",
            "categories",
            "promo_spotlight",
            "promo_banners",
            "highlights",
            "recently_viewed",
            "promotions",
            "shelves",
            "explore_all",
            "brands",
            "branches",
        ],
        "hidden_sections": [],
        "shelf_categories": [
            TET_CATEGORY,
            "Bánh kẹo",
            "Gạo và ngũ cốc đóng gói",
            "Đồ uống",
        ],
    }


def _prioritize_category_and_publish_cms(*, apply: bool) -> dict[str, Any]:
    settings = get_settings()
    ns = resolve_sales_source_profile(settings).source_namespace
    out: dict[str, Any] = {
        "category_prioritized": False,
        "cms_action": "SKIPPED_DRY_RUN" if not apply else "UNCHANGED",
        "cms_version_number": None,
    }
    if not apply:
        return out

    with session_scope(settings) as session:
        admin_row = session.scalar(
            select(AuthUser).where(AuthUser.role == "admin", AuthUser.is_active.is_(True)).order_by(AuthUser.id.asc())
        )
        now = datetime.now(timezone.utc)

        tet_cat = session.scalar(
            select(ProductCategory).where(
                ProductCategory.source_namespace == ns,
                ProductCategory.name == TET_CATEGORY,
            )
        )
        if tet_cat is not None:
            tet_cat.display_order = 1
            tet_cat.is_active = True
            out["category_prioritized"] = True

        existing_versions = list(
            session.scalars(
                select(CommerceSiteContentVersion)
                .where(
                    CommerceSiteContentVersion.source_namespace == ns,
                    CommerceSiteContentVersion.content_key == "homepage",
                )
                .order_by(CommerceSiteContentVersion.version_number.desc())
            ).all()
        )
        current_pub = next((v for v in existing_versions if v.status == "PUBLISHED"), None)
        payload_str = json.dumps(_build_tet_cms_payload(), ensure_ascii=False)

        if current_pub is not None and current_pub.title == TET_CMS_TITLE:
            current_pub.payload_json = payload_str
            out["cms_action"] = "UPDATED_IN_PLACE"
            out["cms_version_number"] = int(current_pub.version_number)
        else:
            max_ver = int(
                session.scalar(
                    select(func.coalesce(func.max(CommerceSiteContentVersion.version_number), 0)).where(
                        CommerceSiteContentVersion.source_namespace == ns,
                        CommerceSiteContentVersion.content_key == "homepage",
                    )
                )
                or 0
            )
            tenant_id = current_pub.tenant_id if current_pub is not None else None
            for v in existing_versions:
                if v.status == "PUBLISHED":
                    v.status = "ARCHIVED"
            new_ver = CommerceSiteContentVersion(
                public_id=f"cmsv_{secrets.token_hex(10)}",
                tenant_id=tenant_id,
                source_namespace=ns,
                content_key="homepage",
                content_type="HOMEPAGE_BLOCKS",
                location_id=None,
                version_number=max_ver + 1,
                status="PUBLISHED",
                title=TET_CMS_TITLE,
                payload_json=payload_str,
                created_by_user_id=admin_row.id if admin_row else None,
                published_by_user_id=admin_row.id if admin_row else None,
                published_at=now,
                created_at=now,
            )
            session.add(new_ver)
            out["cms_action"] = "PUBLISHED_NEW_VERSION"
            out["cms_version_number"] = max_ver + 1

        session.commit()
        invalidate_catalog_cache()
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed 12 Tet 2027 products + CMS homepage v5 (idempotent).")
    parser.add_argument(
        "--manifest",
        default=str(REPO_ROOT / "data" / "commerce" / "expansion_12_tet2027_manifest.json"),
    )
    parser.add_argument(
        "--images-dir",
        default=str(REPO_ROOT / "data" / "commerce" / "tet_2027_12_images"),
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args(argv)

    catalog_res = exp54.run_expansion_nanobanana_54(
        manifest_path=Path(args.manifest),
        images_dir=Path(args.images_dir),
        apply=bool(args.apply),
        evidence_date=date(2026, 12, 29),
        batch_tag="tet2027",
    )
    cms_res = _prioritize_category_and_publish_cms(apply=bool(args.apply)) if catalog_res.get("ok") else {}
    combined = {**catalog_res, "tet_cms": cms_res}
    print(json.dumps(combined, ensure_ascii=False, indent=2))
    return 0 if catalog_res.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
