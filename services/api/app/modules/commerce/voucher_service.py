"""Storefront Voucher Wallet & Admin Voucher Issuance service.

Security & Business Guarantees:
1. Public/customer storefront payloads STRICTLY NEVER expose remaining/total/claimed/redeemed quantities.
2. Exact timestamp windows (starts_at <= now < ends_at) govern visibility & usability to the second:
   - Expired (now >= ends_at) or not-yet-started (now < starts_at) or paused vouchers disappear from the storefront shelf.
   - Exhausted vouchers still inside their valid time window remain visible with `claim_state = 'EXHAUSTED'` and `is_exhausted = True`
     (except for customers who already saved/redeemed them, who keep seeing 'SAVED' / 'USED').
3. Claiming & checkout redemption execute atomically under PostgreSQL `SELECT ... FOR UPDATE` locks
   in strict lock order (StockBalance -> MarketingCoupon -> MarketingCampaign -> StorefrontCustomerVoucher) to eliminate AB-BA deadlocks.
4. Cancelling or expiring an unpaid order automatically restores the customer's voucher back to 'SAVED' if still within `ends_at`.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import re
import secrets
from typing import Any

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import AppServiceError
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.customer_auth import CustomerPrincipal
from app.modules.commerce.models import CommerceOrder, StorefrontCustomerVoucher
from app.modules.commerce.schemas import (
    AdminVoucherCreateRequest,
    AdminVoucherStatusRequest,
    AdminVoucherUpdateRequest,
    CustomerVoucherWalletResponse,
    PublicVoucherClaimBatchItem,
    PublicVoucherClaimBatchResponse,
    PublicVoucherClaimResponse,
    PublicVoucherItem,
    PublicVoucherWalletResponse,
    VoucherClaimState,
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
from app.modules.products.models import Product
from app.modules.sales.profiles import resolve_sales_source_profile

VIETNAM_TZ = timezone(timedelta(hours=7))
_ONLINE_CHANNELS = ("ONLINE_STOREFRONT", "OMNICHANNEL")
_SUPPORTED_VOUCHER_TYPES = ("PERCENT_DISCOUNT", "FIXED_AMOUNT_DISCOUNT", "THRESHOLD_ORDER_DISCOUNT")
_COUPON_CODE_RE = re.compile(r"^[A-Z0-9][A-Z0-9_-]{2,47}$")
_CUSTOM_MEDIA_RE = re.compile(r"^/api/(?:v1/)?storefront/cms-media/([0-9a-f]{24}\.webp)$")

VOUCHER_ICON_PRESETS: tuple[dict[str, str], ...] = (
    {
        "key": "emerald-percent",
        "label_vi": "Giảm %",
        "subtitle_vi": "Giảm theo % giá trị sản phẩm",
        "url": "/images/voucher-icons/emerald-percent.webp",
    },
    {
        "key": "gold-cash",
        "label_vi": "Tiền mặt",
        "subtitle_vi": "Giảm tiền mặt trực tiếp",
        "url": "/images/voucher-icons/gold-cash.webp",
    },
    {
        "key": "flash-lightning",
        "label_vi": "Giờ vàng",
        "subtitle_vi": "Ưu đãi khung giờ giới hạn",
        "url": "/images/voucher-icons/flash-lightning.webp",
    },
    {
        "key": "fresh-basket",
        "label_vi": "Thực phẩm",
        "subtitle_vi": "Ưu đãi đơn bách hóa",
        "url": "/images/voucher-icons/fresh-basket.webp",
    },
    {
        "key": "vip-crown",
        "label_vi": "Đặc quyền",
        "subtitle_vi": "Ưu đãi khách thân thiết",
        "url": "/images/voucher-icons/vip-crown.webp",
    },
    {
        "key": "freeship-truck",
        "label_vi": "Giao hàng",
        "subtitle_vi": "Ưu đãi đơn giao hàng",
        "url": "/images/voucher-icons/freeship-truck.webp",
    },
)

VOUCHER_ICON_URL_BY_KEY: dict[str, str] = {item["key"]: item["url"] for item in VOUCHER_ICON_PRESETS}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=VIETNAM_TZ).astimezone(timezone.utc)
    return dt.astimezone(timezone.utc)


def _round_vnd(value: Decimal) -> Decimal:
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _format_vnd(amount: int) -> str:
    return f"{amount:,}".replace(",", ".")


def _format_discount_badge(campaign_type: str, discount_value: Decimal) -> str:
    if campaign_type == "PERCENT_DISCOUNT":
        pct = discount_value.normalize()
        pct_str = f"{int(pct)}" if pct == int(pct) else f"{pct:f}".rstrip("0").rstrip(".")
        return f"-{pct_str}%"
    val = int(_round_vnd(discount_value))
    if val >= 1_000_000 and val % 1_000_000 == 0:
        return f"-{val // 1_000_000}Tr"
    if val >= 1_000 and val % 1_000 == 0:
        return f"-{val // 1_000}K"
    return f"-{_format_vnd(val)}₫"


def resolve_voucher_icon_url(
    icon_key: str | None,
    custom_icon_url: str | None,
    *,
    for_storefront: bool = True,
) -> str:
    key = (icon_key or "emerald-percent").strip()
    if key == "custom" and custom_icon_url:
        m = _CUSTOM_MEDIA_RE.match(custom_icon_url.strip())
        if m:
            asset = m.group(1)
            return f"/api/storefront/cms-media/{asset}" if for_storefront else f"/api/v1/storefront/cms-media/{asset}"
    return VOUCHER_ICON_URL_BY_KEY.get(key, VOUCHER_ICON_URL_BY_KEY["emerald-percent"])


def _normalize_and_validate_icon(icon_key: str, custom_icon_url: str | None) -> tuple[str, str | None]:
    key = (icon_key or "emerald-percent").strip()
    if key == "custom":
        raw = (custom_icon_url or "").strip()
        m = _CUSTOM_MEDIA_RE.match(raw)
        if not m:
            raise AppServiceError(
                422,
                "INVALID_VOUCHER_ICON_URL",
                "Đường dẫn ảnh biểu tượng không hợp lệ. Vui lòng tải ảnh lên lại.",
            )
        return "custom", f"/api/v1/storefront/cms-media/{m.group(1)}"
    if key not in VOUCHER_ICON_URL_BY_KEY:
        raise AppServiceError(422, "INVALID_VOUCHER_ICON_KEY", "Biểu tượng voucher không hợp lệ.")
    return key, None


def resolve_coupon_window(cp: MarketingCoupon, camp: MarketingCampaign) -> tuple[datetime, datetime]:
    """Return exact timezone-aware (starts_at_utc, ends_at_utc) with Vietnam TZ fallback for legacy rows."""
    if cp.starts_at is not None:
        st = _as_utc(cp.starts_at)
    else:
        st = datetime(
            camp.start_date.year,
            camp.start_date.month,
            camp.start_date.day,
            0,
            0,
            0,
            tzinfo=VIETNAM_TZ,
        ).astimezone(timezone.utc)
    if cp.ends_at is not None:
        en = _as_utc(cp.ends_at)
    else:
        en = datetime(
            camp.end_date.year,
            camp.end_date.month,
            camp.end_date.day,
            23,
            59,
            59,
            tzinfo=VIETNAM_TZ,
        ).astimezone(timezone.utc)
    return st, en


def is_coupon_exhausted(cp: MarketingCoupon, camp: MarketingCampaign) -> bool:
    """Return True when total issued claim slots OR total redemption limits have been reached."""
    if cp.total_claim_limit is not None and int(cp.claimed_count or 0) >= int(cp.total_claim_limit):
        return True
    if cp.max_redemptions is not None and int(cp.redeemed_count or 0) >= int(cp.max_redemptions):
        return True
    if camp.usage_limit_total is not None and int(camp.redeemed_orders_count or 0) >= int(camp.usage_limit_total):
        return True
    return False


def compute_voucher_discount_vnd(
    *,
    campaign_type: str,
    discount_value: Decimal,
    subtotal_vnd: Decimal,
    max_discount_amount_vnd: Decimal | None,
) -> Decimal:
    if subtotal_vnd <= 0:
        return Decimal("0")
    if campaign_type == "PERCENT_DISCOUNT":
        raw = _round_vnd(subtotal_vnd * discount_value / Decimal("100"))
    elif campaign_type in ("FIXED_AMOUNT_DISCOUNT", "THRESHOLD_ORDER_DISCOUNT"):
        raw = _round_vnd(discount_value)
    else:
        return Decimal("0")
    if max_discount_amount_vnd is not None:
        raw = min(raw, _round_vnd(max_discount_amount_vnd))
    return max(Decimal("0"), min(raw, subtotal_vnd))


def _load_campaign_targets_bulk(
    session: Session,
    campaign_ids: list[int],
) -> tuple[dict[int, list[MarketingCampaignTarget]], dict[int, Product]]:
    if not campaign_ids:
        return {}, {}
    targets_by_camp: dict[int, list[MarketingCampaignTarget]] = {}
    prod_ids: set[int] = set()
    for tg in session.scalars(
        select(MarketingCampaignTarget)
        .where(MarketingCampaignTarget.campaign_id.in_(campaign_ids))
        .order_by(MarketingCampaignTarget.id.asc())
    ):
        targets_by_camp.setdefault(int(tg.campaign_id), []).append(tg)
        if tg.product_id is not None:
            prod_ids.add(int(tg.product_id))
    prod_map = (
        {int(p.id): p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids)))}
        if prod_ids
        else {}
    )
    return targets_by_camp, prod_map


def _extract_public_target_meta(
    camp: MarketingCampaign,
    targets: list[MarketingCampaignTarget],
    prod_map: dict[int, Product],
) -> tuple[str, list[str], list[str], str]:
    mode = camp.target_scope_mode if camp.target_scope_mode in ("ALL_CATALOG", "CATEGORY", "PRODUCT") else "ALL_CATALOG"
    if mode == "CATEGORY":
        cats = list(dict.fromkeys(tg.category_name.strip() for tg in targets if tg.target_type == "CATEGORY" and tg.category_name))
        if len(cats) == 1:
            summary = f"Nhóm {cats[0]}"
        elif len(cats) > 1:
            summary = f"Nhóm {cats[0]} (+{len(cats) - 1} danh mục)"
        else:
            summary = "Theo danh mục áp dụng"
        return mode, cats, [], summary
    if mode == "PRODUCT":
        names: list[str] = []
        for tg in targets:
            if tg.target_type == "PRODUCT" and tg.product_id is not None:
                p = prod_map.get(int(tg.product_id))
                if p is not None and p.product_name:
                    names.append(p.product_name)
        names = list(dict.fromkeys(names))
        if len(names) == 1:
            summary = f"Sản phẩm {names[0]}"
        elif len(names) > 1:
            summary = f"{len(names)} sản phẩm áp dụng"
        else:
            summary = "Sản phẩm áp dụng"
        return mode, [], names, summary
    return "ALL_CATALOG", [], [], "Tất cả sản phẩm"


def _build_public_voucher_item(
    cp: MarketingCoupon,
    camp: MarketingCampaign,
    *,
    sub_dec: Decimal,
    current_dt: datetime,
    customer_voucher: StorefrontCustomerVoucher | None,
    targets: list[MarketingCampaignTarget] | None = None,
    prod_map: dict[int, Product] | None = None,
) -> tuple[PublicVoucherItem, int]:
    st, en = resolve_coupon_window(cp, camp)
    min_sub = max(
        Decimal(str(camp.min_order_subtotal_vnd or 0)),
        Decimal(str(cp.min_order_subtotal_vnd or 0)),
    )
    min_sub_int = int(_round_vnd(min_sub))
    disc_val = Decimal(str(camp.discount_value or 0))
    max_disc = Decimal(str(camp.max_discount_amount_vnd)) if camp.max_discount_amount_vnd is not None else None
    scope_mode, target_cats, target_prod_names, scope_summary_vi = _extract_public_target_meta(
        camp,
        targets or [],
        prod_map or {},
    )

    exhausted_global = is_coupon_exhausted(cp, camp)
    claim_state: VoucherClaimState
    is_exhausted_out: bool
    if customer_voucher is not None and customer_voucher.status == "REDEEMED":
        claim_state = "USED"
        is_exhausted_out = exhausted_global
    elif customer_voucher is not None and customer_voucher.status == "SAVED":
        claim_state = "SAVED"
        is_exhausted_out = False
    elif exhausted_global:
        claim_state = "EXHAUSTED"
        is_exhausted_out = True
    else:
        claim_state = "CAN_CLAIM"
        is_exhausted_out = False

    is_usable = claim_state in ("SAVED", "CAN_CLAIM") and not is_exhausted_out and st <= current_dt < en
    is_eligible = is_usable and (sub_dec >= min_sub)
    amount_needed = int(_round_vnd(max(Decimal("0"), min_sub - sub_dec))) if is_usable else 0
    est_disc = (
        int(
            compute_voucher_discount_vnd(
                campaign_type=camp.campaign_type,
                discount_value=disc_val,
                subtotal_vnd=sub_dec,
                max_discount_amount_vnd=max_disc,
            )
        )
        if is_eligible and sub_dec > 0
        else 0
    )
    potential_base = max(sub_dec, min_sub, Decimal("100000"))
    potential_disc = int(
        compute_voucher_discount_vnd(
            campaign_type=camp.campaign_type,
            discount_value=disc_val,
            subtotal_vnd=potential_base,
            max_discount_amount_vnd=max_disc,
        )
    )

    time_left = en - current_dt
    is_flash = bool(camp.is_featured_sale) or (timedelta(0) < time_left <= timedelta(hours=24))
    end_vn = en.astimezone(VIETNAM_TZ)
    end_disp = end_vn.strftime("%d/%m %H:%M")

    parts: list[str] = []
    if camp.campaign_type == "PERCENT_DISCOUNT":
        pct_norm = disc_val.normalize()
        pct_text = f"{int(pct_norm)}" if pct_norm == int(pct_norm) else f"{pct_norm:f}".rstrip("0").rstrip(".")
        if scope_mode == "CATEGORY" and target_cats:
            lead = f"Giảm {pct_text}% nhóm {target_cats[0]}" + (
                f" (+{len(target_cats) - 1})" if len(target_cats) > 1 else ""
            )
        elif scope_mode == "PRODUCT":
            lead = (
                f"Giảm {pct_text}% cho {len(target_prod_names)} sản phẩm áp dụng"
                if len(target_prod_names) > 1
                else f"Giảm {pct_text}% cho sản phẩm áp dụng"
            )
        else:
            lead = f"Giảm {pct_text}% giá trị sản phẩm"
        parts.append(lead)
    elif scope_mode == "CATEGORY" and target_cats:
        parts.append(f"Áp dụng nhóm {target_cats[0]}" + (f" (+{len(target_cats) - 1})" if len(target_cats) > 1 else ""))
    elif scope_mode == "PRODUCT":
        parts.append(
            f"Áp dụng {len(target_prod_names)} sản phẩm chỉ định"
            if len(target_prod_names) > 1
            else "Áp dụng sản phẩm chỉ định"
        )

    if min_sub_int > 0:
        parts.append(f"Đơn từ {_format_vnd(min_sub_int)} ₫")
    else:
        parts.append("Mọi đơn hàng")
    if max_disc is not None and camp.campaign_type == "PERCENT_DISCOUNT":
        parts.append(f"Tối đa {_format_vnd(int(_round_vnd(max_disc)))} ₫")
    parts.append(f"HSD {end_disp}")

    item = PublicVoucherItem(
        coupon_code=cp.coupon_code.strip().upper(),
        campaign_id=camp.public_id,
        campaign_code=camp.campaign_code,
        title=(cp.coupon_label or camp.campaign_name).strip(),
        description=camp.description,
        campaign_type=camp.campaign_type,
        discount_value=float(disc_val),
        discount_badge_vi=_format_discount_badge(camp.campaign_type, disc_val),
        min_order_subtotal_vnd=min_sub_int,
        max_discount_amount_vnd=int(_round_vnd(max_disc)) if max_disc is not None else None,
        starts_at=st.isoformat(),
        ends_at=en.isoformat(),
        end_date_display=end_disp,
        icon_key=cp.icon_key or "emerald-percent",
        icon_url=resolve_voucher_icon_url(cp.icon_key, cp.custom_icon_url, for_storefront=True),
        is_flash=is_flash,
        is_stackable=(camp.conflict_policy == "STACKABLE_CAPPED"),
        claim_state=claim_state,
        is_exhausted=is_exhausted_out,
        claimed_at=customer_voucher.claimed_at.isoformat() if customer_voucher is not None else None,
        redeemed_at=(
            customer_voucher.redeemed_at.isoformat()
            if customer_voucher is not None and customer_voucher.redeemed_at is not None
            else None
        ),
        is_eligible=is_eligible,
        amount_needed_vnd=amount_needed,
        estimated_discount_vnd=est_disc,
        is_best_choice=False,
        condition_summary_vi=" · ".join(parts),
        target_scope_mode=scope_mode,  # type: ignore[arg-type]
        target_categories=target_cats,
        target_product_names=target_prod_names,
        target_scope_summary_vi=scope_summary_vi,
    )
    return item, potential_disc


def list_public_vouchers(
    session: Session,
    *,
    settings: Settings,
    subtotal_vnd: int = 0,
    location_id: str | None = None,
    customer: CustomerPrincipal | None = None,
    now: datetime | None = None,
) -> PublicVoucherWalletResponse:
    ns = resolve_sales_source_profile(settings).source_namespace
    current_dt = now or _now()
    sub_dec = Decimal(max(0, int(subtotal_vnd)))

    loc_db_id: int | None = None
    resolved_loc_pub: str | None = None
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
            )
        )
        if loc is not None:
            loc_db_id = int(loc.id)
            resolved_loc_pub = loc.public_id

    rows = session.execute(
        select(MarketingCoupon, MarketingCampaign)
        .join(MarketingCampaign, MarketingCampaign.id == MarketingCoupon.campaign_id)
        .where(
            MarketingCoupon.source_namespace == ns,
            MarketingCoupon.status == "ACTIVE",
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.status == "ACTIVE",
            MarketingCampaign.exposure_channel.in_(_ONLINE_CHANNELS),
            MarketingCampaign.campaign_type.in_(_SUPPORTED_VOUCHER_TYPES),
        )
        .order_by(MarketingCampaign.priority_rank.asc(), MarketingCoupon.ends_at.asc().nullslast(), MarketingCoupon.id.asc())
    ).all()

    coupon_ids = [int(cp.id) for cp, _camp in rows]
    cust_voucher_map: dict[int, StorefrontCustomerVoucher] = {}
    if customer is not None and coupon_ids:
        for cv in session.scalars(
            select(StorefrontCustomerVoucher).where(
                StorefrontCustomerVoucher.customer_account_id == customer.id,
                StorefrontCustomerVoucher.coupon_id.in_(coupon_ids),
            )
        ):
            cust_voucher_map[int(cv.coupon_id)] = cv

    selected_loc_camp_ids = [
        int(camp.id) for _cp, camp in rows if camp.location_scope_mode == "SELECTED_LOCATIONS"
    ]
    allowed_locs_by_camp: dict[int, set[int]] = {}
    if selected_loc_camp_ids:
        for cid, lid in session.execute(
            select(MarketingCampaignLocation.campaign_id, MarketingCampaignLocation.location_id).where(
                MarketingCampaignLocation.campaign_id.in_(selected_loc_camp_ids)
            )
        ).all():
            allowed_locs_by_camp.setdefault(int(cid), set()).add(int(lid))

    all_camp_ids = [int(camp.id) for _cp, camp in rows]
    targets_by_camp, prod_map = _load_campaign_targets_bulk(session, all_camp_ids)

    scored_items: list[tuple[PublicVoucherItem, int, int]] = []
    for cp, camp in rows:
        st, en = resolve_coupon_window(cp, camp)
        # Strict exact time-window enforcement: disappeared before start OR once expired!
        if current_dt < st or current_dt >= en:
            continue
        if camp.location_scope_mode == "SELECTED_LOCATIONS" and loc_db_id is not None:
            if loc_db_id not in allowed_locs_by_camp.get(int(camp.id), set()):
                continue

        cv = cust_voucher_map.get(int(cp.id))
        if not bool(cp.is_public_listed) and (cv is None or cv.status != "SAVED"):
            continue
        if cv is not None and cv.status == "REVOKED":
            continue

        item, potential_disc = _build_public_voucher_item(
            cp,
            camp,
            sub_dec=sub_dec,
            current_dt=current_dt,
            customer_voucher=cv,
            targets=targets_by_camp.get(int(camp.id), []),
            prod_map=prod_map,
        )
        scored_items.append((item, potential_disc, int(camp.priority_rank)))

    def _sort_bucket(v: PublicVoucherItem) -> int:
        if v.claim_state == "SAVED" and v.is_eligible:
            return 0
        if v.claim_state == "CAN_CLAIM" and v.is_eligible:
            return 1
        if v.claim_state == "SAVED":
            return 2
        if v.claim_state == "CAN_CLAIM":
            return 3
        if v.claim_state == "USED":
            return 4
        return 5  # EXHAUSTED stays visible at the end

    scored_items.sort(
        key=lambda x: (
            _sort_bucket(x[0]),
            -x[0].estimated_discount_vnd if x[0].is_eligible else x[0].amount_needed_vnd,
            -x[1],
            x[2],
            x[0].coupon_code,
        )
    )
    vouchers = [x[0] for x in scored_items]

    best_code: str | None = None
    usable = [v for v in vouchers if v.claim_state in ("SAVED", "CAN_CLAIM") and not v.is_exhausted]
    if usable:
        if sub_dec > 0:
            eligible_with_savings = [v for v in usable if v.is_eligible and v.estimated_discount_vnd > 0]
            best_eligible = (
                max(
                    eligible_with_savings,
                    key=lambda v: (v.estimated_discount_vnd, 1 if v.claim_state == "SAVED" else 0, v.coupon_code),
                )
                if eligible_with_savings
                else None
            )
        else:
            best_eligible = next((v for v in usable if v.is_eligible), None)
        if best_eligible is not None:
            best_eligible.is_best_choice = True
            best_code = best_eligible.coupon_code

    ineligible_thresholds = [v for v in usable if not v.is_eligible and v.amount_needed_vnd > 0]
    next_threshold = (
        min(ineligible_thresholds, key=lambda v: (v.amount_needed_vnd, -v.discount_value, v.coupon_code))
        if ineligible_thresholds
        else None
    )

    return PublicVoucherWalletResponse(
        subtotal_vnd=int(sub_dec),
        location_id=resolved_loc_pub,
        server_now=current_dt.isoformat(),
        vouchers=vouchers,
        best_voucher_code=best_code,
        next_threshold_voucher=next_threshold,
    )


def claim_public_voucher(
    session: Session,
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    coupon_code: str,
    now: datetime | None = None,
) -> PublicVoucherClaimResponse:
    """Atomically claim a limited-quantity voucher into the customer's wallet under SELECT ... FOR UPDATE."""
    ns = resolve_sales_source_profile(settings).source_namespace
    current_dt = now or _now()
    code = coupon_code.strip().upper()
    if not code:
        raise AppServiceError(422, "INVALID_COUPON_CODE", "Mã voucher không hợp lệ.")

    cp = session.scalar(
        select(MarketingCoupon)
        .where(
            MarketingCoupon.source_namespace == ns,
            MarketingCoupon.coupon_code == code,
        )
        .with_for_update()
    )
    if cp is None or cp.status != "ACTIVE":
        raise AppServiceError(404, "VOUCHER_NOT_FOUND", "Mã voucher không tồn tại hoặc đã ngừng phát hành.")

    camp = session.scalar(
        select(MarketingCampaign)
        .where(MarketingCampaign.id == cp.campaign_id)
        .with_for_update()
    )
    if camp is None or camp.status != "ACTIVE" or camp.exposure_channel not in _ONLINE_CHANNELS:
        raise AppServiceError(404, "VOUCHER_NOT_FOUND", "Voucher này hiện không mở phát hành trên cửa hàng trực tuyến.")

    st, en = resolve_coupon_window(cp, camp)
    if current_dt < st:
        raise AppServiceError(409, "VOUCHER_NOT_STARTED", "Voucher chưa đến khung giờ mở phát hành.")
    if current_dt >= en:
        raise AppServiceError(410, "VOUCHER_EXPIRED", "Voucher này đã hết thời gian hiệu lực.")

    targets_by_camp, prod_map = _load_campaign_targets_bulk(session, [int(camp.id)])
    camp_targets = targets_by_camp.get(int(camp.id), [])

    existing = session.scalar(
        select(StorefrontCustomerVoucher)
        .where(
            StorefrontCustomerVoucher.customer_account_id == customer.id,
            StorefrontCustomerVoucher.coupon_id == cp.id,
        )
        .with_for_update()
    )
    if existing is not None:
        if existing.status == "SAVED":
            item, _ = _build_public_voucher_item(
                cp,
                camp,
                sub_dec=Decimal("0"),
                current_dt=current_dt,
                customer_voucher=existing,
                targets=camp_targets,
                prod_map=prod_map,
            )
            return PublicVoucherClaimResponse(
                coupon_code=code,
                claim_state="SAVED",
                claimed_at=existing.claimed_at.isoformat(),
                voucher=item,
                message_vi="Voucher đã có sẵn trong ví ưu đãi của bạn.",
            )
        if existing.status == "REDEEMED":
            item, _ = _build_public_voucher_item(
                cp,
                camp,
                sub_dec=Decimal("0"),
                current_dt=current_dt,
                customer_voucher=existing,
                targets=camp_targets,
                prod_map=prod_map,
            )
            return PublicVoucherClaimResponse(
                coupon_code=code,
                claim_state="USED",
                claimed_at=existing.claimed_at.isoformat(),
                voucher=item,
                message_vi="Bạn đã sử dụng voucher này cho đơn hàng trước đó.",
            )
        raise AppServiceError(403, "VOUCHER_REVOKED", "Voucher này không khả dụng cho tài khoản của bạn.")

    if is_coupon_exhausted(cp, camp):
        raise AppServiceError(409, "VOUCHER_EXHAUSTED", "Mã voucher này đã hết số lượng phát hành.")

    cp.claimed_count = int(cp.claimed_count or 0) + 1
    cp.updated_at = current_dt
    cv = StorefrontCustomerVoucher(
        public_id=f"scv_{secrets.token_hex(10)}",
        source_namespace=ns,
        customer_account_id=customer.id,
        coupon_id=cp.id,
        status="SAVED",
        claimed_at=current_dt,
    )
    session.add(cv)
    session.flush()
    item, _ = _build_public_voucher_item(
        cp,
        camp,
        sub_dec=Decimal("0"),
        current_dt=current_dt,
        customer_voucher=cv,
        targets=camp_targets,
        prod_map=prod_map,
    )
    session.commit()
    return PublicVoucherClaimResponse(
        coupon_code=code,
        claim_state="SAVED",
        claimed_at=cv.claimed_at.isoformat(),
        voucher=item,
        message_vi=f"Đã lưu voucher {code} vào ví ưu đãi của bạn.",
    )


