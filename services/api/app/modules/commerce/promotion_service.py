"""Website Admin Promotions & Sale Campaign Management Service (CRUD, Preview, Conflict Detection, Audit)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import json
import secrets
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import CommerceOrderItem, CommerceProductProfile
from app.modules.commerce.pricing_engine import (
    LoadedCampaign,
    ONLINE_SALE_CHANNELS,
    campaign_ends_at_vn,
    campaign_matches_product,
    compute_single_campaign_discount,
    load_active_sale_campaigns,
    resolve_product_pricing,
    round_vnd,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.marketing.models import (
    MarketingCampaign,
    MarketingCampaignEvent,
    MarketingCampaignLocation,
    MarketingCampaignTarget,
    MarketingCoupon,
)
from app.modules.organization.access import resolve_user_location_scope_from_session
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory
from app.modules.products.pricing import ONLINE_CHANNEL, load_price_book
from app.modules.sales.profiles import resolve_sales_source_profile

VIETNAM_TZ_OFFSET_HOURS = 7


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _today_vn() -> date:
    from datetime import timedelta

    return _now().astimezone(timezone(timedelta(hours=VIETNAM_TZ_OFFSET_HOURS))).date()


def _validate_discount_rules(
    *,
    campaign_type: str,
    discount_value: Decimal,
    start_date: date,
    end_date: date,
    max_discount_amount_vnd: Decimal | None,
    min_order_subtotal_vnd: Decimal,
    max_stack_discount_pct: Decimal,
) -> None:
    if start_date > end_date:
        raise AppServiceError(422, "INVALID_DATE_RANGE", "Ngày kết thúc phải lớn hơn hoặc bằng ngày bắt đầu.")
    if discount_value <= 0:
        raise AppServiceError(422, "INVALID_DISCOUNT_VALUE", "Giá trị giảm giá phải lớn hơn 0.")
    if campaign_type == "PERCENT_DISCOUNT" and discount_value > Decimal("100"):
        raise AppServiceError(422, "DISCOUNT_PERCENT_EXCEEDS_MAX", "Phần trăm giảm giá không được vượt quá 100%.")
    if campaign_type == "FIXED_AMOUNT_DISCOUNT" and discount_value > Decimal("1000000000"):
        raise AppServiceError(422, "DISCOUNT_AMOUNT_TOO_LARGE", "Số tiền giảm vượt giới hạn cho phép.")
    if max_discount_amount_vnd is not None and max_discount_amount_vnd <= 0:
        raise AppServiceError(422, "INVALID_MAX_DISCOUNT", "Mức giảm tối đa phải lớn hơn 0.")
    if min_order_subtotal_vnd < 0:
        raise AppServiceError(422, "INVALID_MIN_SUBTOTAL", "Giá trị đơn tối thiểu không được âm.")
    if max_stack_discount_pct <= 0 or max_stack_discount_pct > Decimal("100"):
        raise AppServiceError(422, "INVALID_STACK_PCT", "Giới hạn cộng dồn phải trong khoảng 1% - 100%.")


def _effective_runtime_state(camp: MarketingCampaign, today_vn: date) -> str:
    if camp.status != "ACTIVE":
        return camp.status
    if today_vn < camp.start_date:
        return "SCHEDULED"
    if today_vn > camp.end_date:
        return "EXPIRED"
    if camp.usage_limit_total is not None and int(camp.redeemed_orders_count) >= int(camp.usage_limit_total):
        return "EXHAUSTED"
    return "RUNNING"


def _resolve_location_ids_for_scope(
    session: Session,
    *,
    ns: str,
    location_scope_mode: str,
    location_public_ids: list[str],
    current_user: AuthUserPublic,
) -> tuple[str, list[OrgLocation]]:
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    if location_scope_mode == "ALL_LOCATIONS":
        if scope.enforced and not scope.has_all_access:
            raise AppServiceError(
                403,
                "BRANCH_SCOPE_REQUIRED",
                "Tài khoản quản lý chi nhánh chỉ được tạo khuyến mãi trong phạm vi chi nhánh được phân quyền.",
            )
        return "ALL_LOCATIONS", []

    if not location_public_ids:
        raise AppServiceError(422, "LOCATIONS_REQUIRED", "Vui lòng chọn ít nhất một chi nhánh áp dụng.")

    locs = list(
        session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id.in_(location_public_ids),
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
            )
        )
    )
    if len(locs) != len(set(location_public_ids)):
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Một hoặc nhiều chi nhánh được chọn không hợp lệ.")
    if scope.enforced and not scope.has_all_access:
        allowed = set(scope.allowed_location_ids)
        for loc in locs:
            if int(loc.id) not in allowed:
                raise AppServiceError(
                    403,
                    "LOCATION_FORBIDDEN",
                    f"Bạn không có quyền áp dụng khuyến mãi tại chi nhánh {loc.location_name}.",
                )
    return "SELECTED_LOCATIONS", locs


def _resolve_targets_for_scope(
    session: Session,
    *,
    ns: str,
    target_scope_mode: str,
    product_refs: list[str],
    category_names: list[str],
) -> tuple[list[Product], list[str]]:
    if target_scope_mode == "ALL_CATALOG":
        return [], []
    if target_scope_mode == "PRODUCT":
        cleaned = [r.strip() for r in product_refs if r.strip()]
        if not cleaned:
            raise AppServiceError(422, "PRODUCTS_REQUIRED", "Vui lòng chọn ít nhất một sản phẩm áp dụng.")
        prods = list(
            session.scalars(
                select(Product).where(
                    Product.source_namespace == ns,
                    or_(Product.public_id.in_(cleaned), Product.external_product_id.in_(cleaned)),
                )
            )
        )
        if not prods:
            raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm áp dụng hợp lệ.")
        return prods, []
    if target_scope_mode == "CATEGORY":
        cleaned = list(dict.fromkeys(c.strip() for c in category_names if c.strip()))
        if not cleaned:
            raise AppServiceError(422, "CATEGORIES_REQUIRED", "Vui lòng chọn ít nhất một danh mục áp dụng.")
        return [], cleaned
    raise AppServiceError(422, "INVALID_TARGET_SCOPE", "Phạm vi mục tiêu khuyến mãi không hợp lệ.")


def _serialize_campaign(
    camp: MarketingCampaign,
    *,
    targets: list[MarketingCampaignTarget],
    locations: list[OrgLocation],
    product_map: dict[int, Product],
    affected_sku_count: int,
    today_vn: date,
) -> dict[str, Any]:
    target_products: list[dict[str, Any]] = []
    target_categories: list[str] = []
    for tg in targets:
        if tg.target_type == "PRODUCT" and tg.product_id is not None:
            p = product_map.get(int(tg.product_id))
            target_products.append(
                {
                    "product_id": p.public_id if p else str(tg.product_id),
                    "sku": p.external_product_id if p else "",
                    "product_name": p.product_name if p else "",
                    "selling_price_vnd": int(p.selling_price or 0) if p else 0,
                    "override_discount_value": float(tg.override_discount_value)
                    if tg.override_discount_value is not None
                    else None,
                }
            )
        elif tg.target_type == "CATEGORY" and tg.category_name:
            target_categories.append(tg.category_name)

    return {
        "campaign_id": camp.public_id,
        "campaign_code": camp.campaign_code,
        "campaign_name": camp.campaign_name,
        "description": camp.description,
        "campaign_type": camp.campaign_type,
        "status": camp.status,
        "runtime_state": _effective_runtime_state(camp, today_vn),
        "start_date": camp.start_date.isoformat(),
        "end_date": camp.end_date.isoformat(),
        "ends_at": campaign_ends_at_vn(camp.end_date).isoformat(),
        "discount_value": float(camp.discount_value),
        "min_order_subtotal_vnd": int(camp.min_order_subtotal_vnd or 0),
        "max_discount_amount_vnd": int(camp.max_discount_amount_vnd)
        if camp.max_discount_amount_vnd is not None
        else None,
        "conflict_policy": camp.conflict_policy,
        "priority_rank": int(camp.priority_rank),
        "max_stack_discount_pct": float(camp.max_stack_discount_pct),
        "usage_limit_total": int(camp.usage_limit_total) if camp.usage_limit_total is not None else None,
        "redeemed_orders_count": int(camp.redeemed_orders_count or 0),
        "per_customer_limit": int(camp.per_customer_limit) if camp.per_customer_limit is not None else None,
        "location_scope_mode": camp.location_scope_mode,
        "locations": [
            {"location_id": loc.public_id, "location_code": loc.location_code, "location_name": loc.location_name}
            for loc in locations
        ],
        "target_scope_mode": camp.target_scope_mode,
        "target_products": target_products,
        "target_categories": target_categories,
        "exposure_channel": camp.exposure_channel,
        "banner_badge_text": camp.banner_badge_text,
        "sale_banner_subtitle": camp.sale_banner_subtitle,
        "is_featured_sale": bool(camp.is_featured_sale),
        "affected_sku_count": affected_sku_count,
        "created_at": camp.created_at.isoformat(),
        "updated_at": camp.updated_at.isoformat(),
    }


def list_admin_promotions(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    q: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    today_vn = _today_vn()

    coupon_camp_subq = (
        select(MarketingCoupon.campaign_id)
        .where(MarketingCoupon.source_namespace == ns)
        .distinct()
    )
    stmt = select(MarketingCampaign).where(
        MarketingCampaign.source_namespace == ns,
        ~MarketingCampaign.id.in_(coupon_camp_subq),
    )
    if status and status != "ALL":
        stmt = stmt.where(MarketingCampaign.status == status)
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                MarketingCampaign.campaign_name.ilike(like),
                MarketingCampaign.campaign_code.ilike(like),
                MarketingCampaign.description.ilike(like),
            )
        )

    all_camps = list(
        session.scalars(
            stmt.order_by(MarketingCampaign.status.asc(), MarketingCampaign.priority_rank.asc(), MarketingCampaign.id.desc())
        ).all()
    )

    camp_ids = [int(c.id) for c in all_camps]
    loc_links: dict[int, list[int]] = {}
    if camp_ids:
        for cl in session.scalars(
            select(MarketingCampaignLocation).where(MarketingCampaignLocation.campaign_id.in_(camp_ids))
        ):
            loc_links.setdefault(int(cl.campaign_id), []).append(int(cl.location_id))

    # Branch scope filter for branch managers
    if scope.enforced and not scope.has_all_access:
        allowed_set = set(scope.allowed_location_ids)
        all_camps = [
            c
            for c in all_camps
            if c.location_scope_mode == "ALL_LOCATIONS"
            or any(lid in allowed_set for lid in loc_links.get(int(c.id), []))
        ]

    total = len(all_camps)
    page_camps = all_camps[(page - 1) * page_size : page * page_size]
    page_ids = [int(c.id) for c in page_camps]

    targets_by_camp: dict[int, list[MarketingCampaignTarget]] = {}
    prod_ids_needed: set[int] = set()
    if page_ids:
        for tg in session.scalars(
            select(MarketingCampaignTarget).where(MarketingCampaignTarget.campaign_id.in_(page_ids))
        ):
            targets_by_camp.setdefault(int(tg.campaign_id), []).append(tg)
            if tg.product_id is not None:
                prod_ids_needed.add(int(tg.product_id))

    loc_ids_needed: set[int] = set()
    for cid in page_ids:
        loc_ids_needed.update(loc_links.get(cid, []))

    loc_map = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.id.in_(loc_ids_needed)))
    } if loc_ids_needed else {}

    prod_map = {
        int(p.id): p
        for p in session.scalars(select(Product).where(Product.id.in_(prod_ids_needed)))
    } if prod_ids_needed else {}

    # Active published catalog counts for accurate affected_sku_count
    pub_rows = list(
        session.execute(
            select(Product.id, ProductCategory.name)
            .join(
                CommerceProductProfile,
                (CommerceProductProfile.product_id == Product.id)
                & (CommerceProductProfile.source_namespace == ns),
            )
            .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
            .where(
                Product.source_namespace == ns,
                Product.status == "ACTIVE",
                CommerceProductProfile.is_published_online.is_(True),
            )
        ).all()
    )
    total_pub = len(pub_rows)
    cat_counts: dict[str, int] = {}
    pub_id_set: set[int] = set()
    for pid, cname in pub_rows:
        pub_id_set.add(int(pid))
        if cname:
            key = str(cname).strip().lower()
            cat_counts[key] = cat_counts.get(key, 0) + 1

    items: list[dict[str, Any]] = []
    for camp in page_camps:
        tgs = targets_by_camp.get(int(camp.id), [])
        locs = [loc_map[lid] for lid in loc_links.get(int(camp.id), []) if lid in loc_map]
        if camp.target_scope_mode == "ALL_CATALOG":
            aff_cnt = total_pub
        elif camp.target_scope_mode == "PRODUCT":
            aff_cnt = sum(1 for tg in tgs if tg.product_id is not None and int(tg.product_id) in pub_id_set)
        else:
            aff_cnt = sum(cat_counts.get((tg.category_name or "").strip().lower(), 0) for tg in tgs)
        items.append(
            _serialize_campaign(
                camp,
                targets=tgs,
                locations=locs,
                product_map=prod_map,
                affected_sku_count=aff_cnt,
                today_vn=today_vn,
            )
        )

    # Summary counts across all scoped campaigns
    running_cnt = sum(1 for c in all_camps if _effective_runtime_state(c, today_vn) == "RUNNING")
    scheduled_cnt = sum(1 for c in all_camps if _effective_runtime_state(c, today_vn) == "SCHEDULED")
    draft_cnt = sum(1 for c in all_camps if c.status == "DRAFT")
    paused_cnt = sum(1 for c in all_camps if c.status == "PAUSED")

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "summary": {
            "total": total,
            "running": running_cnt,
            "scheduled": scheduled_cnt,
            "draft": draft_cnt,
            "paused": paused_cnt,
        },
    }


def preview_admin_promotion(
    session: Session,
    *,
    settings: Settings,
    payload: dict[str, Any],
) -> dict[str, Any]:
    """Dry-run preview before publishing a Sale campaign: old price, discount %, new price & conflicts."""
    ns = resolve_sales_source_profile(settings).source_namespace
    campaign_type = str(payload["campaign_type"])
    discount_value = Decimal(str(payload["discount_value"]))
    start_date = payload["start_date"]
    end_date = payload["end_date"]
    max_disc = (
        Decimal(str(payload["max_discount_amount_vnd"]))
        if payload.get("max_discount_amount_vnd") is not None
        else None
    )
    min_sub = Decimal(str(payload.get("min_order_subtotal_vnd") or 0))
    max_stack = Decimal(str(payload.get("max_stack_discount_pct") or 50))
    conflict_policy = str(payload.get("conflict_policy") or "BEST_DISCOUNT_WINS")
    priority_rank = int(payload.get("priority_rank") or 100)
    target_scope_mode = str(payload.get("target_scope_mode") or "ALL_CATALOG")
    exclude_campaign_pub_id = payload.get("exclude_campaign_id")

    _validate_discount_rules(
        campaign_type=campaign_type,
        discount_value=discount_value,
        start_date=start_date,
        end_date=end_date,
        max_discount_amount_vnd=max_disc,
        min_order_subtotal_vnd=min_sub,
        max_stack_discount_pct=max_stack,
    )

    prods, cats = _resolve_targets_for_scope(
        session,
        ns=ns,
        target_scope_mode=target_scope_mode,
        product_refs=list(payload.get("product_refs") or []),
        category_names=list(payload.get("category_names") or []),
    )

    # Load all currently active overlapping campaigns in date window
    overlapping_rows = list(
        session.scalars(
            select(MarketingCampaign)
            .where(
                MarketingCampaign.source_namespace == ns,
                MarketingCampaign.status == "ACTIVE",
                MarketingCampaign.start_date <= end_date,
                MarketingCampaign.end_date >= start_date,
                MarketingCampaign.campaign_type.in_(("PERCENT_DISCOUNT", "FIXED_AMOUNT_DISCOUNT")),
                MarketingCampaign.exposure_channel.in_(ONLINE_SALE_CHANNELS),
            )
            .order_by(MarketingCampaign.priority_rank.asc(), MarketingCampaign.id.asc())
        ).all()
    )
    if exclude_campaign_pub_id:
        overlapping_rows = [c for c in overlapping_rows if c.public_id != exclude_campaign_pub_id]

    overlap_ids = [int(c.id) for c in overlapping_rows]
    overlap_tgts: dict[int, list[MarketingCampaignTarget]] = {}
    overlap_locs: dict[int, set[int]] = {}
    if overlap_ids:
        for tg in session.scalars(
            select(MarketingCampaignTarget).where(MarketingCampaignTarget.campaign_id.in_(overlap_ids))
        ):
            overlap_tgts.setdefault(int(tg.campaign_id), []).append(tg)
        for cl in session.scalars(
            select(MarketingCampaignLocation).where(MarketingCampaignLocation.campaign_id.in_(overlap_ids))
        ):
            overlap_locs.setdefault(int(cl.campaign_id), set()).add(int(cl.location_id))

    existing_loaded = [
        LoadedCampaign(
            campaign=c,
            allowed_location_ids=frozenset(overlap_locs.get(int(c.id), set())),
            targets=tuple(overlap_tgts.get(int(c.id), ())),
        )
        for c in overlapping_rows
    ]

    # Build virtual candidate campaign for exact simulation
    virt = MarketingCampaign(
        id=999_999_999,
        public_id="camp_preview",
        source_namespace=ns,
        campaign_code=str(payload.get("campaign_code") or "PREVIEW").strip().upper(),
        campaign_name=str(payload.get("campaign_name") or "Xem trước chương trình"),
        campaign_type=campaign_type,
        status="ACTIVE",
        start_date=start_date,
        end_date=end_date,
        discount_value=discount_value,
        min_order_subtotal_vnd=min_sub,
        max_discount_amount_vnd=max_disc,
        conflict_policy=conflict_policy,
        priority_rank=priority_rank,
        max_stack_discount_pct=max_stack,
        target_scope_mode=target_scope_mode,
        location_scope_mode=str(payload.get("location_scope_mode") or "ALL_LOCATIONS"),
        exposure_channel=str(payload.get("exposure_channel") or "ONLINE_STOREFRONT"),
        banner_badge_text=payload.get("banner_badge_text"),
    )
    virt_targets: list[MarketingCampaignTarget] = []
    if target_scope_mode == "PRODUCT":
        for p in prods:
            virt_targets.append(
                MarketingCampaignTarget(
                    public_id=f"mktg_virt_{p.id}",
                    campaign_id=virt.id,
                    target_type="PRODUCT",
                    product_id=p.id,
                )
            )
    elif target_scope_mode == "CATEGORY":
        for idx, c_name in enumerate(cats):
            virt_targets.append(
                MarketingCampaignTarget(
                    public_id=f"mktg_virt_c{idx}",
                    campaign_id=virt.id,
                    target_type="CATEGORY",
                    category_name=c_name,
                )
            )
    virt_loaded = LoadedCampaign(campaign=virt, allowed_location_ids=frozenset(), targets=tuple(virt_targets))

    # Query affected online published products
    prod_stmt = (
        select(Product, ProductCategory.name)
        .join(
            CommerceProductProfile,
            (CommerceProductProfile.product_id == Product.id)
            & (CommerceProductProfile.source_namespace == ns),
        )
        .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
        .where(
            Product.source_namespace == ns,
            Product.status == "ACTIVE",
            CommerceProductProfile.is_published_online.is_(True),
            Product.selling_price.is_not(None),
        )
        .order_by(Product.product_name.asc())
    )
    if target_scope_mode == "PRODUCT":
        prod_stmt = prod_stmt.where(Product.id.in_([p.id for p in prods]))
    elif target_scope_mode == "CATEGORY":
        lower_cats = [c.strip().lower() for c in cats]
        prod_stmt = prod_stmt.where(func.lower(ProductCategory.name).in_(lower_cats))

    rows = list(session.execute(prod_stmt).all())

    sample_items: list[dict[str, Any]] = []
    conflicting_codes: dict[str, dict[str, Any]] = {}
    warnings_vi: list[str] = []
    zero_price_count = 0
    conflict_item_count = 0

    price_book = load_price_book(session, source_namespace=ns, product_ids=[int(prod.id) for prod, _cat in rows])
    for prod, cat_name in rows:
        orig_dec = round_vnd(price_book.resolve(prod, channel=ONLINE_CHANNEL).amount or Decimal("0"))
        if orig_dec <= 0:
            continue
        disc_only, sale_only = compute_single_campaign_discount(original_price_vnd=orig_dec, campaign=virt)
        before_res = resolve_product_pricing(
            product_id=int(prod.id),
            category_name=cat_name,
            original_price_vnd=orig_dec,
            active_campaigns=existing_loaded,
        )
        after_res = resolve_product_pricing(
            product_id=int(prod.id),
            category_name=cat_name,
            original_price_vnd=orig_dec,
            active_campaigns=[*existing_loaded, virt_loaded],
        )

        conflict_status = "NO_CONFLICT"
        if before_res.is_discounted:
            conflict_item_count += 1
            if virt.id in after_res.applied_campaign_ids and len(after_res.applied_campaign_ids) > 1:
                conflict_status = "STACKED"
            elif virt.id in after_res.applied_campaign_ids:
                conflict_status = "OVERRIDES_EXISTING"
            else:
                conflict_status = "BLOCKED_BY_HIGHER_PRIORITY"
            if before_res.applied_campaign_code:
                entry = conflicting_codes.setdefault(
                    before_res.applied_campaign_code,
                    {
                        "campaign_code": before_res.applied_campaign_code,
                        "campaign_name": before_res.active_promo_label or before_res.applied_campaign_code,
                        "overlapping_sku_count": 0,
                    },
                )
                entry["overlapping_sku_count"] += 1

        if after_res.sale_price_vnd == 0:
            zero_price_count += 1

        if len(sample_items) < 25:
            sample_items.append(
                {
                    "product_id": prod.public_id,
                    "sku": prod.external_product_id,
                    "product_name": prod.product_name,
                    "category": cat_name,
                    "original_price_vnd": int(orig_dec),
                    "campaign_discount_vnd": int(disc_only),
                    "campaign_sale_price_vnd": int(sale_only),
                    "effective_discount_vnd": after_res.discount_amount_vnd,
                    "effective_discount_pct": float(after_res.discount_percent),
                    "effective_sale_price_vnd": after_res.sale_price_vnd,
                    "existing_campaign_code": before_res.applied_campaign_code,
                    "existing_sale_price_vnd": before_res.sale_price_vnd if before_res.is_discounted else None,
                    "conflict_status": conflict_status,
                }
            )

    if not rows:
        warnings_vi.append("Không có sản phẩm đang bán trực tuyến nào khớp phạm vi chương trình này.")
    if campaign_type == "PERCENT_DISCOUNT" and discount_value >= Decimal("50"):
        warnings_vi.append(f"Mức giảm {discount_value}% khá cao (>= 50%); hãy kiểm tra kỹ biên lợi nhuận trước khi bật.")
    if zero_price_count > 0:
        warnings_vi.append(f"Có {zero_price_count} sản phẩm có giá sau giảm về 0 ₫. Hãy kiểm tra lại mức giảm cố định hoặc phần trăm.")
    if conflict_item_count > 0:
        warnings_vi.append(
            f"Phát hiện {conflict_item_count} sản phẩm đang trùng lịch với chương trình khác. Hệ thống áp dụng quy tắc '{conflict_policy}' và không cộng dồn trái phép."
        )

    return {
        "affected_sku_count": len(rows),
        "conflict_sku_count": conflict_item_count,
        "zero_price_sku_count": zero_price_count,
        "conflicting_campaigns": list(conflicting_codes.values()),
        "warnings_vi": warnings_vi,
        "sample_items": sample_items,
    }


def create_admin_promotion(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: dict[str, Any],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    code = str(payload["campaign_code"]).strip().upper()
    existing_code = session.scalar(
        select(MarketingCampaign.id).where(
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.campaign_code == code,
        )
    )
    if existing_code is not None:
        raise AppServiceError(409, "CAMPAIGN_CODE_EXISTS", f"Mã chương trình '{code}' đã tồn tại.")

    campaign_type = str(payload["campaign_type"])
    discount_value = Decimal(str(payload["discount_value"]))
    start_date = payload["start_date"]
    end_date = payload["end_date"]
    max_disc = (
        Decimal(str(payload["max_discount_amount_vnd"]))
        if payload.get("max_discount_amount_vnd") is not None
        else None
    )
    min_sub = Decimal(str(payload.get("min_order_subtotal_vnd") or 0))
    max_stack = Decimal(str(payload.get("max_stack_discount_pct") or 50))

    _validate_discount_rules(
        campaign_type=campaign_type,
        discount_value=discount_value,
        start_date=start_date,
        end_date=end_date,
        max_discount_amount_vnd=max_disc,
        min_order_subtotal_vnd=min_sub,
        max_stack_discount_pct=max_stack,
    )

    loc_mode, locs = _resolve_location_ids_for_scope(
        session,
        ns=ns,
        location_scope_mode=str(payload.get("location_scope_mode") or "ALL_LOCATIONS"),
        location_public_ids=list(payload.get("location_ids") or []),
        current_user=current_user,
    )
    tgt_mode = str(payload.get("target_scope_mode") or "ALL_CATALOG")
    prods, cats = _resolve_targets_for_scope(
        session,
        ns=ns,
        target_scope_mode=tgt_mode,
        product_refs=list(payload.get("product_refs") or []),
        category_names=list(payload.get("category_names") or []),
    )

    now = _now()
    init_status = str(payload.get("status") or "DRAFT")
    if init_status not in ("DRAFT", "ACTIVE", "PAUSED"):
        raise AppServiceError(422, "INVALID_STATUS", "Trạng thái khởi tạo chỉ được là DRAFT, ACTIVE hoặc PAUSED.")

    camp = MarketingCampaign(
        public_id=f"camp_{secrets.token_hex(8)}",
        source_namespace=ns,
        campaign_code=code,
        campaign_name=str(payload["campaign_name"]).strip(),
        description=(str(payload.get("description") or "").strip() or None),
        campaign_type=campaign_type,
        status=init_status,
        start_date=start_date,
        end_date=end_date,
        currency="VND",
        discount_value=discount_value,
        min_order_subtotal_vnd=min_sub,
        max_discount_amount_vnd=max_disc,
        conflict_policy=str(payload.get("conflict_policy") or "BEST_DISCOUNT_WINS"),
        priority_rank=int(payload.get("priority_rank") or 100),
        max_stack_discount_pct=max_stack,
        usage_limit_total=payload.get("usage_limit_total"),
        per_customer_limit=payload.get("per_customer_limit"),
        location_scope_mode=loc_mode,
        target_scope_mode=tgt_mode,
        exposure_channel=str(payload.get("exposure_channel") or "ONLINE_STOREFRONT"),
        banner_badge_text=(str(payload.get("banner_badge_text") or "").strip() or None),
        sale_banner_subtitle=(str(payload.get("sale_banner_subtitle") or "").strip() or None),
        is_featured_sale=bool(payload.get("is_featured_sale", False)),
        data_classification=settings.sales_default_classification,
        created_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(camp)
    session.flush()

    created_targets: list[MarketingCampaignTarget] = []
    for p in prods:
        tg = MarketingCampaignTarget(
            public_id=f"mktg_{secrets.token_hex(8)}",
            campaign_id=camp.id,
            target_type="PRODUCT",
            product_id=p.id,
            created_at=now,
        )
        session.add(tg)
        created_targets.append(tg)
    for c_name in cats:
        tg = MarketingCampaignTarget(
            public_id=f"mktg_{secrets.token_hex(8)}",
            campaign_id=camp.id,
            target_type="CATEGORY",
            category_name=c_name,
            created_at=now,
        )
        session.add(tg)
        created_targets.append(tg)
    for loc in locs:
        session.add(MarketingCampaignLocation(campaign_id=camp.id, location_id=loc.id, created_at=now))

    session.add(
        MarketingCampaignEvent(
            public_id=f"mkev_{secrets.token_hex(8)}",
            source_namespace=ns,
            campaign_id=camp.id,
            event_type="CREATED",
            summary_vi=str(payload.get("reason") or f"Tạo chương trình {code} ({camp.campaign_name})")[:480],
            actor_user_id=current_user.id,
            details_json=json.dumps(
                {
                    "campaign_code": code,
                    "discount_value": float(discount_value),
                    "campaign_type": campaign_type,
                    "target_scope_mode": tgt_mode,
                    "status": init_status,
                },
                ensure_ascii=False,
            ),
            created_at=now,
        )
    )
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="COMMERCE_PROMOTION_CREATED",
        summary_vi=f"Tạo chương trình khuyến mãi {code} ({camp.campaign_name}).",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="MARKETING_CAMPAIGN",
        target_id=camp.public_id,
        outcome="SUCCEEDED",
        details={
            "campaign_code": code,
            "campaign_name": camp.campaign_name,
            "campaign_type": campaign_type,
            "discount_value": float(discount_value),
            "status": init_status,
        },
    )
    session.commit()
    invalidate_catalog_cache(ns)
    return _serialize_campaign(
        camp,
        targets=created_targets,
        locations=locs,
        product_map={int(p.id): p for p in prods},
        affected_sku_count=len(prods) if tgt_mode == "PRODUCT" else 0,
        today_vn=_today_vn(),
    )


def update_admin_promotion(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    campaign_public_id: str,
    payload: dict[str, Any],
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    camp = session.scalar(
        select(MarketingCampaign).where(
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.public_id == campaign_public_id,
        )
    )
    if camp is None:
        raise AppServiceError(404, "CAMPAIGN_NOT_FOUND", "Không tìm thấy chương trình khuyến mãi.")

    before_snap = {
        "campaign_name": camp.campaign_name,
        "discount_value": float(camp.discount_value),
        "start_date": camp.start_date.isoformat(),
        "end_date": camp.end_date.isoformat(),
        "status": camp.status,
    }

    campaign_type = str(payload.get("campaign_type") or camp.campaign_type)
    discount_value = Decimal(str(payload["discount_value"])) if "discount_value" in payload and payload["discount_value"] is not None else Decimal(str(camp.discount_value))
    start_date = payload.get("start_date") or camp.start_date
    end_date = payload.get("end_date") or camp.end_date
    max_disc = (
        Decimal(str(payload["max_discount_amount_vnd"]))
        if payload.get("max_discount_amount_vnd") is not None
        else (None if "max_discount_amount_vnd" in payload else camp.max_discount_amount_vnd)
    )
    min_sub = (
        Decimal(str(payload["min_order_subtotal_vnd"]))
        if payload.get("min_order_subtotal_vnd") is not None
        else Decimal(str(camp.min_order_subtotal_vnd or 0))
    )
    max_stack = (
        Decimal(str(payload["max_stack_discount_pct"]))
        if payload.get("max_stack_discount_pct") is not None
        else Decimal(str(camp.max_stack_discount_pct or 50))
    )

    _validate_discount_rules(
        campaign_type=campaign_type,
        discount_value=discount_value,
        start_date=start_date,
        end_date=end_date,
        max_discount_amount_vnd=max_disc,
        min_order_subtotal_vnd=min_sub,
        max_stack_discount_pct=max_stack,
    )

    now = _now()
    if payload.get("campaign_name"):
        camp.campaign_name = str(payload["campaign_name"]).strip()
    if "description" in payload:
        camp.description = (str(payload.get("description") or "").strip() or None)
    camp.campaign_type = campaign_type
    camp.discount_value = discount_value
    camp.start_date = start_date
    camp.end_date = end_date
    camp.max_discount_amount_vnd = max_disc
    camp.min_order_subtotal_vnd = min_sub
    camp.max_stack_discount_pct = max_stack
    if payload.get("conflict_policy"):
        camp.conflict_policy = str(payload["conflict_policy"])
    if payload.get("priority_rank") is not None:
        camp.priority_rank = int(payload["priority_rank"])
    if "usage_limit_total" in payload:
        camp.usage_limit_total = payload["usage_limit_total"]
    if "per_customer_limit" in payload:
        camp.per_customer_limit = payload["per_customer_limit"]
    if payload.get("exposure_channel"):
        camp.exposure_channel = str(payload["exposure_channel"])
    if "banner_badge_text" in payload:
        camp.banner_badge_text = (str(payload.get("banner_badge_text") or "").strip() or None)
    if "sale_banner_subtitle" in payload:
        camp.sale_banner_subtitle = (str(payload.get("sale_banner_subtitle") or "").strip() or None)
    if "is_featured_sale" in payload and payload["is_featured_sale"] is not None:
        camp.is_featured_sale = bool(payload["is_featured_sale"])

    if "location_scope_mode" in payload or "location_ids" in payload:
        loc_mode, locs = _resolve_location_ids_for_scope(
            session,
            ns=ns,
            location_scope_mode=str(payload.get("location_scope_mode") or camp.location_scope_mode),
            location_public_ids=list(payload.get("location_ids") or []),
            current_user=current_user,
        )
        camp.location_scope_mode = loc_mode
        session.execute(delete(MarketingCampaignLocation).where(MarketingCampaignLocation.campaign_id == camp.id))
        for loc in locs:
            session.add(MarketingCampaignLocation(campaign_id=camp.id, location_id=loc.id, created_at=now))

    if "target_scope_mode" in payload or "product_refs" in payload or "category_names" in payload:
        tgt_mode = str(payload.get("target_scope_mode") or camp.target_scope_mode)
        prods, cats = _resolve_targets_for_scope(
            session,
            ns=ns,
            target_scope_mode=tgt_mode,
            product_refs=list(payload.get("product_refs") or []),
            category_names=list(payload.get("category_names") or []),
        )
        camp.target_scope_mode = tgt_mode
        session.execute(delete(MarketingCampaignTarget).where(MarketingCampaignTarget.campaign_id == camp.id))
        for p in prods:
            session.add(
                MarketingCampaignTarget(
                    public_id=f"mktg_{secrets.token_hex(8)}",
                    campaign_id=camp.id,
                    target_type="PRODUCT",
                    product_id=p.id,
                    created_at=now,
                )
            )
        for c_name in cats:
            session.add(
                MarketingCampaignTarget(
                    public_id=f"mktg_{secrets.token_hex(8)}",
                    campaign_id=camp.id,
                    target_type="CATEGORY",
                    category_name=c_name,
                    created_at=now,
                )
            )

    camp.updated_at = now
    after_snap = {
        "campaign_name": camp.campaign_name,
        "discount_value": float(camp.discount_value),
        "start_date": camp.start_date.isoformat(),
        "end_date": camp.end_date.isoformat(),
        "status": camp.status,
    }
    session.add(
        MarketingCampaignEvent(
            public_id=f"mkev_{secrets.token_hex(8)}",
            source_namespace=ns,
            campaign_id=camp.id,
            event_type="UPDATED",
            summary_vi=str(payload.get("reason") or f"Cập nhật chương trình {camp.campaign_code}")[:480],
            actor_user_id=current_user.id,
            details_json=json.dumps({"before": before_snap, "after": after_snap}, ensure_ascii=False),
            created_at=now,
        )
    )
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="COMMERCE_PROMOTION_UPDATED",
        summary_vi=f"Cập nhật chương trình khuyến mãi {camp.campaign_code}.",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="MARKETING_CAMPAIGN",
        target_id=camp.public_id,
        outcome="SUCCEEDED",
        details={"before": before_snap, "after": after_snap},
    )
    session.commit()
    invalidate_catalog_cache(ns)

    tgs = list(session.scalars(select(MarketingCampaignTarget).where(MarketingCampaignTarget.campaign_id == camp.id)))
    loc_ids = [int(cl.location_id) for cl in session.scalars(select(MarketingCampaignLocation).where(MarketingCampaignLocation.campaign_id == camp.id))]
    locs = list(session.scalars(select(OrgLocation).where(OrgLocation.id.in_(loc_ids)))) if loc_ids else []
    pids = [int(t.product_id) for t in tgs if t.product_id is not None]
    pmap = {int(p.id): p for p in session.scalars(select(Product).where(Product.id.in_(pids)))} if pids else {}
    return _serialize_campaign(camp, targets=tgs, locations=locs, product_map=pmap, affected_sku_count=len(pids), today_vn=_today_vn())


def transition_admin_promotion_status(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    campaign_public_id: str,
    target_status: str,
    reason: str | None = None,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    camp = session.scalar(
        select(MarketingCampaign).where(
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.public_id == campaign_public_id,
        )
    )
    if camp is None:
        raise AppServiceError(404, "CAMPAIGN_NOT_FOUND", "Không tìm thấy chương trình khuyến mãi.")
    if target_status not in ("DRAFT", "ACTIVE", "PAUSED", "ENDED", "CANCELLED"):
        raise AppServiceError(422, "INVALID_STATUS", "Trạng thái chương trình không hợp lệ.")

    now = _now()
    prev_status = camp.status
    camp.status = target_status
    camp.updated_at = now

    session.add(
        MarketingCampaignEvent(
            public_id=f"mkev_{secrets.token_hex(8)}",
            source_namespace=ns,
            campaign_id=camp.id,
            event_type="STATUS_CHANGED",
            summary_vi=(reason or f"Chuyển trạng thái từ {prev_status} sang {target_status}").strip()[:480],
            actor_user_id=current_user.id,
            details_json=json.dumps({"from": prev_status, "to": target_status}, ensure_ascii=False),
            created_at=now,
        )
    )
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="COMMERCE_PROMOTION_STATUS_CHANGED",
        summary_vi=f"Chuyển trạng thái chương trình {camp.campaign_code}: {prev_status} -> {target_status}.",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="MARKETING_CAMPAIGN",
        target_id=camp.public_id,
        outcome="SUCCEEDED",
        details={"campaign_code": camp.campaign_code, "from": prev_status, "to": target_status, "reason": reason},
    )
    session.commit()
    invalidate_catalog_cache(ns)
    return {
        "campaign_id": camp.public_id,
        "campaign_code": camp.campaign_code,
        "status": camp.status,
        "runtime_state": _effective_runtime_state(camp, _today_vn()),
    }


def delete_admin_promotion(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    campaign_public_id: str,
    reason: str | None = None,
) -> dict[str, Any]:
    """Hard delete only if zero order history; otherwise safely CANCELLED to preserve order snapshots."""
    ns = resolve_sales_source_profile(settings).source_namespace
    camp = session.scalar(
        select(MarketingCampaign).where(
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.public_id == campaign_public_id,
        )
    )
    if camp is None:
        raise AppServiceError(404, "CAMPAIGN_NOT_FOUND", "Không tìm thấy chương trình khuyến mãi.")

    used_in_items = int(
        session.scalar(
            select(func.count(CommerceOrderItem.id)).where(CommerceOrderItem.applied_campaign_id == camp.id)
        )
        or 0
    )
    has_history = int(camp.redeemed_orders_count or 0) > 0 or used_in_items > 0
    now = _now()
    if has_history:
        prev = camp.status
        camp.status = "CANCELLED"
        camp.updated_at = now
        session.add(
            MarketingCampaignEvent(
                public_id=f"mkev_{secrets.token_hex(8)}",
                source_namespace=ns,
                campaign_id=camp.id,
                event_type="STATUS_CHANGED",
                summary_vi=(reason or "Chương trình đã có đơn hàng sử dụng nên chuyển sang Đã hủy để bảo toàn lịch sử.")[:480],
                actor_user_id=current_user.id,
                details_json=json.dumps({"from": prev, "to": "CANCELLED", "used_in_items": used_in_items}, ensure_ascii=False),
                created_at=now,
            )
        )
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="COMMERCE_PROMOTION_ARCHIVED",
            summary_vi=f"Lưu trữ chương trình {camp.campaign_code} (đã có đơn áp dụng) thay vì xóa cứng.",
            severity="WARNING",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            target_type="MARKETING_CAMPAIGN",
            target_id=camp.public_id,
            outcome="SUCCEEDED",
            details={"campaign_code": camp.campaign_code, "used_in_items": used_in_items},
        )
        session.commit()
        invalidate_catalog_cache(ns)
        return {
            "campaign_id": camp.public_id,
            "action_taken": "CANCELLED_PRESERVED_HISTORY",
            "message_vi": "Chương trình đã có đơn hàng áp dụng nên được chuyển sang trạng thái Đã hủy để bảo toàn lịch sử giá.",
        }

    code = camp.campaign_code
    pub = camp.public_id
    session.delete(camp)
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="COMMERCE_PROMOTION_DELETED",
        summary_vi=f"Xóa chương trình khuyến mãi chưa sử dụng {code}.",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="MARKETING_CAMPAIGN",
        target_id=pub,
        outcome="SUCCEEDED",
        details={"campaign_code": code, "reason": reason},
    )
    session.commit()
    invalidate_catalog_cache(ns)
    return {
        "campaign_id": pub,
        "action_taken": "DELETED",
        "message_vi": f"Đã xóa vĩnh viễn chương trình '{code}' (chưa phát sinh đơn hàng).",
    }
