"""Idempotent local Sale campaign seeder so Storefront /sale and Homepage Flash Sale showcase real active discounts."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
import os
import sys

from sqlalchemy import select

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.core.config import get_settings
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.service import build_auth_user_public
from app.modules.commerce.promotion_service import create_admin_promotion
from app.modules.marketing.models import MarketingCampaign
from app.modules.sales.profiles import resolve_sales_source_profile


def main() -> None:
    settings = get_settings()
    ns = resolve_sales_source_profile(settings).source_namespace
    today = date.today()

    campaigns_to_seed = [
        {
            "campaign_code": "SALE-GAO-10",
            "campaign_name": "Siêu Ưu Đãi Gạo & Ngũ Cốc -10%",
            "description": "Giảm trực tiếp 10% toàn bộ các dòng gạo thơm ST25, A An, Neptune, Hạt Ngọc Trời chính hãng.",
            "campaign_type": "PERCENT_DISCOUNT",
            "status": "ACTIVE",
            "start_date": today,
            "end_date": today + timedelta(days=14),
            "discount_value": Decimal("10"),
            "priority_rank": 10,
            "conflict_policy": "BEST_DISCOUNT_WINS",
            "location_scope_mode": "ALL_LOCATIONS",
            "target_scope_mode": "CATEGORY",
            "category_names": ["Gạo và ngũ cốc đóng gói"],
            "exposure_channel": "ONLINE_STOREFRONT",
            "banner_badge_text": "Gạo -10%",
            "sale_banner_subtitle": "Ưu đãi 10% cho mọi túi gạo thơm & ngũ cốc thiết yếu tại cả 5 cơ sở Hà Nội.",
            "is_featured_sale": True,
        },
        {
            "campaign_code": "SALE-SUA-12",
            "campaign_name": "Tuần Lễ Sữa & Dinh Dưỡng -12%",
            "description": "Ưu đãi 12% các dòng sữa tươi Vinamilk, TH True Milk, sữa hạt 137 Degrees & sữa chua uống.",
            "campaign_type": "PERCENT_DISCOUNT",
            "status": "ACTIVE",
            "start_date": today,
            "end_date": today + timedelta(days=10),
            "discount_value": Decimal("12"),
            "priority_rank": 20,
            "conflict_policy": "BEST_DISCOUNT_WINS",
            "location_scope_mode": "ALL_LOCATIONS",
            "target_scope_mode": "CATEGORY",
            "category_names": ["Sữa và sản phẩm sữa", "Sữa chua và bánh tươi"],
            "exposure_channel": "ONLINE_STOREFRONT",
            "banner_badge_text": "Sữa Tươi -12%",
            "sale_banner_subtitle": "Tiết kiệm 12% cho sữa tươi, sữa hạt và sữa chua mát lành mỗi ngày.",
            "is_featured_sale": True,
        },
        {
            "campaign_code": "SALE-TIEC-15",
            "campaign_name": "Ưu Đãi Cuối Tuần Bánh Kẹo & Đồ Uống -15%",
            "description": "Giảm sốc 15% nhóm bánh quy Cosy, Oreo, nước giải khát Coca-Cola, Fanta, trà xanh đóng chai.",
            "campaign_type": "PERCENT_DISCOUNT",
            "status": "ACTIVE",
            "start_date": today,
            "end_date": today + timedelta(days=3),
            "discount_value": Decimal("15"),
            "priority_rank": 30,
            "conflict_policy": "BEST_DISCOUNT_WINS",
            "location_scope_mode": "ALL_LOCATIONS",
            "target_scope_mode": "CATEGORY",
            "category_names": ["Bánh kẹo", "Đồ uống"],
            "exposure_channel": "ONLINE_STOREFRONT",
            "banner_badge_text": "Cuối Tuần -15%",
            "sale_banner_subtitle": "Sắp kết thúc! Giảm 15% bánh kẹo & đồ uống giải khát chính hãng.",
            "is_featured_sale": True,
        },
    ]

    with session_scope(settings) as session:
        admin_row = session.scalar(
            select(AuthUser).where(AuthUser.is_active.is_(True)).order_by(AuthUser.id.asc())
        )
        if admin_row is None:
            raise RuntimeError("No active AuthUser found to attribute Sale seed")
        actor = build_auth_user_public(session, admin_row)

        created_cnt = 0
        skipped_cnt = 0
        for cfg in campaigns_to_seed:
            exists = session.scalar(
                select(MarketingCampaign.id).where(
                    MarketingCampaign.source_namespace == ns,
                    MarketingCampaign.campaign_code == cfg["campaign_code"],
                )
            )
            if exists is not None:
                skipped_cnt += 1
                continue
            create_admin_promotion(session, settings=settings, current_user=actor, payload=cfg)
            created_cnt += 1
        print(f"SEED_SALE_OK namespace={ns} created={created_cnt} skipped={skipped_cnt}")


if __name__ == "__main__":
    main()