def claim_public_vouchers_batch(
    session: Session,
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    coupon_codes: list[str],
    now: datetime | None = None,
) -> PublicVoucherClaimBatchResponse:
    results: list[PublicVoucherClaimBatchItem] = []
    seen: set[str] = set()
    for raw in coupon_codes:
        code = raw.strip().upper()
        if not code or code in seen:
            continue
        seen.add(code)
        try:
            claimed = claim_public_voucher(
                session,
                settings=settings,
                customer=customer,
                coupon_code=code,
                now=now,
            )
            results.append(
                PublicVoucherClaimBatchItem(
                    coupon_code=code,
                    ok=True,
                    claim_state=claimed.claim_state,
                    message_vi=claimed.message_vi,
                )
            )
        except AppServiceError as exc:
            session.rollback()
            results.append(
                PublicVoucherClaimBatchItem(
                    coupon_code=code,
                    ok=False,
                    claim_state="EXHAUSTED" if exc.error_code == "VOUCHER_EXHAUSTED" else None,
                    error_code=exc.error_code,
                    message_vi=exc.message,
                )
            )
    return PublicVoucherClaimBatchResponse(results=results)


def list_customer_voucher_wallet(
    session: Session,
    *,
    settings: Settings,
    customer: CustomerPrincipal,
    subtotal_vnd: int = 0,
    now: datetime | None = None,
) -> CustomerVoucherWalletResponse:
    """List the authenticated customer's own saved, used, and expired vouchers (strictly isolated & no count leaks)."""
    ns = resolve_sales_source_profile(settings).source_namespace
    current_dt = now or _now()
    sub_dec = Decimal(max(0, int(subtotal_vnd)))

    rows = session.execute(
        select(StorefrontCustomerVoucher, MarketingCoupon, MarketingCampaign)
        .join(MarketingCoupon, MarketingCoupon.id == StorefrontCustomerVoucher.coupon_id)
        .join(MarketingCampaign, MarketingCampaign.id == MarketingCoupon.campaign_id)
        .where(
            StorefrontCustomerVoucher.source_namespace == ns,
            StorefrontCustomerVoucher.customer_account_id == customer.id,
        )
        .order_by(StorefrontCustomerVoucher.claimed_at.desc(), StorefrontCustomerVoucher.id.desc())
    ).all()

    saved: list[PublicVoucherItem] = []
    used: list[PublicVoucherItem] = []
    expired: list[PublicVoucherItem] = []
    targets_by_camp, prod_map = _load_campaign_targets_bulk(session, [int(camp.id) for _cv, _cp, camp in rows])

    for cv, cp, camp in rows:
        st, en = resolve_coupon_window(cp, camp)
        item, _ = _build_public_voucher_item(
            cp,
            camp,
            sub_dec=sub_dec,
            current_dt=current_dt,
            customer_voucher=cv,
            targets=targets_by_camp.get(int(camp.id), []),
            prod_map=prod_map,
        )
        if cv.status == "REDEEMED":
            used.append(item)
        elif cv.status == "SAVED" and cp.status == "ACTIVE" and camp.status == "ACTIVE" and st <= current_dt < en:
            saved.append(item)
        elif cv.status in ("SAVED", "EXPIRED"):
            expired.append(item)

    return CustomerVoucherWalletResponse(
        server_now=current_dt.isoformat(),
        saved=saved,
        used=used,
        expired=expired,
        saved_count=len(saved),
    )


def consume_customer_voucher_for_order_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    customer_account_id: int,
    now: datetime,
) -> None:
    """Mark customer's voucher as REDEEMED inside the order-creation transaction (after StockBalance locks).

    - If the customer already saved the voucher (`SAVED`), transitions it to `REDEEMED` attached to `order.id`.
    - If the customer entered the code directly at checkout without saving first, atomically checks
      `total_claim_limit` under `SELECT ... FOR UPDATE`, increments `claimed_count`, and creates a `REDEEMED` record.
    """
    if not order.coupon_code or not order.coupon_code.strip():
        return
    code = order.coupon_code.strip().upper()
    cp = session.scalar(
        select(MarketingCoupon)
        .where(
            MarketingCoupon.source_namespace == order.source_namespace,
            MarketingCoupon.coupon_code == code,
        )
        .with_for_update()
    )
    if cp is None or cp.status != "ACTIVE":
        raise AppServiceError(409, "COUPON_NO_LONGER_VALID", "Mã ưu đãi không còn hiệu lực.")
    camp = session.scalar(
        select(MarketingCampaign)
        .where(MarketingCampaign.id == cp.campaign_id)
        .with_for_update()
    )
    if camp is None or camp.status != "ACTIVE":
        raise AppServiceError(409, "COUPON_NO_LONGER_VALID", "Chương trình ưu đãi không còn hiệu lực.")

    st, en = resolve_coupon_window(cp, camp)
    if now < st or now >= en:
        raise AppServiceError(409, "VOUCHER_EXPIRED", "Mã ưu đãi đã hết thời gian hiệu lực.")

    cv = session.scalar(
        select(StorefrontCustomerVoucher)
        .where(
            StorefrontCustomerVoucher.customer_account_id == customer_account_id,
            StorefrontCustomerVoucher.coupon_id == cp.id,
        )
        .with_for_update()
    )
    if cv is not None:
        if cv.status == "SAVED":
            cv.status = "REDEEMED"
            cv.redeemed_at = now
            cv.redeemed_order_id = order.id
            return
        if cv.status == "REDEEMED" and cv.redeemed_order_id == order.id:
            return
        if cv.status == "REDEEMED":
            raise AppServiceError(409, "VOUCHER_ALREADY_USED", "Bạn đã sử dụng mã ưu đãi này rồi.")
        raise AppServiceError(409, "VOUCHER_REVOKED", "Mã ưu đãi này không còn hiệu lực với tài khoản của bạn.")

    # Direct code entry at checkout without prior click on 'Lưu': enforce claim limit atomically
    if is_coupon_exhausted(cp, camp):
        raise AppServiceError(409, "VOUCHER_EXHAUSTED", "Mã ưu đãi này đã hết số lượng phát hành.")
    cp.claimed_count = int(cp.claimed_count or 0) + 1
    cp.updated_at = now
    session.add(
        StorefrontCustomerVoucher(
            public_id=f"scv_{secrets.token_hex(10)}",
            source_namespace=order.source_namespace,
            customer_account_id=customer_account_id,
            coupon_id=cp.id,
            status="REDEEMED",
            claimed_at=now,
            redeemed_at=now,
            redeemed_order_id=order.id,
        )
    )
    session.flush()


def mark_voucher_paid_for_order_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    now: datetime,
) -> None:
    """Increment redeemed counters exactly once when an order transitions to PAID (called inside confirmed payment tx)."""
    if order.campaign_id is not None:
        camp = session.scalar(
            select(MarketingCampaign).where(MarketingCampaign.id == order.campaign_id).with_for_update()
        )
        if camp is not None and (
            camp.usage_limit_total is None or int(camp.redeemed_orders_count) < int(camp.usage_limit_total)
        ):
            camp.redeemed_orders_count = int(camp.redeemed_orders_count) + 1
    if order.coupon_code:
        cp_row = session.scalar(
            select(MarketingCoupon)
            .where(
                MarketingCoupon.source_namespace == order.source_namespace,
                MarketingCoupon.coupon_code == order.coupon_code.strip().upper(),
            )
            .with_for_update()
        )
        if cp_row is not None:
            if cp_row.max_redemptions is None or int(cp_row.redeemed_count) < int(cp_row.max_redemptions):
                cp_row.redeemed_count = int(cp_row.redeemed_count) + 1
            cv = session.scalar(
                select(StorefrontCustomerVoucher)
                .where(
                    StorefrontCustomerVoucher.customer_account_id == order.customer_account_id,
                    StorefrontCustomerVoucher.coupon_id == cp_row.id,
                )
                .with_for_update()
            )
            if cv is not None and cv.status != "REDEEMED":
                cv.status = "REDEEMED"
                cv.redeemed_at = now
                cv.redeemed_order_id = order.id


def restore_customer_voucher_for_unpaid_order_in_tx(
    session: Session,
    *,
    order: CommerceOrder,
    now: datetime,
) -> bool:
    """Restore customer's voucher back to 'SAVED' when an unpaid order is cancelled or expires while voucher is still valid."""
    if order.payment_status == "PAID":
        return False
    cv = session.scalar(
        select(StorefrontCustomerVoucher)
        .where(
            StorefrontCustomerVoucher.redeemed_order_id == order.id,
            StorefrontCustomerVoucher.status == "REDEEMED",
        )
        .with_for_update()
    )
    if cv is None:
        return False
    cp = session.get(MarketingCoupon, cv.coupon_id)
    camp = session.get(MarketingCampaign, cp.campaign_id) if cp is not None else None
    if cp is not None and camp is not None:
        _st, en = resolve_coupon_window(cp, camp)
        if now < en and cp.status == "ACTIVE" and camp.status == "ACTIVE":
            cv.status = "SAVED"
            cv.redeemed_at = None
            cv.redeemed_order_id = None
            return True
    cv.status = "EXPIRED"
    cv.redeemed_order_id = None
    return False


# ==============================================================================
# Admin Shop Voucher Issuance & Management (RBAC + Branch Scope + Audit)
# ==============================================================================

def _admin_runtime_state(cp: MarketingCoupon, camp: MarketingCampaign, current_dt: datetime) -> str:
    if cp.status == "DISABLED" or camp.status == "PAUSED":
        return "PAUSED"
    if cp.status == "EXPIRED" or camp.status in ("ENDED", "CANCELLED"):
        return "ENDED"
    st, en = resolve_coupon_window(cp, camp)
    if current_dt < st:
        return "SCHEDULED"
    if current_dt >= en:
        return "EXPIRED"
    if is_coupon_exhausted(cp, camp):
        return "EXHAUSTED"
    return "RUNNING"


def _resolve_admin_voucher_locations(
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
                "Tài khoản quản lý chi nhánh chỉ được phát hành voucher cho chi nhánh mình phụ trách.",
            )
        return "ALL_LOCATIONS", []

    cleaned = list(dict.fromkeys(x.strip() for x in location_public_ids if x and x.strip()))
    if not cleaned:
        raise AppServiceError(422, "LOCATIONS_REQUIRED", "Vui lòng chọn ít nhất một chi nhánh áp dụng.")
    locs = list(
        session.scalars(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id.in_(cleaned),
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
            )
        )
    )
    if len(locs) != len(cleaned):
        raise AppServiceError(404, "LOCATION_NOT_FOUND", "Một hoặc nhiều chi nhánh được chọn không hợp lệ.")
    if scope.enforced and not scope.has_all_access:
        allowed = set(scope.allowed_location_ids)
        for loc in locs:
            if int(loc.id) not in allowed:
                raise AppServiceError(
                    403,
                    "LOCATION_FORBIDDEN",
                    f"Bạn không có quyền phát hành voucher tại chi nhánh {loc.location_name}.",
                )
    return "SELECTED_LOCATIONS", locs


def _assert_user_can_manage_voucher(
    session: Session,
    *,
    ns: str,
    camp: MarketingCampaign,
    current_user: AuthUserPublic,
) -> None:
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    if not scope.enforced or scope.has_all_access:
        return
    if camp.location_scope_mode == "ALL_LOCATIONS":
        raise AppServiceError(
            403,
            "BRANCH_SCOPE_REQUIRED",
            "Voucher áp dụng toàn chuỗi chỉ quản trị viên toàn chuỗi mới được chỉnh sửa.",
        )
    camp_loc_ids = {
        int(lid)
        for lid in session.scalars(
            select(MarketingCampaignLocation.location_id).where(MarketingCampaignLocation.campaign_id == camp.id)
        )
    }
    allowed = set(scope.allowed_location_ids)
    if not camp_loc_ids or not camp_loc_ids.issubset(allowed):
        raise AppServiceError(
            403,
            "LOCATION_FORBIDDEN",
            "Bạn không có quyền chỉnh sửa voucher áp dụng ngoài chi nhánh phụ trách.",
        )


def _resolve_admin_voucher_targets(
    session: Session,
    *,
    ns: str,
    target_scope_mode: str,
    category_names: list[str],
    product_refs: list[str],
) -> tuple[str, list[str], list[Product]]:
    if target_scope_mode == "ALL_CATALOG":
        return "ALL_CATALOG", [], []
    if target_scope_mode == "CATEGORY":
        cats = list(dict.fromkeys(c.strip() for c in category_names if c and c.strip()))
        if not cats:
            raise AppServiceError(422, "CATEGORIES_REQUIRED", "Vui lòng chọn ít nhất một danh mục sản phẩm áp dụng.")
        return "CATEGORY", cats, []
    if target_scope_mode == "PRODUCT":
        refs = list(dict.fromkeys(r.strip() for r in product_refs if r and r.strip()))
        if not refs:
            raise AppServiceError(422, "PRODUCTS_REQUIRED", "Vui lòng chọn ít nhất một sản phẩm cụ thể áp dụng.")
        upper_refs = [r.upper() for r in refs]
        cond = or_(Product.public_id.in_(refs), Product.external_product_id.in_(refs))
        if hasattr(Product, "product_code"):
            cond = or_(cond, Product.product_code.in_(upper_refs))
        prods = list(
            session.scalars(
                select(Product).where(
                    Product.source_namespace == ns,
                    cond,
                )
            )
        )
        if not prods:
            raise AppServiceError(404, "PRODUCT_NOT_FOUND", "Không tìm thấy sản phẩm áp dụng hợp lệ.")
        return "PRODUCT", [], prods
    raise AppServiceError(422, "INVALID_TARGET_SCOPE", "Phạm vi sản phẩm áp dụng voucher không hợp lệ.")


def _serialize_admin_voucher(
    cp: MarketingCoupon,
    camp: MarketingCampaign,
    *,
    locations: list[OrgLocation],
    current_dt: datetime,
    pending_order_count: int = 0,
    targets: list[MarketingCampaignTarget] | None = None,
    prod_map: dict[int, Product] | None = None,
) -> dict[str, Any]:
    st, en = resolve_coupon_window(cp, camp)
    min_sub = max(
        Decimal(str(camp.min_order_subtotal_vnd or 0)),
        Decimal(str(cp.min_order_subtotal_vnd or 0)),
    )
    disc_val = Decimal(str(camp.discount_value or 0))
    total_limit = int(cp.total_claim_limit) if cp.total_claim_limit is not None else (
        int(cp.max_redemptions) if cp.max_redemptions is not None else None
    )
    claimed = int(cp.claimed_count or 0)
    redeemed = int(cp.redeemed_count or 0)
    remaining_claim = max(0, total_limit - claimed) if total_limit is not None else None

    target_categories: list[str] = []
    target_products: list[dict[str, Any]] = []
    pmap = prod_map or {}
    for tg in targets or []:
        if tg.target_type == "CATEGORY" and tg.category_name:
            target_categories.append(tg.category_name)
        elif tg.target_type == "PRODUCT" and tg.product_id is not None:
            p = pmap.get(int(tg.product_id))
            if p is not None:
                target_products.append(
                    {
                        "product_id": p.public_id,
                        "sku": p.external_product_id,
                        "product_code": getattr(p, "product_code", None),
                        "product_name": p.product_name,
                        "selling_price_vnd": int(p.selling_price or 0),
                    }
                )

    return {
        "coupon_id": cp.public_id,
        "campaign_id": camp.public_id,
        "coupon_code": cp.coupon_code.strip().upper(),
        "title": (cp.coupon_label or camp.campaign_name).strip(),
        "description": camp.description,
        "campaign_type": camp.campaign_type,
        "discount_value": float(disc_val),
        "discount_badge_vi": _format_discount_badge(camp.campaign_type, disc_val),
        "max_discount_amount_vnd": int(camp.max_discount_amount_vnd) if camp.max_discount_amount_vnd is not None else None,
        "min_order_subtotal_vnd": int(_round_vnd(min_sub)),
        "total_claim_limit": total_limit,
        "claimed_count": claimed,
        "remaining_claim_count": remaining_claim,
        "redeemed_count": redeemed,
        "in_pending_orders_count": pending_order_count,
        "starts_at": st.isoformat(),
        "ends_at": en.isoformat(),
        "icon_key": cp.icon_key or "emerald-percent",
        "icon_url": resolve_voucher_icon_url(cp.icon_key, cp.custom_icon_url, for_storefront=False),
        "custom_icon_url": cp.custom_icon_url,
        "is_public_listed": bool(cp.is_public_listed),
        "is_flash": bool(camp.is_featured_sale),
        "conflict_policy": camp.conflict_policy,
        "status": cp.status,
        "runtime_state": _admin_runtime_state(cp, camp, current_dt),
        "location_scope_mode": camp.location_scope_mode,
        "locations": [
            {"location_id": loc.public_id, "location_code": loc.location_code, "location_name": loc.location_name}
            for loc in locations
        ],
        "target_scope_mode": camp.target_scope_mode or "ALL_CATALOG",
        "target_categories": target_categories,
        "target_products": target_products,
        "created_at": cp.created_at.isoformat(),
        "updated_at": cp.updated_at.isoformat(),
    }


def list_admin_vouchers(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    q: str | None = None,
    status_filter: str | None = None,
    page: int = 1,
    page_size: int = 30,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    current_dt = _now()

    stmt = (
        select(MarketingCoupon, MarketingCampaign)
        .join(MarketingCampaign, MarketingCampaign.id == MarketingCoupon.campaign_id)
        .where(
            MarketingCoupon.source_namespace == ns,
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.exposure_channel.in_(_ONLINE_CHANNELS),
        )
    )
    if q and q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                MarketingCoupon.coupon_code.ilike(like),
                MarketingCoupon.coupon_label.ilike(like),
                MarketingCampaign.campaign_name.ilike(like),
                MarketingCampaign.description.ilike(like),
            )
        )

    rows = list(session.execute(stmt.order_by(MarketingCoupon.created_at.desc(), MarketingCoupon.id.desc())).all())
    camp_ids = [int(camp.id) for _cp, camp in rows]
    loc_links: dict[int, list[int]] = {}
    if camp_ids:
        for cid, lid in session.execute(
            select(MarketingCampaignLocation.campaign_id, MarketingCampaignLocation.location_id).where(
                MarketingCampaignLocation.campaign_id.in_(camp_ids)
            )
        ).all():
            loc_links.setdefault(int(cid), []).append(int(lid))

    if scope.enforced and not scope.has_all_access:
        allowed_set = set(scope.allowed_location_ids)
        rows = [
            (cp, camp)
            for cp, camp in rows
            if camp.location_scope_mode == "ALL_LOCATIONS"
            or any(lid in allowed_set for lid in loc_links.get(int(camp.id), []))
        ]

    summary = {
        "total": len(rows),
        "running": 0,
        "scheduled": 0,
        "exhausted": 0,
        "expired": 0,
        "paused": 0,
        "total_claimed": 0,
        "total_redeemed": 0,
    }
    filtered_rows: list[tuple[MarketingCoupon, MarketingCampaign, str]] = []
    for cp, camp in rows:
        rt = _admin_runtime_state(cp, camp, current_dt)
        summary["total_claimed"] += int(cp.claimed_count or 0)
        summary["total_redeemed"] += int(cp.redeemed_count or 0)
        if rt == "RUNNING":
            summary["running"] += 1
        elif rt == "SCHEDULED":
            summary["scheduled"] += 1
        elif rt == "EXHAUSTED":
            summary["exhausted"] += 1
        elif rt in ("EXPIRED", "ENDED"):
            summary["expired"] += 1
        elif rt == "PAUSED":
            summary["paused"] += 1

        if not status_filter or status_filter == "ALL" or rt == status_filter:
            filtered_rows.append((cp, camp, rt))

    total = len(filtered_rows)
    page_rows = filtered_rows[(page - 1) * page_size : page * page_size]
    loc_ids_needed = {lid for _cp, camp, _rt in page_rows for lid in loc_links.get(int(camp.id), [])}
    loc_map = (
        {int(l.id): l for l in session.scalars(select(OrgLocation).where(OrgLocation.id.in_(loc_ids_needed)))}
        if loc_ids_needed
        else {}
    )
    page_coupon_ids = [int(cp.id) for cp, _camp, _rt in page_rows]
    pending_counts: dict[int, int] = {}
    if page_coupon_ids:
        for cid, cnt in session.execute(
            select(StorefrontCustomerVoucher.coupon_id, func.count(StorefrontCustomerVoucher.id))
            .join(CommerceOrder, CommerceOrder.id == StorefrontCustomerVoucher.redeemed_order_id)
            .where(
                StorefrontCustomerVoucher.coupon_id.in_(page_coupon_ids),
                StorefrontCustomerVoucher.status == "REDEEMED",
                CommerceOrder.payment_status != "PAID",
                CommerceOrder.order_status.notin_(("CANCELLED", "EXPIRED")),
            )
            .group_by(StorefrontCustomerVoucher.coupon_id)
        ).all():
            pending_counts[int(cid)] = int(cnt)

    page_camp_ids = [int(camp.id) for _cp, camp, _rt in page_rows]
    targets_by_camp, prod_map = _load_campaign_targets_bulk(session, page_camp_ids)

    items = [
        _serialize_admin_voucher(
            cp,
            camp,
            locations=[loc_map[lid] for lid in loc_links.get(int(camp.id), []) if lid in loc_map],
            current_dt=current_dt,
            pending_order_count=pending_counts.get(int(cp.id), 0),
            targets=targets_by_camp.get(int(camp.id), []),
            prod_map=prod_map,
        )
        for cp, camp, _rt in page_rows
    ]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "summary": summary,
        "icon_presets": list(VOUCHER_ICON_PRESETS),
        "server_now": current_dt.isoformat(),
    }


def create_admin_voucher(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: AdminVoucherCreateRequest,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    current_dt = _now()
    code = payload.coupon_code.strip().upper()
    if not _COUPON_CODE_RE.fullmatch(code):
        raise AppServiceError(
            422,
            "INVALID_COUPON_CODE",
            "Mã voucher chỉ gồm chữ cái in hoa không dấu, số, dấu '-' hoặc '_' (từ 3 đến 48 ký tự).",
        )

    existing = session.scalar(
        select(MarketingCoupon.id).where(
            MarketingCoupon.source_namespace == ns,
            MarketingCoupon.coupon_code == code,
        )
    )
    if existing is not None:
        raise AppServiceError(409, "COUPON_CODE_EXISTS", f"Mã voucher '{code}' đã tồn tại. Vui lòng chọn mã khác.")

    starts_utc = _as_utc(payload.starts_at)
    ends_utc = _as_utc(payload.ends_at)
    if ends_utc <= starts_utc:
        raise AppServiceError(
            422,
            "INVALID_TIME_WINDOW",
            "Thời gian kết thúc phải lớn hơn thời gian bắt đầu.",
        )

    if payload.campaign_type == "PERCENT_DISCOUNT" and payload.discount_value > Decimal("100"):
        raise AppServiceError(422, "DISCOUNT_PERCENT_EXCEEDS_MAX", "Phần trăm giảm giá không được vượt quá 100%.")
    if payload.campaign_type == "FIXED_AMOUNT_DISCOUNT" and payload.discount_value > Decimal("1000000000"):
        raise AppServiceError(422, "DISCOUNT_AMOUNT_TOO_LARGE", "Số tiền giảm vượt giới hạn cho phép.")

    icon_key, custom_icon_url = _normalize_and_validate_icon(payload.icon_key, payload.custom_icon_url)
    loc_mode, locs = _resolve_admin_voucher_locations(
        session,
        ns=ns,
        location_scope_mode=payload.location_scope_mode,
        location_public_ids=payload.location_ids,
        current_user=current_user,
    )
    target_mode, target_cats, target_prods = _resolve_admin_voucher_targets(
        session,
        ns=ns,
        target_scope_mode=payload.target_scope_mode,
        category_names=payload.category_names,
        product_refs=payload.product_refs,
    )

    starts_vn_date = starts_utc.astimezone(VIETNAM_TZ).date()
    ends_vn_date = max(starts_vn_date, ends_utc.astimezone(VIETNAM_TZ).date())
    camp_code = f"VCH-{code[:44]}-{secrets.token_hex(3).upper()}"
    camp = MarketingCampaign(
        public_id=f"cmp_{secrets.token_hex(8)}",
        source_namespace=ns,
        campaign_code=camp_code[:64],
        campaign_name=payload.title.strip(),
        description=(payload.description or "").strip() or None,
        campaign_type=payload.campaign_type,
        status="ACTIVE" if payload.status == "ACTIVE" else "PAUSED",
        start_date=starts_vn_date,
        end_date=ends_vn_date,
        currency="VND",
        discount_value=payload.discount_value,
        min_order_subtotal_vnd=_round_vnd(payload.min_order_subtotal_vnd),
        max_discount_amount_vnd=(
            _round_vnd(payload.max_discount_amount_vnd)
            if payload.max_discount_amount_vnd is not None and payload.campaign_type == "PERCENT_DISCOUNT"
            else None
        ),
        conflict_policy=payload.conflict_policy,
        priority_rank=50,
        max_stack_discount_pct=Decimal("80.00"),
        usage_limit_total=int(payload.total_claim_limit),
        redeemed_orders_count=0,
        per_customer_limit=1,
        location_scope_mode=loc_mode,
        target_scope_mode=target_mode,
        exposure_channel="ONLINE_STOREFRONT",
        delivery_execution_mode="NO_AUTO_CUSTOMER_DELIVERY",
        is_featured_sale=bool(payload.is_flash),
        data_classification=settings.sales_default_classification,
        created_by_user_id=current_user.id,
        created_at=current_dt,
        updated_at=current_dt,
    )
    session.add(camp)
    session.flush()

    for loc in locs:
        session.add(
            MarketingCampaignLocation(
                campaign_id=camp.id,
                location_id=loc.id,
                created_at=current_dt,
            )
        )

    created_targets: list[MarketingCampaignTarget] = []
    if target_mode == "CATEGORY":
        for cat_name in target_cats:
            tg = MarketingCampaignTarget(
                public_id=f"mct_{secrets.token_hex(8)}",
                campaign_id=camp.id,
                target_type="CATEGORY",
                category_name=cat_name,
                min_quantity=1,
                created_at=current_dt,
            )
            session.add(tg)
            created_targets.append(tg)
    elif target_mode == "PRODUCT":
        for prod in target_prods:
            tg = MarketingCampaignTarget(
                public_id=f"mct_{secrets.token_hex(8)}",
                campaign_id=camp.id,
                target_type="PRODUCT",
                product_id=prod.id,
                min_quantity=1,
                created_at=current_dt,
            )
            session.add(tg)
            created_targets.append(tg)

    cp = MarketingCoupon(
        public_id=f"cpn_{secrets.token_hex(8)}",
        source_namespace=ns,
        campaign_id=camp.id,
        coupon_code=code,
        coupon_label=payload.title.strip(),
        status=payload.status,
        min_order_subtotal_vnd=_round_vnd(payload.min_order_subtotal_vnd),
        max_redemptions=int(payload.total_claim_limit),
        redeemed_count=0,
        per_customer_limit=1,
        starts_at=starts_utc,
        ends_at=ends_utc,
        total_claim_limit=int(payload.total_claim_limit),
        claimed_count=0,
        icon_key=icon_key,
        custom_icon_url=custom_icon_url,
        is_public_listed=bool(payload.is_public_listed),
        created_by_user_id=current_user.id,
        created_at=current_dt,
        updated_at=current_dt,
    )
    session.add(cp)
    session.flush()

    session.add(
        MarketingCampaignEvent(
            public_id=f"mev_{secrets.token_hex(8)}",
            source_namespace=ns,
            campaign_id=camp.id,
            event_type="COUPON_CREATED",
            summary_vi=f"Phát hành voucher {code} ({payload.total_claim_limit} mã, hiệu lực {starts_utc.astimezone(VIETNAM_TZ).strftime('%d/%m %H:%M')} - {ends_utc.astimezone(VIETNAM_TZ).strftime('%d/%m %H:%M')}).",
            actor_user_id=current_user.id,
            created_at=current_dt,
        )
    )
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="COMMERCE_VOUCHER_CREATED",
        summary_vi=f"Quản trị viên phát hành voucher {code} (giới hạn {payload.total_claim_limit} mã).",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="VOUCHER",
        target_id=cp.public_id,
        outcome="SUCCEEDED",
    )
    session.commit()
    invalidate_catalog_cache(ns)
    prod_map = {int(p.id): p for p in target_prods}
    return _serialize_admin_voucher(
        cp,
        camp,
        locations=locs,
        current_dt=current_dt,
        targets=created_targets,
        prod_map=prod_map,
    )


def update_admin_voucher(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    coupon_public_id: str,
    payload: AdminVoucherUpdateRequest,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    current_dt = _now()
    cp = session.scalar(
        select(MarketingCoupon)
        .where(
            MarketingCoupon.source_namespace == ns,
            MarketingCoupon.public_id == coupon_public_id,
        )
        .with_for_update()
    )
    if cp is None:
        raise AppServiceError(404, "VOUCHER_NOT_FOUND", "Không tìm thấy voucher cần chỉnh sửa.")
    camp = session.scalar(
        select(MarketingCampaign)
        .where(MarketingCampaign.id == cp.campaign_id)
        .with_for_update()
    )
    if camp is None:
        raise AppServiceError(404, "VOUCHER_NOT_FOUND", "Không tìm thấy chương trình voucher liên kết.")

    _assert_user_can_manage_voucher(session, ns=ns, camp=camp, current_user=current_user)

    cur_st, cur_en = resolve_coupon_window(cp, camp)
    new_st = _as_utc(payload.starts_at) if payload.starts_at is not None else cur_st
    new_en = _as_utc(payload.ends_at) if payload.ends_at is not None else cur_en
    if new_en <= new_st:
        raise AppServiceError(422, "INVALID_TIME_WINDOW", "Thời gian kết thúc phải lớn hơn thời gian bắt đầu.")

    new_type = payload.campaign_type or camp.campaign_type
    new_val = payload.discount_value if payload.discount_value is not None else Decimal(str(camp.discount_value))
    if new_type == "PERCENT_DISCOUNT" and new_val > Decimal("100"):
        raise AppServiceError(422, "DISCOUNT_PERCENT_EXCEEDS_MAX", "Phần trăm giảm giá không được vượt quá 100%.")

    if payload.total_claim_limit is not None:
        new_limit = int(payload.total_claim_limit)
        min_allowed = max(int(cp.claimed_count or 0), int(cp.redeemed_count or 0), int(camp.redeemed_orders_count or 0))
        if new_limit < min_allowed:
            raise AppServiceError(
                422,
                "CLAIM_LIMIT_BELOW_USED",
                f"Số lượng phát hành không thể nhỏ hơn số mã khách đã lưu/sử dụng ({min_allowed}).",
            )
        cp.total_claim_limit = new_limit
        cp.max_redemptions = new_limit
        camp.usage_limit_total = new_limit

    if payload.title is not None:
        cp.coupon_label = payload.title.strip()
        camp.campaign_name = payload.title.strip()
    if payload.description is not None:
        camp.description = payload.description.strip() or None
    if payload.campaign_type is not None:
        camp.campaign_type = payload.campaign_type
    if payload.discount_value is not None:
        camp.discount_value = payload.discount_value
    if "max_discount_amount_vnd" in payload.model_fields_set:
        camp.max_discount_amount_vnd = (
            _round_vnd(payload.max_discount_amount_vnd)
            if payload.max_discount_amount_vnd is not None
            and payload.max_discount_amount_vnd > 0
            and new_type == "PERCENT_DISCOUNT"
            else None
        )
    elif new_type != "PERCENT_DISCOUNT":
        camp.max_discount_amount_vnd = None
    if payload.min_order_subtotal_vnd is not None:
        rounded_min = _round_vnd(payload.min_order_subtotal_vnd)
        cp.min_order_subtotal_vnd = rounded_min
        camp.min_order_subtotal_vnd = rounded_min
    if payload.icon_key is not None or payload.custom_icon_url is not None:
        ikey, iurl = _normalize_and_validate_icon(
            payload.icon_key or cp.icon_key or "emerald-percent",
            payload.custom_icon_url if payload.custom_icon_url is not None else cp.custom_icon_url,
        )
        cp.icon_key = ikey
        cp.custom_icon_url = iurl
    if payload.is_public_listed is not None:
        cp.is_public_listed = bool(payload.is_public_listed)
    if payload.is_flash is not None:
        camp.is_featured_sale = bool(payload.is_flash)
    if payload.conflict_policy is not None:
        camp.conflict_policy = payload.conflict_policy

    cp.starts_at = new_st
    cp.ends_at = new_en
    camp.start_date = new_st.astimezone(VIETNAM_TZ).date()
    camp.end_date = max(camp.start_date, new_en.astimezone(VIETNAM_TZ).date())

    locs: list[OrgLocation]
    if payload.location_scope_mode is not None or payload.location_ids is not None:
        eff_mode = payload.location_scope_mode or camp.location_scope_mode
        eff_loc_ids = payload.location_ids if payload.location_ids is not None else []
        loc_mode, locs = _resolve_admin_voucher_locations(
            session,
            ns=ns,
            location_scope_mode=eff_mode,
            location_public_ids=eff_loc_ids,
            current_user=current_user,
        )
        camp.location_scope_mode = loc_mode
        session.execute(delete(MarketingCampaignLocation).where(MarketingCampaignLocation.campaign_id == camp.id))
        for loc in locs:
            session.add(MarketingCampaignLocation(campaign_id=camp.id, location_id=loc.id, created_at=current_dt))
    else:
        loc_ids = list(
            session.scalars(
                select(MarketingCampaignLocation.location_id).where(MarketingCampaignLocation.campaign_id == camp.id)
            )
        )
        locs = (
            list(session.scalars(select(OrgLocation).where(OrgLocation.id.in_(loc_ids)))) if loc_ids else []
        )

    updated_targets: list[MarketingCampaignTarget]
    updated_prod_map: dict[int, Product]
    if (
        payload.target_scope_mode is not None
        or payload.category_names is not None
        or payload.product_refs is not None
    ):
        eff_tmode = payload.target_scope_mode or camp.target_scope_mode or "ALL_CATALOG"
        eff_cats = payload.category_names if payload.category_names is not None else []
        eff_prefs = payload.product_refs if payload.product_refs is not None else []
        tmode, tcats, tprods = _resolve_admin_voucher_targets(
            session,
            ns=ns,
            target_scope_mode=eff_tmode,
            category_names=eff_cats,
            product_refs=eff_prefs,
        )
        camp.target_scope_mode = tmode
        session.execute(delete(MarketingCampaignTarget).where(MarketingCampaignTarget.campaign_id == camp.id))
        updated_targets = []
        if tmode == "CATEGORY":
            for cname in tcats:
                tg = MarketingCampaignTarget(
                    public_id=f"mct_{secrets.token_hex(8)}",
                    campaign_id=camp.id,
                    target_type="CATEGORY",
                    category_name=cname,
                    min_quantity=1,
                    created_at=current_dt,
                )
                session.add(tg)
                updated_targets.append(tg)
        elif tmode == "PRODUCT":
            for p in tprods:
                tg = MarketingCampaignTarget(
                    public_id=f"mct_{secrets.token_hex(8)}",
                    campaign_id=camp.id,
                    target_type="PRODUCT",
                    product_id=p.id,
                    min_quantity=1,
                    created_at=current_dt,
                )
                session.add(tg)
                updated_targets.append(tg)
        updated_prod_map = {int(p.id): p for p in tprods}
    else:
        t_by_c, updated_prod_map = _load_campaign_targets_bulk(session, [int(camp.id)])
        updated_targets = t_by_c.get(int(camp.id), [])

    cp.updated_at = current_dt
    camp.updated_at = current_dt

    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="COMMERCE_VOUCHER_UPDATED",
        summary_vi=f"Cập nhật voucher {cp.coupon_code} (giới hạn {cp.total_claim_limit}, HSD {new_en.astimezone(VIETNAM_TZ).strftime('%d/%m %H:%M')}).",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="VOUCHER",
        target_id=cp.public_id,
        outcome="SUCCEEDED",
    )
    session.commit()
    invalidate_catalog_cache(ns)
    return _serialize_admin_voucher(
        cp,
        camp,
        locations=locs,
        current_dt=current_dt,
        targets=updated_targets,
        prod_map=updated_prod_map,
    )


def update_admin_voucher_status(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    coupon_public_id: str,
    payload: AdminVoucherStatusRequest,
) -> dict[str, Any]:
    ns = resolve_sales_source_profile(settings).source_namespace
    current_dt = _now()
    cp = session.scalar(
        select(MarketingCoupon)
        .where(
            MarketingCoupon.source_namespace == ns,
            MarketingCoupon.public_id == coupon_public_id,
        )
        .with_for_update()
    )
    if cp is None:
        raise AppServiceError(404, "VOUCHER_NOT_FOUND", "Không tìm thấy voucher.")
    camp = session.scalar(
        select(MarketingCampaign)
        .where(MarketingCampaign.id == cp.campaign_id)
        .with_for_update()
    )
    if camp is None:
        raise AppServiceError(404, "VOUCHER_NOT_FOUND", "Không tìm thấy chương trình voucher liên kết.")

    _assert_user_can_manage_voucher(session, ns=ns, camp=camp, current_user=current_user)

    st, en = resolve_coupon_window(cp, camp)
    if payload.action == "PAUSE":
        cp.status = "DISABLED"
        camp.status = "PAUSED"
    elif payload.action == "ACTIVATE":
        if current_dt >= en:
            raise AppServiceError(
                409,
                "VOUCHER_ALREADY_EXPIRED",
                "Voucher đã quá thời gian kết thúc. Vui lòng gia hạn thời gian trước khi mở lại.",
            )
        cp.status = "ACTIVE"
        camp.status = "ACTIVE"
    elif payload.action == "END_NOW":
        cp.status = "EXPIRED"
        camp.status = "ENDED"
        if current_dt > st and current_dt < en:
            cp.ends_at = current_dt

    cp.updated_at = current_dt
    camp.updated_at = current_dt

    loc_ids = list(
        session.scalars(
            select(MarketingCampaignLocation.location_id).where(MarketingCampaignLocation.campaign_id == camp.id)
        )
    )
    locs = list(session.scalars(select(OrgLocation).where(OrgLocation.id.in_(loc_ids)))) if loc_ids else []

    session.add(
        MarketingCampaignEvent(
            public_id=f"mev_{secrets.token_hex(8)}",
            source_namespace=ns,
            campaign_id=camp.id,
            event_type="COUPON_STATUS_CHANGED",
            summary_vi=f"Đổi trạng thái voucher {cp.coupon_code} -> {payload.action}.",
            actor_user_id=current_user.id,
            created_at=current_dt,
        )
    )
    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="COMMERCE_VOUCHER_STATUS_CHANGED",
        summary_vi=f"Đổi trạng thái voucher {cp.coupon_code} -> {payload.action}.",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type="VOUCHER",
        target_id=cp.public_id,
        outcome="SUCCEEDED",
    )
    t_by_c, pmap = _load_campaign_targets_bulk(session, [int(camp.id)])
    session.commit()
    invalidate_catalog_cache(ns)
    return _serialize_admin_voucher(
        cp,
        camp,
        locations=locs,
        current_dt=current_dt,
        targets=t_by_c.get(int(camp.id), []),
        prod_map=pmap,
    )
