"""Marketing campaign service: CRUD, conflict-safe non-negative discount engine, before-during-after analytics, and causal research facts (MARKETING-62)."""

from __future__ import annotations

from collections import defaultdict
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import io
import json
from pathlib import Path
import secrets
from typing import Iterable, Sequence

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import (
    InvalidMarketingOperationError,
    LocationAccessDeniedError,
    MarketingConflictError,
    MarketingNotFoundError,
)
from app.data_pipeline.config import PipelinePaths
from app.ml.scoped import ScopedForecastRepository
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.customers.models import CustomerOrderLink, CustomerProfile
from app.modules.customers.service import SEGMENT_META_VI
from app.modules.finance.models import SaleLineCostSnapshot, SalesCustomerReturn
from app.modules.marketing.models import (
    MarketingCampaign,
    MarketingCampaignEvent,
    MarketingCampaignLocation,
    MarketingCampaignTarget,
    MarketingCoupon,
    MarketingOrderAttribution,
)
from app.modules.marketing.schemas import (
    CampaignAttributedOrderItem,
    CampaignCohortRepeatSummary,
    CampaignDailySeriesPoint,
    CampaignDemandForecastSummary,
    CampaignProfitabilitySummary,
    CampaignStatus,
    CampaignTargetInput,
    CampaignTargetView,
    CampaignWindowMetricSlice,
    CandidateRuleEvaluationItem,
    ConflictPolicy,
    CostCoverageStatus,
    CreateMarketingCampaignRequest,
    CreateMarketingCouponRequest,
    DiscountPreviewLineResult,
    DiscountPreviewRequest,
    DiscountPreviewResponse,
    ImportMarketingAttributionsRequest,
    ImportMarketingAttributionsResponse,
    MarketingCampaignDetailResponse,
    MarketingCampaignEventView,
    MarketingCampaignSummaryItem,
    MarketingCouponItem,
    MarketingFilterOptions,
    MarketingLocationOption,
    MarketingOverviewSummaryResponse,
    MarketingPermissionsContext,
    MarketingPriceAllocationFactRow,
    MarketingPriceListOption,
    MarketingProductOption,
    MarketingResearchFactsResponse,
    MarketingWorkspaceResponse,
    TransitionCampaignStatusRequest,
    UpdateMarketingCampaignRequest,
    UpdateMarketingCouponRequest,
    WindowCompleteness,
)
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.organization.service import ensure_org_baseline_for_namespace
from app.modules.products.models import (
    Product,
    ProductCategory,
    ProductPriceAudit,
    ProductPriceList,
    ProductPriceListItem,
    ProductVariant,
)
from app.modules.products.pricing import missing_price_message
from app.modules.products.repository import (
    resolve_effective_price,
    resolve_product_by_identifier,
)
from app.modules.sales.models import (
    OperationalSaleLine,
    OperationalSaleOrder,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.profiles import resolve_sales_source_profile

PROTECTED_LEGACY_NAMESPACES: frozenset[str] = frozenset(
    {"student_retail_v2_1", "default_retail"}
)

METHODOLOGY_NOTICE_VI = (
    "So sánh doanh thu, biên lợi nhuận gộp và hoàn trả Trước – Trong – Sau chỉ phản ánh biến động quan sát cùng độ dài ngày "
    "trên phạm vi cửa hàng và mặt hàng mục tiêu (không phải tác động nhân quả do có thể chịu ảnh hưởng mùa vụ, ngày lễ hoặc xu hướng chung). "
    "Ước lượng độ co giãn giá và tác động nhân quả có đối chứng được thực hiện riêng tại phân hệ nghiên cứu chuyên sâu."
)

OUTBOUND_SAFETY_NOTICE_VI = (
    "Chế độ an toàn vận hành đang bật: hệ thống chỉ quản lý điều kiện ưu đãi tại quầy và phân tích hiệu quả nội bộ, "
    "tuyệt đối không tự động gửi thư điện tử, tin nhắn hay thông báo quảng cáo ra bên ngoài tới khách hàng."
)

ALLOWED_STATUS_TRANSITIONS: dict[str, frozenset[str]] = {
    "DRAFT": frozenset({"SCHEDULED", "ACTIVE", "CANCELLED"}),
    "SCHEDULED": frozenset({"ACTIVE", "PAUSED", "CANCELLED"}),
    "ACTIVE": frozenset({"PAUSED", "ENDED", "CANCELLED"}),
    "PAUSED": frozenset({"ACTIVE", "ENDED", "CANCELLED"}),
    "ENDED": frozenset(),
    "CANCELLED": frozenset(),
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _round_vnd_int(val: Decimal) -> Decimal:
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _fmt_vnd(val: Decimal | int | None) -> str:
    if val is None:
        return "0"
    dec = val if isinstance(val, Decimal) else Decimal(int(val))
    return str(_round_vnd_int(dec))


def _fmt_dec(val: Decimal | None) -> str | None:
    if val is None:
        return None
    norm = val.normalize()
    text_val = format(norm, "f")
    if "." in text_val:
        text_val = text_val.rstrip("0").rstrip(".")
    return text_val or "0"


def _resolve_scope(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
) -> UserLocationScope:
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    return scope


def _resolve_user_names(session: Session, user_ids: Iterable[int | None]) -> dict[int, str]:
    clean_ids = sorted({uid for uid in user_ids if uid is not None})
    if not clean_ids:
        return {}
    rows = session.scalars(select(AuthUser).where(AuthUser.id.in_(clean_ids))).all()
    return {u.id: u.display_name for u in rows}


def _campaign_accessible_by_scope(
    camp: MarketingCampaign,
    scope: UserLocationScope,
) -> bool:
    if not (scope.enforced and not scope.has_all_access):
        return True
    if camp.location_scope_mode == "ALL_LOCATIONS":
        return True
    allowed = set(scope.allowed_location_ids)
    return any(cl.location_id in allowed for cl in camp.locations)


def _ensure_campaign_manageable_by_scope(
    camp: MarketingCampaign,
    scope: UserLocationScope,
) -> None:
    if not (scope.enforced and not scope.has_all_access):
        return
    if camp.location_scope_mode == "ALL_LOCATIONS":
        raise LocationAccessDeniedError(
            "Tài khoản giới hạn theo chi nhánh không được chỉnh sửa chiến dịch toàn hệ thống."
        )
    allowed = set(scope.allowed_location_ids)
    if not camp.locations or not all(cl.location_id in allowed for cl in camp.locations):
        raise LocationAccessDeniedError(
            "Chiến dịch này bao gồm điểm bán nằm ngoài phạm vi chi nhánh được phân quyền."
        )


def _resolve_channel_to_location_map(
    session: Session,
    source_namespace: str,
) -> dict[str, int]:
    rows = session.scalars(
        select(OrgChannelLocationMapping).where(
            OrgChannelLocationMapping.source_namespace == source_namespace,
            OrgChannelLocationMapping.mapping_status == "VERIFIED",
            OrgChannelLocationMapping.location_id.is_not(None),
        )
    ).all()
    return {r.legacy_channel: int(r.location_id) for r in rows if r.location_id is not None}


def _resolve_as_of_date(
    session: Session,
    *,
    source_namespace: str,
    explicit_as_of: date | None,
) -> date:
    if explicit_as_of is not None:
        return explicit_as_of
    max_op = session.scalar(
        select(func.max(OperationalSaleOrder.sale_date)).where(
            OperationalSaleOrder.source_namespace == source_namespace,
            OperationalSaleOrder.status == "CONFIRMED",
        )
    )
    max_so = session.scalar(
        select(func.max(SalesOrder.order_date)).where(
            SalesOrder.source_namespace == source_namespace,
        )
    )
    max_camp = session.scalar(
        select(func.max(MarketingCampaign.end_date)).where(
            MarketingCampaign.source_namespace == source_namespace,
        )
    )
    candidates = [d for d in (max_op, max_so, max_camp) if d is not None]
    return max(candidates) if candidates else vietnam_date(datetime.now(timezone.utc))


def _assert_code_unique_in_namespace(
    session: Session,
    *,
    source_namespace: str,
    code: str,
    exclude_campaign_id: int | None = None,
) -> None:
    camp_q = select(MarketingCampaign.id).where(
        MarketingCampaign.source_namespace == source_namespace,
        MarketingCampaign.campaign_code == code,
    )
    if exclude_campaign_id is not None:
        camp_q = camp_q.where(MarketingCampaign.id != exclude_campaign_id)
    if session.scalar(camp_q) is not None:
        raise MarketingConflictError(
            f"Mã '{code}' đã được dùng cho một chiến dịch khuyến mãi khác trong cùng không gian dữ liệu.",
            error_code="DUPLICATE_CAMPAIGN_OR_COUPON_CODE",
        )
    cpn_q = select(MarketingCoupon.id).where(
        MarketingCoupon.source_namespace == source_namespace,
        MarketingCoupon.coupon_code == code,
    )
    if session.scalar(cpn_q) is not None:
        raise MarketingConflictError(
            f"Mã '{code}' đã tồn tại trong danh sách mã ưu đãi.",
            error_code="DUPLICATE_CAMPAIGN_OR_COUPON_CODE",
        )


def _resolve_campaign_locations_for_write(
    session: Session,
    *,
    source_namespace: str,
    location_scope_mode: str,
    location_ids: Sequence[str],
    scope: UserLocationScope,
) -> list[OrgLocation]:
    if location_scope_mode == "ALL_LOCATIONS":
        if scope.enforced and not scope.has_all_access:
            raise LocationAccessDeniedError(
                "Tài khoản giới hạn theo chi nhánh chỉ được tạo chiến dịch cho các cửa hàng được cấp quyền."
            )
        return []

    clean_pub_ids: list[str] = []
    for raw in location_ids:
        c = raw.strip()
        if c and c not in clean_pub_ids:
            clean_pub_ids.append(c)
    if not clean_pub_ids:
        raise InvalidMarketingOperationError(
            "Vui lòng chọn ít nhất một cửa hàng áp dụng cho chiến dịch giới hạn theo điểm bán."
        )

    locs = session.scalars(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.public_id.in_(clean_pub_ids),
        )
    ).all()
    by_pub = {l.public_id: l for l in locs}
    resolved: list[OrgLocation] = []
    for pid in clean_pub_ids:
        loc = by_pub.get(pid)
        if loc is None:
            raise InvalidMarketingOperationError(f"Không tìm thấy điểm bán có mã '{pid}'.")
        if loc.is_system_unknown:
            raise InvalidMarketingOperationError(
                "Không thể gán chiến dịch cho nhóm đơn vị chưa xác định."
            )
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        resolved.append(loc)
    return resolved


def _resolve_campaign_targets_for_write(
    session: Session,
    *,
    source_namespace: str,
    target_scope_mode: str,
    targets: Sequence[CampaignTargetInput],
) -> list[MarketingCampaignTarget]:
    if target_scope_mode == "ALL_CATALOG":
        return []
    if not targets:
        raise InvalidMarketingOperationError(
            "Vui lòng chọn ít nhất một danh mục hoặc mặt hàng mục tiêu."
        )

    built: list[MarketingCampaignTarget] = []
    seen_keys: set[tuple[str, str]] = set()
    for t in targets:
        if target_scope_mode == "CATEGORY" and t.target_type != "CATEGORY":
            raise InvalidMarketingOperationError(
                "Chế độ mục tiêu theo danh mục chỉ chấp nhận điều kiện loại danh mục."
            )
        if target_scope_mode == "PRODUCT" and t.target_type != "PRODUCT":
            raise InvalidMarketingOperationError(
                "Chế độ mục tiêu theo mặt hàng chỉ chấp nhận điều kiện loại sản phẩm."
            )
        if t.target_type == "CATEGORY":
            cat_name = (t.category_name or "").strip()
            key = ("CATEGORY", cat_name.lower())
            if key in seen_keys:
                continue
            seen_keys.add(key)
            built.append(
                MarketingCampaignTarget(
                    public_id=_gen_id("mct"),
                    target_type="CATEGORY",
                    category_name=cat_name,
                    product_id=None,
                    variant_id=None,
                    min_quantity=int(t.min_quantity),
                    override_discount_value=t.override_discount_value,
                )
            )
        else:
            prod = resolve_product_by_identifier(
                session,
                source_namespace=source_namespace,
                product_ref=str(t.product_id),
            )
            var_id: int | None = None
            if t.variant_id:
                var_obj = session.scalar(
                    select(ProductVariant).where(
                        ProductVariant.source_namespace == source_namespace,
                        ProductVariant.product_id == prod.id,
                        ProductVariant.public_id == t.variant_id.strip(),
                    )
                )
                if var_obj is None:
                    raise InvalidMarketingOperationError(
                        f"Không tìm thấy biến thể '{t.variant_id}' thuộc sản phẩm '{prod.product_name}'."
                    )
                var_id = var_obj.id
            key = ("PRODUCT", f"{prod.id}:{var_id or 0}")
            if key in seen_keys:
                continue
            seen_keys.add(key)
            built.append(
                MarketingCampaignTarget(
                    public_id=_gen_id("mct"),
                    target_type="PRODUCT",
                    category_name=None,
                    product_id=prod.id,
                    variant_id=var_id,
                    min_quantity=int(t.min_quantity),
                    override_discount_value=t.override_discount_value,
                )
            )
    return built


def _resolve_linked_price_list(
    session: Session,
    *,
    source_namespace: str,
    price_list_public_id: str | None,
) -> ProductPriceList | None:
    if not price_list_public_id:
        return None
    pl = session.scalar(
        select(ProductPriceList).where(
            ProductPriceList.source_namespace == source_namespace,
            ProductPriceList.public_id == price_list_public_id.strip(),
        )
    )
    if pl is None:
        raise InvalidMarketingOperationError(
            "Không tìm thấy bảng giá ưu đãi được liên kết trong không gian dữ liệu hiện tại."
        )
    return pl


# ---------------------------------------------------------------------------
# Unified Order & Line Extraction (Deduplicating OperationalSaleOrder vs SalesOrder)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _UnifiedOrderLine:
    product_id: int | None
    external_product_id: str
    product_name: str
    category_name: str
    quantity: int
    gross_subtotal_vnd: Decimal
    discount_vnd: Decimal
    net_revenue_vnd: Decimal
    reversed_return_revenue_vnd: Decimal
    returned_qty: int
    cost_verified: bool
    cogs_after_returns_vnd: Decimal | None


@dataclass(frozen=True)
class _UnifiedOrderRecord:
    key: str  # "op:<id>" or "so:<id>"
    order_origin: str  # "OPERATIONAL_POS" | "HISTORICAL_IMPORT"
    operational_sale_id: int | None
    sales_order_id: int | None
    order_code: str
    order_date: date
    location_id: int | None
    location_name: str
    external_campaign_code: str | None
    external_customer_ref: str | None
    gross_subtotal_vnd: Decimal
    discount_vnd: Decimal
    reversed_return_revenue_vnd: Decimal
    net_revenue_after_returns_vnd: Decimal
    has_return: bool
    lines: tuple[_UnifiedOrderLine, ...]


def _load_unified_orders_in_range(
    session: Session,
    *,
    source_namespace: str,
    date_from: date,
    date_to: date,
    scope: UserLocationScope,
) -> list[_UnifiedOrderRecord]:
    """Load confirmed POS orders + non-duplicated historical SalesOrders within [date_from, date_to]."""
    if date_to < date_from:
        return []

    locs_by_id = {
        loc.id: loc
        for loc in session.scalars(
            select(OrgLocation).where(OrgLocation.source_namespace == source_namespace)
        ).all()
    }
    channel_to_loc = _resolve_channel_to_location_map(session, source_namespace)
    prods_by_ext = {
        p.external_product_id: p
        for p in session.scalars(
            select(Product)
            .options(selectinload(Product.category))
            .where(Product.source_namespace == source_namespace)
        ).all()
    }

    allowed_loc_ids = set(scope.allowed_location_ids) if (scope.enforced and not scope.has_all_access) else None

    # 1. Confirmed OperationalSaleOrders
    op_conds = [
        OperationalSaleOrder.source_namespace == source_namespace,
        OperationalSaleOrder.status == "CONFIRMED",
        OperationalSaleOrder.sale_date >= date_from,
        OperationalSaleOrder.sale_date <= date_to,
    ]
    if allowed_loc_ids is not None:
        op_conds.append(OperationalSaleOrder.location_id.in_(allowed_loc_ids))

    op_sales = session.scalars(
        select(OperationalSaleOrder)
        .options(selectinload(OperationalSaleOrder.lines))
        .where(*op_conds)
        .order_by(OperationalSaleOrder.sale_date.asc(), OperationalSaleOrder.id.asc())
    ).all()

    op_ids = [s.id for s in op_sales]
    linked_so_ids_all = set(
        session.scalars(
            select(OperationalSaleOrder.linked_sales_order_id).where(
                OperationalSaleOrder.source_namespace == source_namespace,
                OperationalSaleOrder.linked_sales_order_id.is_not(None),
            )
        ).all()
    )

    slcs_by_line_id: dict[int, SaleLineCostSnapshot] = {}
    returns_count_by_op_id: dict[int, int] = defaultdict(int)
    if op_ids:
        for snap in session.scalars(
            select(SaleLineCostSnapshot).where(
                SaleLineCostSnapshot.source_namespace == source_namespace,
                SaleLineCostSnapshot.operational_sale_id.in_(op_ids),
            )
        ).all():
            slcs_by_line_id[snap.operational_sale_line_id] = snap
        for ret_row in session.scalars(
            select(SalesCustomerReturn).where(
                SalesCustomerReturn.source_namespace == source_namespace,
                SalesCustomerReturn.operational_sale_id.in_(op_ids),
                SalesCustomerReturn.status == "POSTED",
            )
        ).all():
            returns_count_by_op_id[ret_row.operational_sale_id] += 1

    # CustomerOrderLink lookup for orders
    cust_ref_by_op_id: dict[int, str] = {}
    cust_ref_by_so_id: dict[int, str] = {}
    for link, prof in session.execute(
        select(CustomerOrderLink, CustomerProfile)
        .join(CustomerProfile, CustomerProfile.id == CustomerOrderLink.customer_id)
        .where(
            CustomerOrderLink.source_namespace == source_namespace,
            CustomerProfile.privacy_status == "ACTIVE",
        )
    ).all():
        if link.operational_sale_id is not None:
            cust_ref_by_op_id[link.operational_sale_id] = prof.external_customer_ref
        if link.sales_order_id is not None:
            cust_ref_by_so_id[link.sales_order_id] = prof.external_customer_ref

    records: list[_UnifiedOrderRecord] = []
    for s in op_sales:
        loc_obj = locs_by_id.get(s.location_id)
        loc_name = loc_obj.location_name if loc_obj is not None else s.sales_channel_snapshot
        u_lines: list[_UnifiedOrderLine] = []
        tot_rev_return = Decimal("0")
        for ln in sorted(s.lines, key=lambda x: (x.line_number, x.id)):
            snap = slcs_by_line_id.get(ln.id)
            rev_ret = _round_vnd_int(snap.reversed_net_revenue_amount) if snap is not None else Decimal("0")
            ret_qty = int(snap.returned_base_qty) if snap is not None else 0
            tot_rev_return += rev_ret

            cost_ok = False
            cogs_after_ret: Decimal | None = None
            if snap is not None and snap.cost_basis_status == "VERIFIED_WEIGHTED_AVG" and snap.cogs_amount_at_issue is not None:
                cost_ok = True
                restock_rev = snap.restocked_cogs_reversed_amount or Decimal("0")
                cogs_after_ret = max(Decimal("0"), _round_vnd_int(snap.cogs_amount_at_issue - restock_rev))
            elif ln.cost_basis_status_at_issue == "VERIFIED_WEIGHTED_AVG" and ln.verified_unit_cost_at_issue is not None:
                cost_ok = True
                cogs_after_ret = _round_vnd_int(Decimal(ln.issued_base_qty) * ln.verified_unit_cost_at_issue)

            line_disc = _round_vnd_int(ln.line_discount_amount + ln.allocated_order_discount_amount)
            u_lines.append(
                _UnifiedOrderLine(
                    product_id=ln.product_id,
                    external_product_id=ln.external_product_id_snapshot,
                    product_name=ln.product_name_snapshot,
                    category_name=ln.category_name_snapshot,
                    quantity=int(ln.issued_base_qty),
                    gross_subtotal_vnd=_round_vnd_int(ln.line_subtotal_amount),
                    discount_vnd=line_disc,
                    net_revenue_vnd=_round_vnd_int(ln.line_net_revenue_amount),
                    reversed_return_revenue_vnd=rev_ret,
                    returned_qty=ret_qty,
                    cost_verified=cost_ok,
                    cogs_after_returns_vnd=cogs_after_ret,
                )
            )

        ext_cust = cust_ref_by_op_id.get(s.id) or (
            s.external_customer_ref.strip() if s.external_customer_ref else None
        )
        net_after_ret = max(Decimal("0"), _round_vnd_int(s.net_revenue_amount - tot_rev_return))
        records.append(
            _UnifiedOrderRecord(
                key=f"op:{s.id}",
                order_origin="OPERATIONAL_POS",
                operational_sale_id=s.id,
                sales_order_id=s.linked_sales_order_id,
                order_code=s.sale_code,
                order_date=s.sale_date,
                location_id=s.location_id,
                location_name=loc_name,
                external_campaign_code=(
                    s.external_campaign_code.strip().upper()
                    if s.external_campaign_code and s.external_campaign_code.strip()
                    else None
                ),
                external_customer_ref=ext_cust,
                gross_subtotal_vnd=_round_vnd_int(s.subtotal_amount),
                discount_vnd=_round_vnd_int(s.total_discount_amount),
                reversed_return_revenue_vnd=tot_rev_return,
                net_revenue_after_returns_vnd=net_after_ret,
                has_return=(returns_count_by_op_id.get(s.id, 0) > 0 or tot_rev_return > Decimal("0")),
                lines=tuple(u_lines),
            )
        )

    # 2. Historical SalesOrders (excluding OperationalSaleOrder.linked_sales_order_id)
    so_conds = [
        SalesOrder.source_namespace == source_namespace,
        SalesOrder.order_date >= date_from,
        SalesOrder.order_date <= date_to,
    ]
    if scope.enforced and not scope.has_all_access:
        if scope.allowed_sales_channels:
            so_conds.append(SalesOrder.channel.in_(scope.allowed_sales_channels))
        else:
            so_conds.append(SalesOrder.id == -1)

    so_rows = session.scalars(
        select(SalesOrder)
        .options(selectinload(SalesOrder.items))
        .where(*so_conds)
        .order_by(SalesOrder.order_date.asc(), SalesOrder.id.asc())
    ).all()

    for so in so_rows:
        if so.id in linked_so_ids_all:
            continue
        mapped_loc_id = channel_to_loc.get(so.channel or "")
        if allowed_loc_ids is not None and (mapped_loc_id is None or mapped_loc_id not in allowed_loc_ids):
            continue
        loc_obj = locs_by_id.get(mapped_loc_id) if mapped_loc_id is not None else None
        loc_name = loc_obj.location_name if loc_obj is not None else (so.channel or "Kênh bán lịch sử")

        u_lines_so: list[_UnifiedOrderLine] = []
        for it in so.items:
            prod_match = prods_by_ext.get(it.product_id)
            cat_name = (
                it.category
                or (prod_match.category.name if prod_match and prod_match.category else None)
                or "Chưa phân loại"
            )
            ln_rev = _round_vnd_int(it.line_revenue)
            u_lines_so.append(
                _UnifiedOrderLine(
                    product_id=prod_match.id if prod_match is not None else None,
                    external_product_id=it.product_id,
                    product_name=it.product_name,
                    category_name=cat_name,
                    quantity=int(it.quantity),
                    gross_subtotal_vnd=ln_rev,
                    discount_vnd=Decimal("0"),
                    net_revenue_vnd=ln_rev,
                    reversed_return_revenue_vnd=Decimal("0"),
                    returned_qty=0,
                    cost_verified=False,
                    cogs_after_returns_vnd=None,
                )
            )
        gross_so = _round_vnd_int(so.total_revenue)
        records.append(
            _UnifiedOrderRecord(
                key=f"so:{so.id}",
                order_origin="HISTORICAL_IMPORT",
                operational_sale_id=None,
                sales_order_id=so.id,
                order_code=so.external_order_id,
                order_date=so.order_date,
                location_id=mapped_loc_id,
                location_name=loc_name,
                external_campaign_code=None,
                external_customer_ref=cust_ref_by_so_id.get(so.id),
                gross_subtotal_vnd=gross_so,
                discount_vnd=Decimal("0"),
                reversed_return_revenue_vnd=Decimal("0"),
                net_revenue_after_returns_vnd=gross_so,
                has_return=False,
                lines=tuple(u_lines_so),
            )
        )

    return records


def _order_matches_campaign_exposure_scope(
    order: _UnifiedOrderRecord,
    *,
    campaign: MarketingCampaign,
    camp_loc_ids: set[int],
    target_categories_lower: set[str],
    target_product_ids: set[int],
) -> tuple[bool, int, Decimal]:
    """Return (matches_scope, eligible_units, eligible_net_revenue_after_returns_vnd)."""
    if campaign.location_scope_mode == "SELECTED_LOCATIONS":
        if order.location_id is None or order.location_id not in camp_loc_ids:
            return False, 0, Decimal("0")

    if campaign.target_scope_mode == "ALL_CATALOG":
        tot_units = sum(ln.quantity - ln.returned_qty for ln in order.lines)
        return True, max(0, tot_units), order.net_revenue_after_returns_vnd

    matched_units = 0
    matched_net = Decimal("0")
    matched_any = False
    for ln in order.lines:
        is_hit = False
        if campaign.target_scope_mode == "CATEGORY":
            if ln.category_name.strip().lower() in target_categories_lower:
                is_hit = True
        elif campaign.target_scope_mode == "PRODUCT":
            if ln.product_id is not None and ln.product_id in target_product_ids:
                is_hit = True
        if is_hit:
            matched_any = True
            matched_units += max(0, ln.quantity - ln.returned_qty)
            matched_net += max(Decimal("0"), ln.net_revenue_vnd - ln.reversed_return_revenue_vnd)
    return matched_any, matched_units, matched_net


def _build_campaign_codes_set(campaign: MarketingCampaign) -> set[str]:
    codes = {campaign.campaign_code.upper()}
    for cpn in campaign.coupons:
        codes.add(cpn.coupon_code.upper())
    return codes


# ---------------------------------------------------------------------------
# Transactional POS Redemption Hook (called from confirm_operational_sale)
# ---------------------------------------------------------------------------


def record_operational_sale_campaign_redemption_in_tx(
    session: Session,
    *,
    source_namespace: str,
    sale: OperationalSaleOrder,
    actor_user_id: int | None,
    data_classification: str,
) -> None:
    """Validate and record redemption if sale.external_campaign_code matches a governed campaign or coupon.

    Ad-hoc external codes that do not exist in marketing_campaigns/marketing_coupons remain backward-compatible.
    """
    if not sale.external_campaign_code or not sale.external_campaign_code.strip():
        return
    code = sale.external_campaign_code.strip().upper()

    # Check coupon first, then campaign_code, acquiring row-level FOR UPDATE locks
    coupon = session.scalar(
        select(MarketingCoupon)
        .where(
            MarketingCoupon.source_namespace == source_namespace,
            MarketingCoupon.coupon_code == code,
        )
        .with_for_update()
    )
    if coupon is not None:
        campaign = session.scalar(
            select(MarketingCampaign)
            .options(selectinload(MarketingCampaign.locations))
            .where(MarketingCampaign.id == coupon.campaign_id)
            .with_for_update()
        )
    else:
        campaign = session.scalar(
            select(MarketingCampaign)
            .options(selectinload(MarketingCampaign.locations))
            .where(
                MarketingCampaign.source_namespace == source_namespace,
                MarketingCampaign.campaign_code == code,
            )
            .with_for_update()
        )

    if campaign is None:
        # Unmanaged external reference string: preserve SALES-30 backward compatibility
        return

    # Idempotent check if already attributed
    existing = session.scalar(
        select(MarketingOrderAttribution).where(
            MarketingOrderAttribution.campaign_id == campaign.id,
            MarketingOrderAttribution.operational_sale_id == sale.id,
        )
    )
    if existing is not None:
        return

    if campaign.status != "ACTIVE":
        raise MarketingConflictError(
            f"Chiến dịch '{campaign.campaign_code}' hiện đang ở trạng thái {campaign.status}, không thể áp dụng chốt đơn mới.",
            error_code="CAMPAIGN_NOT_ACTIVE",
        )
    if sale.sale_date < campaign.start_date or sale.sale_date > campaign.end_date:
        raise MarketingConflictError(
            f"Ngày bán ({sale.sale_date.isoformat()}) nằm ngoài thời hạn hiệu lực của chiến dịch '{campaign.campaign_code}'.",
            error_code="CAMPAIGN_OUT_OF_SCHEDULE",
        )
    if campaign.location_scope_mode == "SELECTED_LOCATIONS":
        allowed_locs = {cl.location_id for cl in campaign.locations}
        if sale.location_id not in allowed_locs:
            raise MarketingConflictError(
                f"Chiến dịch '{campaign.campaign_code}' không áp dụng tại cửa hàng của đơn bán này.",
                error_code="CAMPAIGN_LOCATION_INELIGIBLE",
            )
    if coupon is not None:
        if coupon.status != "ACTIVE":
            raise MarketingConflictError(
                f"Mã ưu đãi '{coupon.coupon_code}' hiện không còn hiệu lực sử dụng.",
                error_code="COUPON_NOT_ACTIVE",
            )
        if coupon.max_redemptions is not None and coupon.redeemed_count >= coupon.max_redemptions:
            raise MarketingConflictError(
                f"Mã ưu đãi '{coupon.coupon_code}' đã hết số lượt sử dụng tối đa ({coupon.max_redemptions} lượt).",
                error_code="COUPON_USAGE_LIMIT_EXCEEDED",
            )

    eff_min_sub = max(
        campaign.min_order_subtotal_vnd,
        coupon.min_order_subtotal_vnd if (coupon and coupon.min_order_subtotal_vnd is not None) else Decimal("0"),
    )
    if sale.subtotal_amount < eff_min_sub:
        raise MarketingConflictError(
            f"Giá trị tiền hàng chưa đạt mức tối thiểu ({_fmt_vnd(eff_min_sub)} VND) để áp dụng '{code}'.",
            error_code="CAMPAIGN_MIN_SUBTOTAL_NOT_MET",
        )

    if campaign.usage_limit_total is not None and campaign.redeemed_orders_count >= campaign.usage_limit_total:
        raise MarketingConflictError(
            f"Chiến dịch '{campaign.campaign_code}' đã đạt trần tổng số đơn áp dụng ({campaign.usage_limit_total} đơn).",
            error_code="CAMPAIGN_USAGE_LIMIT_EXCEEDED",
        )

    ext_cust = sale.external_customer_ref.strip() if sale.external_customer_ref else None
    eff_cust_limit = (
        min(
            x
            for x in (
                campaign.per_customer_limit,
                coupon.per_customer_limit if coupon is not None else None,
            )
            if x is not None
        )
        if (campaign.per_customer_limit is not None or (coupon is not None and coupon.per_customer_limit is not None))
        else None
    )
    if eff_cust_limit is not None:
        if not ext_cust:
            raise MarketingConflictError(
                f"Chương trình '{code}' giới hạn lượt dùng theo từng khách hàng nên cần chọn mã khách hàng định danh.",
                error_code="CAMPAIGN_CUSTOMER_REQUIRED",
            )
        used_by_cust = int(
            session.scalar(
                select(func.count(MarketingOrderAttribution.id)).where(
                    MarketingOrderAttribution.campaign_id == campaign.id,
                    MarketingOrderAttribution.external_customer_ref == ext_cust,
                )
            )
            or 0
        )
        if used_by_cust >= eff_cust_limit:
            raise MarketingConflictError(
                f"Khách hàng '{ext_cust}' đã dùng hết {eff_cust_limit} lượt ưu đãi của chương trình '{code}'.",
                error_code="CAMPAIGN_PER_CUSTOMER_LIMIT_EXCEEDED",
            )

    attributed_disc = min(_round_vnd_int(sale.subtotal_amount), _round_vnd_int(sale.total_discount_amount))
    if campaign.budget_cap_vnd is not None:
        spent_so_far = Decimal(
            session.scalar(
                select(func.coalesce(func.sum(MarketingOrderAttribution.attributed_discount_vnd), 0)).where(
                    MarketingOrderAttribution.campaign_id == campaign.id
                )
            )
            or 0
        )
        if spent_so_far + attributed_disc > campaign.budget_cap_vnd:
            raise MarketingConflictError(
                f"Ngân sách giảm giá của chiến dịch '{campaign.campaign_code}' không đủ cho đơn hàng này.",
                error_code="CAMPAIGN_BUDGET_EXCEEDED",
            )

    campaign.redeemed_orders_count = int(campaign.redeemed_orders_count) + 1
    if coupon is not None:
        coupon.redeemed_count = int(coupon.redeemed_count) + 1

    session.add(
        MarketingOrderAttribution(
            public_id=_gen_id("mka"),
            source_namespace=source_namespace,
            campaign_id=campaign.id,
            coupon_id=coupon.id if coupon is not None else None,
            operational_sale_id=sale.id,
            sales_order_id=sale.linked_sales_order_id,
            location_id=sale.location_id,
            order_date=sale.sale_date,
            external_customer_ref=ext_cust,
            gross_subtotal_vnd=_round_vnd_int(sale.subtotal_amount),
            attributed_discount_vnd=attributed_disc,
            net_revenue_vnd=_round_vnd_int(sale.net_revenue_amount),
            attribution_source="POS_COUPON_REDEMPTION" if coupon is not None else "POS_CAMPAIGN_CODE",
            idempotency_key=f"pos:{sale.public_id}:{campaign.public_id}",
            provenance_note=f"Áp dụng mã {code} khi xác nhận đơn {sale.sale_code}",
            data_classification=data_classification,
            created_by_user_id=actor_user_id,
        )
    )
    session.add(
        MarketingCampaignEvent(
            public_id=_gen_id("mke"),
            source_namespace=source_namespace,
            campaign_id=campaign.id,
            event_type="REDEMPTION_RECORDED",
            summary_vi=(
                f"Ghi nhận đơn {sale.sale_code} áp dụng mã '{code}' "
                f"(chiết khấu {_fmt_vnd(attributed_disc)} ₫)."
            ),
            actor_user_id=actor_user_id,
        )
    )


# ---------------------------------------------------------------------------
# Deterministic Discount & Conflict Preview Engine
# ---------------------------------------------------------------------------


@dataclass
class _EvaluatedCandidate:
    campaign: MarketingCampaign
    coupon: MarketingCoupon | None
    eligible: bool
    reason_vi: str
    candidate_discount_vnd: Decimal
    line_discounts: list[Decimal]


def preview_marketing_discount(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: DiscountPreviewRequest,
) -> DiscountPreviewResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == ns,
            OrgLocation.public_id == payload.location_id,
        )
    )
    if loc is None or loc.is_system_unknown:
        raise InvalidMarketingOperationError("Không tìm thấy cửa hàng cụ thể để mô phỏng ưu đãi.")
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    verified_mapping = session.scalar(
        select(OrgChannelLocationMapping)
        .where(
            OrgChannelLocationMapping.source_namespace == ns,
            OrgChannelLocationMapping.location_id == loc.id,
            OrgChannelLocationMapping.mapping_status == "VERIFIED",
        )
        .order_by(OrgChannelLocationMapping.id.asc())
        .limit(1)
    )
    sales_channel = verified_mapping.legacy_channel if verified_mapping is not None else loc.location_name

    # Resolve optional customer segment if external_customer_ref is provided
    customer_segment_code: str | None = None
    if payload.external_customer_ref:
        prof = session.scalar(
            select(CustomerProfile).where(
                CustomerProfile.source_namespace == ns,
                CustomerProfile.external_customer_ref == payload.external_customer_ref,
                CustomerProfile.privacy_status == "ACTIVE",
            )
        )
        if prof is not None:
            # Lightweight customer segment check based on order count & recency
            links_cnt = int(
                session.scalar(
                    select(func.count(CustomerOrderLink.id)).where(
                        CustomerOrderLink.source_namespace == ns,
                        CustomerOrderLink.customer_id == prof.id,
                    )
                )
                or 0
            )
            if links_cnt >= 4:
                customer_segment_code = "CHAMPIONS"
            elif links_cnt >= 2:
                customer_segment_code = "LOYAL"
            elif links_cnt == 1:
                customer_segment_code = "NEW_PROMISING"

    # Build cart lines with PRODUCT-57 effective prices
    cart_lines: list[dict[str, object]] = []
    for idx, ln in enumerate(payload.lines, start=1):
        prod = resolve_product_by_identifier(
            session,
            source_namespace=ns,
            product_ref=str(ln.product_id),
        )
        var_obj: ProductVariant | None = None
        if ln.variant_id:
            var_obj = session.scalar(
                select(ProductVariant).where(
                    ProductVariant.source_namespace == ns,
                    ProductVariant.product_id == prod.id,
                    ProductVariant.public_id == ln.variant_id,
                )
            )
            if var_obj is None:
                raise InvalidMarketingOperationError(
                    f"Không tìm thấy biến thể '{ln.variant_id}' thuộc sản phẩm '{prod.product_name}'."
                )

        eff_price = resolve_effective_price(
            session,
            source_namespace=ns,
            product_ref=prod.public_id,
            effective_on=payload.sale_date,
            channel=sales_channel,
            location_id=loc.public_id,
            variant_id=var_obj.public_id if var_obj is not None else None,
            current_user=None,
        )
        if eff_price.resolved_price is None and ln.unit_price_override_vnd is None:
            raise InvalidMarketingOperationError(missing_price_message(prod, var_obj))
        cat_unit_price = _round_vnd_int(Decimal(eff_price.resolved_price or ln.unit_price_override_vnd or 0))
        if ln.unit_price_override_vnd is not None:
            unit_price = _round_vnd_int(ln.unit_price_override_vnd)
            price_source = "MANUAL_OVERRIDE"
        else:
            unit_price = cat_unit_price
            price_source = eff_price.price_source

        qty = int(ln.quantity)
        gross_line = Decimal(qty) * unit_price
        cat_name = prod.category.name if prod.category is not None else "Chưa phân loại"
        cart_lines.append(
            {
                "line_number": idx,
                "product": prod,
                "variant": var_obj,
                "category_name": cat_name,
                "quantity": qty,
                "catalog_unit_price": cat_unit_price,
                "effective_unit_price": unit_price,
                "price_source": price_source,
                "gross_line": gross_line,
            }
        )

    gross_subtotal = sum((Decimal(r["gross_line"]) for r in cart_lines), Decimal("0"))

    # Load all campaigns in namespace to match explicit promo_codes + auto-active rules
    all_campaigns = session.scalars(
        select(MarketingCampaign)
        .options(
            selectinload(MarketingCampaign.locations),
            selectinload(MarketingCampaign.targets),
            selectinload(MarketingCampaign.coupons),
        )
        .where(MarketingCampaign.source_namespace == ns)
        .order_by(MarketingCampaign.priority_rank.asc(), MarketingCampaign.campaign_code.asc())
    ).all()

    camp_by_code = {c.campaign_code.upper(): c for c in all_campaigns}
    coupon_by_code: dict[str, tuple[MarketingCampaign, MarketingCoupon]] = {}
    for c in all_campaigns:
        for cpn in c.coupons:
            coupon_by_code[cpn.coupon_code.upper()] = (c, cpn)

    candidate_pairs: list[tuple[MarketingCampaign, MarketingCoupon | None, bool]] = []
    seen_camp_ids: set[int] = set()

    for code in payload.promo_codes:
        if code in coupon_by_code:
            camp, cpn = coupon_by_code[code]
            if camp.id not in seen_camp_ids:
                seen_camp_ids.add(camp.id)
                candidate_pairs.append((camp, cpn, True))
        elif code in camp_by_code:
            camp = camp_by_code[code]
            if camp.id not in seen_camp_ids:
                seen_camp_ids.add(camp.id)
                candidate_pairs.append((camp, None, True))
        else:
            raise MarketingNotFoundError(
                f"Mã ưu đãi hoặc chiến dịch '{code}' không tồn tại trong không gian dữ liệu hiện tại."
            )

    if payload.include_auto_active_campaigns:
        for camp in all_campaigns:
            if camp.id in seen_camp_ids:
                continue
            if camp.status not in ("ACTIVE", "SCHEDULED"):
                continue
            if camp.start_date <= payload.sale_date <= camp.end_date and not camp.coupons:
                if _campaign_accessible_by_scope(camp, scope):
                    seen_camp_ids.add(camp.id)
                    candidate_pairs.append((camp, None, False))

    # Preload linked price list items for PRICE_LIST_PROMO campaigns
    pl_ids = [c.linked_price_list_id for c, _, _ in candidate_pairs if c.linked_price_list_id is not None]
    pl_items_by_pl_prod: dict[tuple[int, int], Decimal] = {}
    if pl_ids:
        for pli in session.scalars(
            select(ProductPriceListItem).where(
                ProductPriceListItem.source_namespace == ns,
                ProductPriceListItem.price_list_id.in_(pl_ids),
                ProductPriceListItem.effective_from <= payload.sale_date,
                or_(
                    ProductPriceListItem.effective_to.is_(None),
                    ProductPriceListItem.effective_to >= payload.sale_date,
                ),
            )
        ).all():
            pl_items_by_pl_prod[(pli.price_list_id, pli.product_id)] = _round_vnd_int(pli.unit_price)

    evaluated: list[_EvaluatedCandidate] = []
    any_capped = False

    for camp, cpn, is_explicit in candidate_pairs:
        zeros = [Decimal("0")] * len(cart_lines)
        if camp.status not in ("ACTIVE", "SCHEDULED"):
            evaluated.append(
                _EvaluatedCandidate(
                    camp,
                    cpn,
                    False,
                    f"Chiến dịch đang ở trạng thái {camp.status}, không áp dụng chiết khấu.",
                    Decimal("0"),
                    zeros,
                )
            )
            continue
        if camp.status == "SCHEDULED" and payload.sale_date < camp.start_date:
            evaluated.append(
                _EvaluatedCandidate(
                    camp,
                    cpn,
                    False,
                    f"Chiến dịch chưa đến ngày bắt đầu ({camp.start_date.isoformat()}).",
                    Decimal("0"),
                    zeros,
                )
            )
            continue
        if payload.sale_date < camp.start_date or payload.sale_date > camp.end_date:
            evaluated.append(
                _EvaluatedCandidate(
                    camp,
                    cpn,
                    False,
                    f"Ngày giao dịch nằm ngoài kỳ áp dụng ({camp.start_date.isoformat()} – {camp.end_date.isoformat()}).",
                    Decimal("0"),
                    zeros,
                )
            )
            continue
        if camp.location_scope_mode == "SELECTED_LOCATIONS":
            allowed_loc_ids = {cl.location_id for cl in camp.locations}
            if loc.id not in allowed_loc_ids:
                evaluated.append(
                    _EvaluatedCandidate(
                        camp,
                        cpn,
                        False,
                        "Cửa hàng đã chọn không nằm trong danh sách điểm bán áp dụng chiến dịch.",
                        Decimal("0"),
                        zeros,
                    )
                )
                continue
        if cpn is not None:
            if cpn.status != "ACTIVE":
                evaluated.append(
                    _EvaluatedCandidate(
                        camp,
                        cpn,
                        False,
                        f"Mã ưu đãi '{cpn.coupon_code}' đã bị vô hiệu hóa hoặc hết hạn.",
                        Decimal("0"),
                        zeros,
                    )
                )
                continue
            if cpn.max_redemptions is not None and cpn.redeemed_count >= cpn.max_redemptions:
                evaluated.append(
                    _EvaluatedCandidate(
                        camp,
                        cpn,
                        False,
                        f"Mã ưu đãi '{cpn.coupon_code}' đã dùng hết tối đa {cpn.max_redemptions} lượt.",
                        Decimal("0"),
                        zeros,
                    )
                )
                continue
        if camp.usage_limit_total is not None and camp.redeemed_orders_count >= camp.usage_limit_total:
            evaluated.append(
                _EvaluatedCandidate(
                    camp,
                    cpn,
                    False,
                    f"Chiến dịch đã đạt trần {camp.usage_limit_total} đơn áp dụng.",
                    Decimal("0"),
                    zeros,
                )
            )
            continue
        if camp.target_customer_segment:
            if customer_segment_code != camp.target_customer_segment:
                evaluated.append(
                    _EvaluatedCandidate(
                        camp,
                        cpn,
                        False,
                        f"Yêu cầu khách hàng thuộc phân nhóm mục tiêu ({camp.target_customer_segment}).",
                        Decimal("0"),
                        zeros,
                    )
                )
                continue

        eff_cust_lim = (
            min(
                x
                for x in (
                    camp.per_customer_limit,
                    cpn.per_customer_limit if cpn is not None else None,
                )
                if x is not None
            )
            if (camp.per_customer_limit is not None or (cpn is not None and cpn.per_customer_limit is not None))
            else None
        )
        if eff_cust_lim is not None:
            if not payload.external_customer_ref:
                evaluated.append(
                    _EvaluatedCandidate(
                        camp,
                        cpn,
                        False,
                        "Chương trình giới hạn lượt dùng mỗi khách nên cần nhập mã khách hàng.",
                        Decimal("0"),
                        zeros,
                    )
                )
                continue
            cust_used = int(
                session.scalar(
                    select(func.count(MarketingOrderAttribution.id)).where(
                        MarketingOrderAttribution.campaign_id == camp.id,
                        MarketingOrderAttribution.external_customer_ref == payload.external_customer_ref,
                    )
                )
                or 0
            )
            if cust_used >= eff_cust_lim:
                evaluated.append(
                    _EvaluatedCandidate(
                        camp,
                        cpn,
                        False,
                        f"Khách hàng đã sử dụng tối đa {eff_cust_lim} lượt của chương trình này.",
                        Decimal("0"),
                        zeros,
                    )
                )
                continue

        min_sub = max(
            camp.min_order_subtotal_vnd,
            cpn.min_order_subtotal_vnd if (cpn and cpn.min_order_subtotal_vnd is not None) else Decimal("0"),
        )
        if gross_subtotal < min_sub:
            evaluated.append(
                _EvaluatedCandidate(
                    camp,
                    cpn,
                    False,
                    f"Tổng tiền giỏ hàng ({_fmt_vnd(gross_subtotal)} ₫) chưa đạt ngưỡng tối thiểu {_fmt_vnd(min_sub)} ₫.",
                    Decimal("0"),
                    zeros,
                )
            )
            continue

        # Match eligible lines
        eligible_indices: list[int] = []
        line_override_map: dict[int, Decimal | None] = {}
        if camp.target_scope_mode == "ALL_CATALOG":
            eligible_indices = list(range(len(cart_lines)))
        else:
            cat_rules = {
                (t.category_name or "").strip().lower(): t
                for t in camp.targets
                if t.target_type == "CATEGORY" and t.category_name
            }
            prod_rules = {
                t.product_id: t
                for t in camp.targets
                if t.target_type == "PRODUCT" and t.product_id is not None
            }
            for idx, r in enumerate(cart_lines):
                prod_obj: Product = r["product"]  # type: ignore[assignment]
                qty = int(r["quantity"])  # type: ignore[arg-type]
                if camp.target_scope_mode == "CATEGORY":
                    rule = cat_rules.get(str(r["category_name"]).strip().lower())
                    if rule is not None and qty >= rule.min_quantity:
                        eligible_indices.append(idx)
                        line_override_map[idx] = rule.override_discount_value
                elif camp.target_scope_mode == "PRODUCT":
                    rule = prod_rules.get(prod_obj.id)
                    if rule is not None and qty >= rule.min_quantity:
                        eligible_indices.append(idx)
                        line_override_map[idx] = rule.override_discount_value

        if not eligible_indices:
            evaluated.append(
                _EvaluatedCandidate(
                    camp,
                    cpn,
                    False,
                    "Giỏ hàng chưa có mặt hàng hoặc số lượng tối thiểu thuộc phạm vi ưu đãi.",
                    Decimal("0"),
                    zeros,
                )
            )
            continue

        eligible_gross = sum((Decimal(cart_lines[i]["gross_line"]) for i in eligible_indices), Decimal("0"))
        if eligible_gross <= Decimal("0"):
            evaluated.append(
                _EvaluatedCandidate(
                    camp,
                    cpn,
                    False,
                    "Giá trị hàng đủ điều kiện bằng 0 ₫ nên không phát sinh chiết khấu.",
                    Decimal("0"),
                    zeros,
                )
            )
            continue

        # Compute line-level candidate discounts before order caps
        raw_line_discs = [Decimal("0")] * len(cart_lines)
        if camp.campaign_type == "PERCENT_DISCOUNT":
            for i in eligible_indices:
                pct = line_override_map.get(i)
                eff_pct = pct if pct is not None else camp.discount_value
                eff_pct = min(Decimal("100"), max(Decimal("0"), eff_pct))
                g = Decimal(cart_lines[i]["gross_line"])
                raw_line_discs[i] = min(g, _round_vnd_int(g * eff_pct / Decimal("100")))
        elif camp.campaign_type in ("FIXED_AMOUNT_DISCOUNT", "THRESHOLD_ORDER_DISCOUNT"):
            target_pool = min(eligible_gross, _round_vnd_int(camp.discount_value))
            if target_pool < _round_vnd_int(camp.discount_value):
                any_capped = True
            allocated = Decimal("0")
            for pos, i in enumerate(eligible_indices):
                g = Decimal(cart_lines[i]["gross_line"])
                if pos == len(eligible_indices) - 1:
                    share = max(Decimal("0"), min(g, target_pool - allocated))
                else:
                    share = min(g, _round_vnd_int(target_pool * g / eligible_gross))
                raw_line_discs[i] = share
                allocated += share
        elif camp.campaign_type == "PRICE_LIST_PROMO" and camp.linked_price_list_id is not None:
            for i in eligible_indices:
                prod_obj = cart_lines[i]["product"]  # type: ignore[assignment]
                promo_unit = pl_items_by_pl_prod.get((camp.linked_price_list_id, prod_obj.id))
                curr_unit = Decimal(cart_lines[i]["effective_unit_price"])
                qty = int(cart_lines[i]["quantity"])  # type: ignore[arg-type]
                if promo_unit is not None and promo_unit < curr_unit:
                    raw_line_discs[i] = min(
                        Decimal(cart_lines[i]["gross_line"]),
                        Decimal(qty) * (curr_unit - promo_unit),
                    )

        cand_total = sum(raw_line_discs, Decimal("0"))

        # Enforce max_discount_amount_vnd & remaining budget_cap_vnd
        cap_limit: Decimal | None = camp.max_discount_amount_vnd
        if camp.budget_cap_vnd is not None:
            spent = Decimal(
                session.scalar(
                    select(func.coalesce(func.sum(MarketingOrderAttribution.attributed_discount_vnd), 0)).where(
                        MarketingOrderAttribution.campaign_id == camp.id
                    )
                )
                or 0
            )
            rem_budget = max(Decimal("0"), _round_vnd_int(camp.budget_cap_vnd - spent))
            cap_limit = min(cap_limit, rem_budget) if cap_limit is not None else rem_budget

        if cap_limit is not None and cand_total > cap_limit:
            any_capped = True
            if cap_limit <= Decimal("0"):
                evaluated.append(
                    _EvaluatedCandidate(
                        camp,
                        cpn,
                        False,
                        "Ngân sách tối đa của chiến dịch đã sử dụng hết.",
                        Decimal("0"),
                        zeros,
                    )
                )
                continue
            scaled = [Decimal("0")] * len(cart_lines)
            pos_indices = [i for i, d in enumerate(raw_line_discs) if d > Decimal("0")]
            alloc_c = Decimal("0")
            for pos, i in enumerate(pos_indices):
                g = Decimal(cart_lines[i]["gross_line"])
                if pos == len(pos_indices) - 1:
                    sh = max(Decimal("0"), min(g, cap_limit - alloc_c))
                else:
                    sh = min(g, _round_vnd_int(cap_limit * raw_line_discs[i] / cand_total))
                scaled[i] = sh
                alloc_c += sh
            raw_line_discs = scaled
            cand_total = sum(raw_line_discs, Decimal("0"))

        if cand_total <= Decimal("0"):
            evaluated.append(
                _EvaluatedCandidate(
                    camp,
                    cpn,
                    False,
                    "Mức giảm giá tính được bằng 0 ₫ trên đơn giá hiện hành.",
                    Decimal("0"),
                    zeros,
                )
            )
            continue

        evaluated.append(
            _EvaluatedCandidate(
                camp,
                cpn,
                True,
                "Đủ điều kiện áp dụng.",
                cand_total,
                raw_line_discs,
            )
        )

    # Resolve conflicts among eligible candidates
    eligible_cands = [e for e in evaluated if e.eligible]
    applied_map: dict[int, list[Decimal]] = {}
    effective_policy: ConflictPolicy = payload.stacking_override_mode or "BEST_DISCOUNT_WINS"

    if eligible_cands:
        if payload.stacking_override_mode == "EXCLUSIVE_NO_STACK":
            effective_policy = "EXCLUSIVE_NO_STACK"
            winner = sorted(
                eligible_cands,
                key=lambda e: (e.campaign.priority_rank, -e.candidate_discount_vnd, e.campaign.campaign_code),
            )[0]
            applied_map[winner.campaign.id] = list(winner.line_discounts)
        elif payload.stacking_override_mode == "BEST_DISCOUNT_WINS":
            effective_policy = "BEST_DISCOUNT_WINS"
            winner = sorted(
                eligible_cands,
                key=lambda e: (-e.candidate_discount_vnd, e.campaign.priority_rank, e.campaign.campaign_code),
            )[0]
            applied_map[winner.campaign.id] = list(winner.line_discounts)
        elif payload.stacking_override_mode == "STACKABLE_CAPPED":
            effective_policy = "STACKABLE_CAPPED"
            ordered = sorted(
                eligible_cands,
                key=lambda e: (e.campaign.priority_rank, e.campaign.campaign_code),
            )
            stack_cap_pct = min((e.campaign.max_stack_discount_pct for e in ordered), default=Decimal("50"))
            order_cap_vnd = min(gross_subtotal, _round_vnd_int(gross_subtotal * stack_cap_pct / Decimal("100")))
            rem_line_cap = [
                min(
                    Decimal(cart_lines[i]["gross_line"]),
                    _round_vnd_int(Decimal(cart_lines[i]["gross_line"]) * stack_cap_pct / Decimal("100")),
                )
                for i in range(len(cart_lines))
            ]
            rem_order_cap = order_cap_vnd
            for e in ordered:
                if rem_order_cap <= Decimal("0"):
                    any_capped = True
                    break
                act_lines = [Decimal("0")] * len(cart_lines)
                for i in range(len(cart_lines)):
                    if e.line_discounts[i] <= Decimal("0"):
                        continue
                    grant = min(e.line_discounts[i], rem_line_cap[i], rem_order_cap)
                    if grant < e.line_discounts[i]:
                        any_capped = True
                    act_lines[i] = grant
                    rem_line_cap[i] -= grant
                    rem_order_cap -= grant
                if sum(act_lines, Decimal("0")) > Decimal("0"):
                    applied_map[e.campaign.id] = act_lines
        else:
            # Automatic governed policy resolution
            best_single = sorted(
                eligible_cands,
                key=lambda e: (-e.candidate_discount_vnd, e.campaign.priority_rank, e.campaign.campaign_code),
            )[0]
            stackables = [
                e for e in eligible_cands if e.campaign.conflict_policy == "STACKABLE_CAPPED"
            ]
            if len(stackables) >= 2:
                ordered_st = sorted(
                    stackables,
                    key=lambda e: (e.campaign.priority_rank, e.campaign.campaign_code),
                )
                st_pct = min((e.campaign.max_stack_discount_pct for e in ordered_st), default=Decimal("50"))
                st_order_cap = min(gross_subtotal, _round_vnd_int(gross_subtotal * st_pct / Decimal("100")))
                rem_l = [
                    min(
                        Decimal(cart_lines[i]["gross_line"]),
                        _round_vnd_int(Decimal(cart_lines[i]["gross_line"]) * st_pct / Decimal("100")),
                    )
                    for i in range(len(cart_lines))
                ]
                rem_o = st_order_cap
                st_map: dict[int, list[Decimal]] = {}
                st_capped = False
                for e in ordered_st:
                    if rem_o <= Decimal("0"):
                        st_capped = True
                        break
                    act = [Decimal("0")] * len(cart_lines)
                    for i in range(len(cart_lines)):
                        if e.line_discounts[i] <= Decimal("0"):
                            continue
                        gr = min(e.line_discounts[i], rem_l[i], rem_o)
                        if gr < e.line_discounts[i]:
                            st_capped = True
                        act[i] = gr
                        rem_l[i] -= gr
                        rem_o -= gr
                    if sum(act, Decimal("0")) > Decimal("0"):
                        st_map[e.campaign.id] = act
                st_total = sum((sum(v, Decimal("0")) for v in st_map.values()), Decimal("0"))
                if st_total > best_single.candidate_discount_vnd:
                    effective_policy = "STACKABLE_CAPPED"
                    applied_map = st_map
                    if st_capped:
                        any_capped = True
                else:
                    effective_policy = (
                        "EXCLUSIVE_NO_STACK"
                        if best_single.campaign.conflict_policy == "EXCLUSIVE_NO_STACK"
                        else "BEST_DISCOUNT_WINS"
                    )
                    applied_map[best_single.campaign.id] = list(best_single.line_discounts)
            else:
                effective_policy = (
                    "EXCLUSIVE_NO_STACK"
                    if best_single.campaign.conflict_policy == "EXCLUSIVE_NO_STACK"
                    else "BEST_DISCOUNT_WINS"
                )
                applied_map[best_single.campaign.id] = list(best_single.line_discounts)

    # Final non-negative line reconciliation
    final_line_discounts = [Decimal("0")] * len(cart_lines)
    line_applied_codes: list[list[str]] = [[] for _ in cart_lines]
    applied_codes_ordered: list[str] = []
    recommended_pos_code: str | None = None

    eval_items: list[CandidateRuleEvaluationItem] = []
    for e in evaluated:
        act_lines = applied_map.get(e.campaign.id)
        if not e.eligible:
            eval_items.append(
                CandidateRuleEvaluationItem(
                    campaign_id=e.campaign.public_id,
                    campaign_code=e.campaign.campaign_code,
                    campaign_name=e.campaign.campaign_name,
                    matched_coupon_code=e.coupon.coupon_code if e.coupon else None,
                    campaign_type=e.campaign.campaign_type,  # type: ignore[arg-type]
                    conflict_policy=e.campaign.conflict_policy,  # type: ignore[arg-type]
                    priority_rank=e.campaign.priority_rank,
                    outcome="INELIGIBLE",
                    candidate_discount_vnd=_fmt_vnd(e.candidate_discount_vnd),
                    applied_discount_vnd="0",
                    reason_vi=e.reason_vi,
                )
            )
        elif act_lines is not None and sum(act_lines, Decimal("0")) > Decimal("0"):
            app_amt = sum(act_lines, Decimal("0"))
            code_ref = e.coupon.coupon_code if e.coupon else e.campaign.campaign_code
            if recommended_pos_code is None:
                recommended_pos_code = code_ref
            if e.campaign.campaign_code not in applied_codes_ordered:
                applied_codes_ordered.append(e.campaign.campaign_code)
            for i, d in enumerate(act_lines):
                if d > Decimal("0"):
                    final_line_discounts[i] += d
                    line_applied_codes[i].append(e.campaign.campaign_code)
            reason = (
                "Được chọn áp dụng (mức ưu đãi tốt nhất, không cộng dồn chương trình xung đột)."
                if effective_policy in ("EXCLUSIVE_NO_STACK", "BEST_DISCOUNT_WINS")
                else f"Được cộng dồn theo thứ tự ưu tiên #{e.campaign.priority_rank} trong trần cho phép."
            )
            eval_items.append(
                CandidateRuleEvaluationItem(
                    campaign_id=e.campaign.public_id,
                    campaign_code=e.campaign.campaign_code,
                    campaign_name=e.campaign.campaign_name,
                    matched_coupon_code=e.coupon.coupon_code if e.coupon else None,
                    campaign_type=e.campaign.campaign_type,  # type: ignore[arg-type]
                    conflict_policy=e.campaign.conflict_policy,  # type: ignore[arg-type]
                    priority_rank=e.campaign.priority_rank,
                    outcome="APPLIED",
                    candidate_discount_vnd=_fmt_vnd(e.candidate_discount_vnd),
                    applied_discount_vnd=_fmt_vnd(app_amt),
                    reason_vi=reason,
                )
            )
        else:
            eval_items.append(
                CandidateRuleEvaluationItem(
                    campaign_id=e.campaign.public_id,
                    campaign_code=e.campaign.campaign_code,
                    campaign_name=e.campaign.campaign_name,
                    matched_coupon_code=e.coupon.coupon_code if e.coupon else None,
                    campaign_type=e.campaign.campaign_type,  # type: ignore[arg-type]
                    conflict_policy=e.campaign.conflict_policy,  # type: ignore[arg-type]
                    priority_rank=e.campaign.priority_rank,
                    outcome="SUPERSEDED_CONFLICT",
                    candidate_discount_vnd=_fmt_vnd(e.candidate_discount_vnd),
                    applied_discount_vnd="0",
                    reason_vi="Đủ điều kiện nhưng bị loại do quy tắc chống cộng dồn hoặc nhường chương trình có mức giảm cao hơn.",
                )
            )

    # Hard non-negative clamp on every line (guaranteed 0 <= disc <= gross_line)
    line_results: list[DiscountPreviewLineResult] = []
    for i, r in enumerate(cart_lines):
        prod_obj = r["product"]  # type: ignore[assignment]
        g = Decimal(r["gross_line"])
        disc = min(g, max(Decimal("0"), _round_vnd_int(final_line_discounts[i])))
        if disc < final_line_discounts[i]:
            any_capped = True
        net_ln = max(Decimal("0"), g - disc)
        line_results.append(
            DiscountPreviewLineResult(
                line_number=int(r["line_number"]),  # type: ignore[arg-type]
                product_id=prod_obj.public_id,
                external_product_id=prod_obj.external_product_id,
                product_name=prod_obj.product_name,
                category_name=str(r["category_name"]),
                quantity=int(r["quantity"]),  # type: ignore[arg-type]
                catalog_unit_price_vnd=_fmt_vnd(Decimal(r["catalog_unit_price"])),
                effective_unit_price_vnd=_fmt_vnd(Decimal(r["effective_unit_price"])),
                price_source=str(r["price_source"]),
                gross_line_amount_vnd=_fmt_vnd(g),
                allocated_discount_vnd=_fmt_vnd(disc),
                net_line_amount_vnd=_fmt_vnd(net_ln),
                applied_campaign_codes=line_applied_codes[i],
            )
        )

    total_disc = sum((Decimal(lr.allocated_discount_vnd) for lr in line_results), Decimal("0"))
    net_sub = max(Decimal("0"), gross_subtotal - total_disc)
    eff_pct = round(float(total_disc * Decimal("100") / gross_subtotal), 2) if gross_subtotal > Decimal("0") else 0.0

    return DiscountPreviewResponse(
        currency=profile.currency,
        rounding_policy="VND_INTEGER_HALF_UP",
        location_id=loc.public_id,
        location_name=loc.location_name,
        sale_date=payload.sale_date,
        customer_segment_code=customer_segment_code,
        effective_conflict_policy=effective_policy,
        gross_subtotal_vnd=_fmt_vnd(gross_subtotal),
        total_discount_vnd=_fmt_vnd(total_disc),
        net_subtotal_vnd=_fmt_vnd(net_sub),
        effective_discount_pct=eff_pct,
        non_negative_floor_enforced=True,
        discount_capped_by_cap_or_floor=any_capped,
        recommended_pos_campaign_code=recommended_pos_code,
        recommended_order_discount_vnd=_fmt_vnd(total_disc),
        applied_campaign_codes=applied_codes_ordered,
        evaluations=eval_items,
        lines=line_results,
        operational_write_executed=False,
        policy_note_vi=(
            "Bản xem trước chỉ tính toán mô phỏng làm tròn đồng nguyên, đảm bảo thành tiền từng dòng không bao giờ âm "
            "và không ghi thay đổi vào đơn hàng hay tồn kho."
        ),
    )


# ---------------------------------------------------------------------------
# Campaign Analytics: Before-During-After, Profitability, Cohort & Readiness
# ---------------------------------------------------------------------------


@dataclass
class _ComputedCampaignEvaluation:
    summary: MarketingCampaignSummaryItem
    windows: list[CampaignWindowMetricSlice]
    daily_series: list[CampaignDailySeriesPoint]
    profitability: CampaignProfitabilitySummary
    cohort_repeat: CampaignCohortRepeatSummary
    demand_forecast: CampaignDemandForecastSummary
    attributed_orders_items: list[CampaignAttributedOrderItem]


def _evaluate_campaign(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
    campaign: MarketingCampaign,
    locs_by_id: dict[int, OrgLocation],
    prods_by_id: dict[int, Product],
    pl_by_id: dict[int, ProductPriceList],
    as_of_date: date,
    scope: UserLocationScope,
    include_deep_detail: bool,
    preloaded_orders: list[_UnifiedOrderRecord] | None = None,
) -> _ComputedCampaignEvaluation:
    window_len = max(1, (campaign.end_date - campaign.start_date).days + 1)
    before_start = campaign.start_date - timedelta(days=window_len)
    before_end = campaign.start_date - timedelta(days=1)
    during_start = campaign.start_date
    during_end = campaign.end_date
    after_start = campaign.end_date + timedelta(days=1)
    after_end = campaign.end_date + timedelta(days=window_len)

    if preloaded_orders is not None:
        orders = [
            o for o in preloaded_orders if before_start <= o.order_date <= after_end
        ]
    else:
        orders = _load_unified_orders_in_range(
            session,
            source_namespace=source_namespace,
            date_from=before_start,
            date_to=after_end,
            scope=scope,
        )

    # Explicit attribution rows for this campaign
    attr_rows = session.scalars(
        select(MarketingOrderAttribution).where(
            MarketingOrderAttribution.source_namespace == source_namespace,
            MarketingOrderAttribution.campaign_id == campaign.id,
        )
    ).all()
    attr_by_op_id = {a.operational_sale_id: a for a in attr_rows if a.operational_sale_id is not None}
    attr_by_so_id = {a.sales_order_id: a for a in attr_rows if a.sales_order_id is not None}
    coupon_code_by_id = {c.id: c.coupon_code for c in campaign.coupons}
    campaign_codes = _build_campaign_codes_set(campaign)

    camp_loc_ids = {cl.location_id for cl in campaign.locations}
    target_cats_lower = {
        (t.category_name or "").strip().lower()
        for t in campaign.targets
        if t.target_type == "CATEGORY" and t.category_name
    }
    target_prod_ids = {
        t.product_id
        for t in campaign.targets
        if t.target_type == "PRODUCT" and t.product_id is not None
    }

    def _classify_order_attribution(
        o: _UnifiedOrderRecord,
    ) -> tuple[bool, Decimal, str, str]:
        """Return (is_attributed, attributed_discount_vnd, matched_code, attr_source)."""
        if o.operational_sale_id is not None and o.operational_sale_id in attr_by_op_id:
            ar = attr_by_op_id[o.operational_sale_id]
            m_code = (
                coupon_code_by_id.get(ar.coupon_id, campaign.campaign_code)
                if ar.coupon_id is not None
                else (o.external_campaign_code or campaign.campaign_code)
            )
            return True, _round_vnd_int(ar.attributed_discount_vnd), m_code, ar.attribution_source
        if o.sales_order_id is not None and o.sales_order_id in attr_by_so_id:
            ar = attr_by_so_id[o.sales_order_id]
            m_code = (
                coupon_code_by_id.get(ar.coupon_id, campaign.campaign_code)
                if ar.coupon_id is not None
                else campaign.campaign_code
            )
            return True, _round_vnd_int(ar.attributed_discount_vnd), m_code, ar.attribution_source
        if o.external_campaign_code and o.external_campaign_code.upper() in campaign_codes:
            return True, o.discount_vnd, o.external_campaign_code.upper(), "POS_CAMPAIGN_CODE"
        return False, Decimal("0"), "", ""

    window_defs: list[tuple[str, str, date, date]] = [
        ("BEFORE", f"Kỳ trước ({window_len} ngày)", before_start, before_end),
        ("DURING", f"Trong chiến dịch ({window_len} ngày)", during_start, during_end),
        ("AFTER", f"Kỳ sau ({window_len} ngày)", after_start, after_end),
    ]

    windows_out: list[CampaignWindowMetricSlice] = []
    daily_map: dict[date, dict[str, int]] = {}
    if include_deep_detail:
        cur_d = before_start
        while cur_d <= after_end:
            w_code = (
                "BEFORE"
                if cur_d <= before_end
                else ("DURING" if cur_d <= during_end else "AFTER")
            )
            daily_map[cur_d] = {
                "w_idx": 0 if w_code == "BEFORE" else (1 if w_code == "DURING" else 2),
                "exp_net": 0,
                "attr_net": 0,
                "attr_disc": 0,
                "exp_orders": 0,
                "attr_orders": 0,
            }
            cur_d += timedelta(days=1)

    attributed_orders_all: list[tuple[_UnifiedOrderRecord, Decimal, str, str]] = []

    for w_code, w_label, w_start, w_end in window_defs:
        if as_of_date < w_start:
            obs_days = 0
            completeness: WindowCompleteness = "NOT_YET_OBSERVED"
        elif as_of_date < w_end:
            obs_days = (as_of_date - w_start).days + 1
            completeness = "PARTIAL_OBSERVED"
        else:
            obs_days = window_len
            completeness = "FULL_OBSERVED"

        exp_orders = 0
        exp_units = 0
        exp_net = Decimal("0")
        att_orders = 0
        att_units = 0
        att_gross = Decimal("0")
        att_disc = Decimal("0")
        att_ret = Decimal("0")
        att_net = Decimal("0")

        for o in orders:
            if not (w_start <= o.order_date <= w_end):
                continue
            in_exp, el_units, el_net = _order_matches_campaign_exposure_scope(
                o,
                campaign=campaign,
                camp_loc_ids=camp_loc_ids,
                target_categories_lower=target_cats_lower,
                target_product_ids=target_prod_ids,
            )
            is_att, a_disc, m_code, a_src = _classify_order_attribution(o)

            if in_exp or is_att:
                exp_orders += 1
                u_add = el_units if in_exp else sum(max(0, l.quantity - l.returned_qty) for l in o.lines)
                n_add = el_net if in_exp else o.net_revenue_after_returns_vnd
                exp_units += u_add
                exp_net += n_add
                if include_deep_detail and o.order_date in daily_map:
                    daily_map[o.order_date]["exp_orders"] += 1
                    daily_map[o.order_date]["exp_net"] += int(n_add)

            if is_att:
                att_orders += 1
                att_units += sum(max(0, l.quantity - l.returned_qty) for l in o.lines)
                att_gross += o.gross_subtotal_vnd
                att_disc += a_disc
                att_ret += o.reversed_return_revenue_vnd
                att_net += o.net_revenue_after_returns_vnd
                attributed_orders_all.append((o, a_disc, m_code, a_src))
                if include_deep_detail and o.order_date in daily_map:
                    daily_map[o.order_date]["attr_orders"] += 1
                    daily_map[o.order_date]["attr_net"] += int(o.net_revenue_after_returns_vnd)
                    daily_map[o.order_date]["attr_disc"] += int(a_disc)

        daily_avg = (
            _fmt_vnd(exp_net / Decimal(obs_days))
            if obs_days > 0
            else None
        )
        red_rate = (
            round(float(att_orders * 100.0 / exp_orders), 2)
            if exp_orders > 0
            else None
        )
        windows_out.append(
            CampaignWindowMetricSlice(
                window_code=w_code,  # type: ignore[arg-type]
                window_label_vi=w_label,
                start_date=w_start,
                end_date=w_end,
                window_days=window_len,
                observed_days=obs_days,
                completeness=completeness,
                exposed_scope_orders=exp_orders,
                exposed_scope_units=exp_units,
                exposed_scope_net_revenue_after_returns_vnd=_fmt_vnd(exp_net),
                attributed_orders=att_orders,
                attributed_units=att_units,
                attributed_gross_subtotal_vnd=_fmt_vnd(att_gross),
                attributed_discount_vnd=_fmt_vnd(att_disc),
                attributed_returns_reversed_vnd=_fmt_vnd(att_ret),
                attributed_net_revenue_after_returns_vnd=_fmt_vnd(att_net),
                daily_avg_exposed_net_revenue_vnd=daily_avg,
                redemption_rate_pct=red_rate,
            )
        )

    before_w, during_w, _ = windows_out
    obs_during_vs_before_pct: float | None = None
    b_net = Decimal(before_w.exposed_scope_net_revenue_after_returns_vnd)
    d_net = Decimal(during_w.exposed_scope_net_revenue_after_returns_vnd)
    if before_w.observed_days > 0 and during_w.observed_days > 0 and b_net > Decimal("0"):
        b_daily = b_net / Decimal(before_w.observed_days)
        d_daily = d_net / Decimal(during_w.observed_days)
        if b_daily > Decimal("0"):
            obs_during_vs_before_pct = round(
                float((d_daily - b_daily) * Decimal("100") / b_daily), 2
            )

    # Profitability & Cost Coverage across all attributed orders of this campaign
    tot_att_gross = sum((o.gross_subtotal_vnd for o, _, _, _ in attributed_orders_all), Decimal("0"))
    tot_att_disc = sum((a_d for _, a_d, _, _ in attributed_orders_all), Decimal("0"))
    tot_att_ret = sum((o.reversed_return_revenue_vnd for o, _, _, _ in attributed_orders_all), Decimal("0"))
    tot_att_net = sum((o.net_revenue_after_returns_vnd for o, _, _, _ in attributed_orders_all), Decimal("0"))
    ret_orders_cnt = sum(1 for o, _, _, _ in attributed_orders_all if o.has_return)
    att_orders_cnt = len(attributed_orders_all)

    ver_net_rev = Decimal("0")
    ver_cogs = Decimal("0")
    unver_net_rev = Decimal("0")
    ver_lines_cnt = 0
    unver_lines_cnt = 0

    for o, _, _, _ in attributed_orders_all:
        for ln in o.lines:
            ln_net_after_ret = max(Decimal("0"), ln.net_revenue_vnd - ln.reversed_return_revenue_vnd)
            if ln.cost_verified and ln.cogs_after_returns_vnd is not None:
                ver_lines_cnt += 1
                ver_net_rev += ln_net_after_ret
                ver_cogs += ln.cogs_after_returns_vnd
            else:
                unver_lines_cnt += 1
                unver_net_rev += ln_net_after_ret

    fixed_cost = _round_vnd_int(campaign.fixed_campaign_cost_vnd)
    var_cost = _round_vnd_int(campaign.variable_cost_per_order_vnd) * Decimal(att_orders_cnt)
    tot_camp_cost = fixed_cost + var_cost

    if att_orders_cnt == 0:
        cost_cov_status: CostCoverageStatus = "NO_ATTRIBUTED_SALES"
        cost_cov_pct: float | None = None
        ver_gp: Decimal | None = None
        tot_gp: Decimal | None = None
        net_contrib: Decimal | None = None
        cost_note = (
            "Chưa có đơn hàng gắn mã chiến dịch nên chưa phát sinh biên lợi nhuận gộp từ đơn ưu đãi; "
            f"chi phí cố định đã khai báo là {_fmt_vnd(fixed_cost)} ₫."
        )
    elif unver_lines_cnt == 0 and ver_lines_cnt > 0:
        cost_cov_status = "FULL_VERIFIED"
        cost_cov_pct = 100.0
        ver_gp = ver_net_rev - ver_cogs
        tot_gp = ver_gp
        net_contrib = tot_gp - tot_camp_cost
        cost_note = (
            "100% dòng bán gắn chiến dịch đều có giá vốn bình quân gia quyền xác thực tại thời điểm xuất kho "
            "và đã điều chỉnh hoàn trả."
        )
    elif ver_lines_cnt > 0:
        cost_cov_status = "PARTIAL_VERIFIED"
        denom_rev = ver_net_rev + unver_net_rev
        cost_cov_pct = round(float(ver_net_rev * Decimal("100") / denom_rev), 2) if denom_rev > Decimal("0") else 0.0
        ver_gp = ver_net_rev - ver_cogs
        tot_gp = None
        net_contrib = None
        cost_note = (
            f"Chỉ {cost_cov_pct:.2f}% doanh thu thuần chiến dịch có giá vốn xác thực; phần còn lại thuộc lô mở sổ "
            "hoặc giao dịch lịch sử chưa xác minh giá vốn nên không gán giá vốn bằng 0 ₫ và không cộng gộp lợi nhuận toàn phần."
        )
    else:
        cost_cov_status = "NO_VERIFIED_COST"
        cost_cov_pct = 0.0
        ver_gp = None
        tot_gp = None
        net_contrib = None
        cost_note = (
            "Các đơn gắn chiến dịch chưa có bản chụp giá vốn nhập mua xác thực (thuộc lô tồn đầu kỳ hoặc tệp lịch sử); "
            "hệ thống giữ trạng thái chưa xác định thay vì gán giá vốn 0 ₫."
        )

    profitability = CampaignProfitabilitySummary(
        cost_coverage_status=cost_cov_status,
        cost_coverage_revenue_pct=cost_cov_pct,
        attributed_gross_subtotal_vnd=_fmt_vnd(tot_att_gross),
        attributed_discount_given_vnd=_fmt_vnd(tot_att_disc),
        attributed_returns_reversed_vnd=_fmt_vnd(tot_att_ret),
        attributed_net_revenue_after_returns_vnd=_fmt_vnd(tot_att_net),
        returned_orders_count=ret_orders_cnt,
        return_rate_pct=round(float(ret_orders_cnt * 100.0 / att_orders_cnt), 2) if att_orders_cnt > 0 else None,
        verified_scope_net_revenue_vnd=_fmt_vnd(ver_net_rev),
        verified_scope_cogs_after_returns_vnd=_fmt_vnd(ver_cogs) if ver_lines_cnt > 0 else None,
        verified_scope_gross_profit_vnd=_fmt_vnd(ver_gp) if ver_gp is not None else None,
        unverified_cost_net_revenue_vnd=_fmt_vnd(unver_net_rev),
        fixed_campaign_cost_vnd=_fmt_vnd(fixed_cost),
        variable_redemption_cost_vnd=_fmt_vnd(var_cost),
        total_campaign_cost_vnd=_fmt_vnd(tot_camp_cost),
        total_gross_profit_after_returns_vnd=_fmt_vnd(tot_gp) if tot_gp is not None else None,
        net_campaign_contribution_vnd=_fmt_vnd(net_contrib) if net_contrib is not None else None,
        cost_note_vi=cost_note,
    )

    # Cohort & 30-day repeat purchase (CUSTOMER-38)
    cohort_summary = _compute_campaign_cohort_repeat(
        session,
        source_namespace=source_namespace,
        campaign=campaign,
        attributed_orders=attributed_orders_all,
        as_of_date=as_of_date,
    )

    # Scoped forecast readiness (FORECAST-33B)
    demand_fc = _compute_campaign_demand_forecast_readiness(
        session,
        settings=settings,
        source_namespace=source_namespace,
        campaign=campaign,
        locs_by_id=locs_by_id,
        prods_by_id=prods_by_id,
    )

    # Summary item
    loc_pubs: list[str] = []
    loc_names: list[str] = []
    for cl in campaign.locations:
        l_obj = locs_by_id.get(cl.location_id)
        if l_obj is not None:
            loc_pubs.append(l_obj.public_id)
            loc_names.append(l_obj.location_name)

    if campaign.target_scope_mode == "ALL_CATALOG":
        target_summary_vi = "Toàn bộ mặt hàng kinh doanh"
    elif campaign.target_scope_mode == "CATEGORY":
        cats = [t.category_name for t in campaign.targets if t.category_name]
        target_summary_vi = f"Danh mục: {', '.join(cats[:3])}" + (f" (+{len(cats) - 3})" if len(cats) > 3 else "")
    else:
        pnames = [
            prods_by_id[t.product_id].product_name
            for t in campaign.targets
            if t.product_id is not None and t.product_id in prods_by_id
        ]
        target_summary_vi = f"Sản phẩm: {', '.join(pnames[:2])}" + (f" (+{len(pnames) - 2})" if len(pnames) > 2 else "")

    linked_pl = pl_by_id.get(campaign.linked_price_list_id) if campaign.linked_price_list_id else None

    eff_redeemed = max(int(campaign.redeemed_orders_count), att_orders_cnt)
    summary_item = MarketingCampaignSummaryItem(
        campaign_id=campaign.public_id,
        campaign_code=campaign.campaign_code,
        campaign_name=campaign.campaign_name,
        description=campaign.description,
        campaign_type=campaign.campaign_type,  # type: ignore[arg-type]
        status=campaign.status,  # type: ignore[arg-type]
        start_date=campaign.start_date,
        end_date=campaign.end_date,
        window_days=window_len,
        discount_value=_fmt_dec(campaign.discount_value) or "0",
        min_order_subtotal_vnd=_fmt_vnd(campaign.min_order_subtotal_vnd),
        max_discount_amount_vnd=_fmt_vnd(campaign.max_discount_amount_vnd) if campaign.max_discount_amount_vnd is not None else None,
        conflict_policy=campaign.conflict_policy,  # type: ignore[arg-type]
        priority_rank=int(campaign.priority_rank),
        max_stack_discount_pct=_fmt_dec(campaign.max_stack_discount_pct) or "50",
        usage_limit_total=campaign.usage_limit_total,
        redeemed_orders_count=eff_redeemed,
        per_customer_limit=campaign.per_customer_limit,
        budget_cap_vnd=_fmt_vnd(campaign.budget_cap_vnd) if campaign.budget_cap_vnd is not None else None,
        fixed_campaign_cost_vnd=_fmt_vnd(fixed_cost),
        variable_cost_per_order_vnd=_fmt_vnd(campaign.variable_cost_per_order_vnd),
        location_scope_mode=campaign.location_scope_mode,  # type: ignore[arg-type]
        location_ids=loc_pubs,
        location_names=loc_names,
        target_scope_mode=campaign.target_scope_mode,  # type: ignore[arg-type]
        target_summary_vi=target_summary_vi,
        target_customer_segment=campaign.target_customer_segment,
        exposure_channel=campaign.exposure_channel,  # type: ignore[arg-type]
        linked_price_list_id=linked_pl.public_id if linked_pl else None,
        linked_price_list_name=linked_pl.price_list_name if linked_pl else None,
        coupons_count=len(campaign.coupons),
        exposed_scope_orders_during=during_w.exposed_scope_orders,
        attributed_orders_during=during_w.attributed_orders,
        redemption_rate_pct=during_w.redemption_rate_pct,
        attributed_discount_vnd=_fmt_vnd(tot_att_disc),
        attributed_net_revenue_after_returns_vnd=_fmt_vnd(tot_att_net),
        total_campaign_cost_vnd=_fmt_vnd(tot_camp_cost),
        cost_coverage_status=cost_cov_status,
        net_campaign_contribution_vnd=_fmt_vnd(net_contrib) if net_contrib is not None else None,
        observational_during_vs_before_pct=obs_during_vs_before_pct,
        delivery_execution_mode="NO_AUTO_CUSTOMER_DELIVERY",
        attribution_mode="OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY",
        is_causal_uplift=False,
        data_classification=campaign.data_classification,  # type: ignore[arg-type]
        created_at=campaign.created_at,
        updated_at=campaign.updated_at,
    )

    daily_series_out: list[CampaignDailySeriesPoint] = []
    attr_items_out: list[CampaignAttributedOrderItem] = []
    if include_deep_detail:
        for d_key in sorted(daily_map.keys()):
            bucket = daily_map[d_key]
            w_c = "BEFORE" if bucket["w_idx"] == 0 else ("DURING" if bucket["w_idx"] == 1 else "AFTER")
            daily_series_out.append(
                CampaignDailySeriesPoint(
                    obs_date=d_key,
                    window_code=w_c,  # type: ignore[arg-type]
                    exposed_net_revenue_after_returns_vnd=bucket["exp_net"],
                    attributed_net_revenue_after_returns_vnd=bucket["attr_net"],
                    attributed_discount_vnd=bucket["attr_disc"],
                    exposed_orders=bucket["exp_orders"],
                    attributed_orders=bucket["attr_orders"],
                )
            )
        for idx, (o, a_disc, m_code, a_src) in enumerate(
            sorted(attributed_orders_all, key=lambda x: (x[0].order_date, x[0].order_code), reverse=True)[:50],
            start=1,
        ):
            attr_items_out.append(
                CampaignAttributedOrderItem(
                    attribution_id=f"att_{idx}_{o.order_code}",
                    order_code=o.order_code,
                    order_origin=o.order_origin,  # type: ignore[arg-type]
                    order_date=o.order_date,
                    location_name=o.location_name,
                    matched_code=m_code or campaign.campaign_code,
                    attribution_source=a_src,
                    gross_subtotal_vnd=_fmt_vnd(o.gross_subtotal_vnd),
                    attributed_discount_vnd=_fmt_vnd(a_disc),
                    returned_revenue_vnd=_fmt_vnd(o.reversed_return_revenue_vnd),
                    net_revenue_after_returns_vnd=_fmt_vnd(o.net_revenue_after_returns_vnd),
                    customer_mode_label_vi=(
                        f"Khách định danh ({o.external_customer_ref})"
                        if o.external_customer_ref
                        else "Khách lẻ không định danh"
                    ),
                )
            )

    return _ComputedCampaignEvaluation(
        summary=summary_item,
        windows=windows_out,
        daily_series=daily_series_out,
        profitability=profitability,
        cohort_repeat=cohort_summary,
        demand_forecast=demand_fc,
        attributed_orders_items=attr_items_out,
    )


def _compute_campaign_cohort_repeat(
    session: Session,
    *,
    source_namespace: str,
    campaign: MarketingCampaign,
    attributed_orders: list[tuple[_UnifiedOrderRecord, Decimal, str, str]],
    as_of_date: date,
) -> CampaignCohortRepeatSummary:
    total_att = len(attributed_orders)
    id_orders = [o for o, _, _, _ in attributed_orders if o.external_customer_ref]
    anon_cnt = total_att - len(id_orders)

    cust_first_camp_date: dict[str, date] = {}
    for o in id_orders:
        ref = str(o.external_customer_ref)
        if ref not in cust_first_camp_date or o.order_date < cust_first_camp_date[ref]:
            cust_first_camp_date[ref] = o.order_date

    if not cust_first_camp_date:
        return CampaignCohortRepeatSummary(
            status="ANONYMOUS_ONLY_ABSTAINED",
            attributed_orders_total=total_att,
            attributed_identified_orders=0,
            attributed_anonymous_orders=anon_cnt,
            identified_customers_acquired_or_engaged=0,
            new_to_brand_customers_count=0,
            existing_customers_count=0,
            repeat_within_30d_customers_count=None,
            repeat_within_30d_rate_pct=None,
            cohort_note_vi=(
                "Chưa có đơn hàng gắn mã khách hàng định danh trong chiến dịch này nên hệ thống không suy diễn tỷ lệ mua lặp lại cá nhân."
            ),
        )

    # Check all order dates of these identified customers across OperationalSaleOrder + CustomerOrderLink
    refs = list(cust_first_camp_date.keys())
    all_cust_dates: dict[str, list[date]] = defaultdict(list)

    for s_ref, s_date in session.execute(
        select(OperationalSaleOrder.external_customer_ref, OperationalSaleOrder.sale_date).where(
            OperationalSaleOrder.source_namespace == source_namespace,
            OperationalSaleOrder.status == "CONFIRMED",
            OperationalSaleOrder.external_customer_ref.in_(refs),
        )
    ).all():
        if s_ref:
            all_cust_dates[str(s_ref)].append(s_date)

    for p_ref, so_date, op_date in session.execute(
        select(
            CustomerProfile.external_customer_ref,
            SalesOrder.order_date,
            OperationalSaleOrder.sale_date,
        )
        .join(CustomerOrderLink, CustomerOrderLink.customer_id == CustomerProfile.id)
        .outerjoin(SalesOrder, SalesOrder.id == CustomerOrderLink.sales_order_id)
        .outerjoin(OperationalSaleOrder, OperationalSaleOrder.id == CustomerOrderLink.operational_sale_id)
        .where(
            CustomerProfile.source_namespace == source_namespace,
            CustomerProfile.privacy_status == "ACTIVE",
            CustomerProfile.external_customer_ref.in_(refs),
        )
    ).all():
        d_val = op_date or so_date
        if p_ref and d_val is not None:
            all_cust_dates[str(p_ref)].append(d_val)

    new_cnt = 0
    exist_cnt = 0
    repeat_30d_cnt = 0
    mature_customers = 0

    for ref, first_camp_d in cust_first_camp_date.items():
        dates_list = sorted(set(all_cust_dates.get(ref, [first_camp_d])))
        earliest = dates_list[0]
        if earliest >= campaign.start_date:
            new_cnt += 1
        else:
            exist_cnt += 1

        if as_of_date >= first_camp_d + timedelta(days=7):
            mature_customers += 1
            has_rep = any(
                first_camp_d < d <= first_camp_d + timedelta(days=30)
                for d in dates_list
            )
            if has_rep:
                repeat_30d_cnt += 1

    if mature_customers == 0:
        return CampaignCohortRepeatSummary(
            status="POST_WINDOW_PENDING",
            attributed_orders_total=total_att,
            attributed_identified_orders=len(id_orders),
            attributed_anonymous_orders=anon_cnt,
            identified_customers_acquired_or_engaged=len(cust_first_camp_date),
            new_to_brand_customers_count=new_cnt,
            existing_customers_count=exist_cnt,
            repeat_within_30d_customers_count=None,
            repeat_within_30d_rate_pct=None,
            cohort_note_vi="Cửa sổ theo dõi mua lặp lại sau chiến dịch chưa đủ số ngày quan sát thực tế.",
        )

    rep_rate = round(float(repeat_30d_cnt * 100.0 / mature_customers), 2)
    return CampaignCohortRepeatSummary(
        status="OBSERVED",
        attributed_orders_total=total_att,
        attributed_identified_orders=len(id_orders),
        attributed_anonymous_orders=anon_cnt,
        identified_customers_acquired_or_engaged=len(cust_first_camp_date),
        new_to_brand_customers_count=new_cnt,
        existing_customers_count=exist_cnt,
        repeat_within_30d_customers_count=repeat_30d_cnt,
        repeat_within_30d_rate_pct=rep_rate,
        cohort_note_vi=(
            f"Tính trên {mature_customers} khách hàng định danh đã qua tối thiểu 7 ngày kể từ đơn ưu đãi đầu tiên "
            f"(không gộp {anon_cnt} đơn khách lẻ không định danh vào mẫu số)."
        ),
    )


def _compute_campaign_demand_forecast_readiness(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
    campaign: MarketingCampaign,
    locs_by_id: dict[int, OrgLocation],
    prods_by_id: dict[int, Product],
) -> CampaignDemandForecastSummary:
    completed_cnt = int(
        session.scalar(
            select(func.count(MarketingCampaign.id)).where(
                MarketingCampaign.source_namespace == source_namespace,
                MarketingCampaign.status == "ENDED",
            )
        )
        or 0
    )

    scope_type = "overall"
    scope_key = "ALL"
    scope_lbl = "Toàn chuỗi mặt hàng"

    if campaign.target_scope_mode == "PRODUCT" and len(campaign.targets) == 1 and campaign.targets[0].product_id:
        p = prods_by_id.get(campaign.targets[0].product_id)
        if p is not None:
            scope_type = "product"
            scope_key = p.external_product_id
            scope_lbl = f"Sản phẩm {p.product_name}"
    elif campaign.target_scope_mode == "CATEGORY" and len(campaign.targets) == 1 and campaign.targets[0].category_name:
        scope_type = "category"
        scope_key = campaign.targets[0].category_name
        scope_lbl = f"Danh mục {scope_key}"
    elif campaign.location_scope_mode == "SELECTED_LOCATIONS" and len(campaign.locations) == 1:
        l_obj = locs_by_id.get(campaign.locations[0].location_id)
        if l_obj is not None:
            scope_type = "location"
            scope_key = l_obj.public_id
            scope_lbl = f"Chi nhánh {l_obj.location_name}"

    proj_7d: str | None = None
    try:
        paths = PipelinePaths.from_settings(settings)
        scoped_repo = ScopedForecastRepository(models_dir=paths.models_dir, source_namespace=source_namespace)
        fc_resp = scoped_repo.load_scoped_forecast(
            scope_type=scope_type,  # type: ignore[arg-type]
            scope_key=scope_key,
            target_metric="revenue",
            horizon=7,
        )
        if fc_resp is not None and fc_resp.status == "READY" and fc_resp.points:
            total_fc = sum(Decimal(str(pt.point_forecast)) for pt in fc_resp.points)
            proj_7d = _fmt_vnd(total_fc)
    except Exception:  # noqa: BLE001
        proj_7d = None

    if proj_7d is not None:
        return CampaignDemandForecastSummary(
            readiness_status="SCOPED_FORECAST_AVAILABLE",
            scope_label_vi=scope_lbl,
            horizon_days=7,
            projected_scope_baseline_revenue_7d_vnd=proj_7d,
            completed_campaigns_in_scope_count=completed_cnt,
            is_causal_campaign_uplift_forecast=False,
            readiness_note_vi=(
                "Dự báo 7 ngày phản ánh đường cơ sở nhu cầu của phạm vi mục tiêu từ mô hình chuỗi thời gian hiện hành; "
                "chưa cộng thêm hệ số tác động nhân quả riêng của khuyến mãi."
            ),
        )

    return CampaignDemandForecastSummary(
        readiness_status="INSUFFICIENT_CAMPAIGN_HISTORY",
        scope_label_vi=scope_lbl,
        horizon_days=7,
        projected_scope_baseline_revenue_7d_vnd=None,
        completed_campaigns_in_scope_count=completed_cnt,
        is_causal_campaign_uplift_forecast=False,
        readiness_note_vi=(
            "Chưa đủ chuỗi lịch sử chiến dịch lặp lại và bộ dự báo phạm vi để ước lượng nhu cầu gắn khuyến mãi; "
            "hệ thống từ chối suy diễn số dự báo giả."
        ),
    )


# ---------------------------------------------------------------------------
# Workspace, Overview Summary, CRUD, Coupons, CSV Import & Research Facts
# ---------------------------------------------------------------------------


def _coupon_to_item(cpn: MarketingCoupon, camp: MarketingCampaign) -> MarketingCouponItem:
    rem = (
        max(0, int(cpn.max_redemptions) - int(cpn.redeemed_count))
        if cpn.max_redemptions is not None
        else None
    )
    return MarketingCouponItem(
        coupon_id=cpn.public_id,
        campaign_id=camp.public_id,
        campaign_code=camp.campaign_code,
        campaign_name=camp.campaign_name,
        coupon_code=cpn.coupon_code,
        coupon_label=cpn.coupon_label,
        status=cpn.status,  # type: ignore[arg-type]
        min_order_subtotal_vnd=_fmt_vnd(cpn.min_order_subtotal_vnd) if cpn.min_order_subtotal_vnd is not None else None,
        max_redemptions=cpn.max_redemptions,
        redeemed_count=int(cpn.redeemed_count),
        remaining_redemptions=rem,
        per_customer_limit=cpn.per_customer_limit,
        created_at=cpn.created_at,
    )


def get_marketing_overview_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    as_of_date: date | None = None,
) -> MarketingOverviewSummaryResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    filter_loc_id: int | None = None
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise MarketingNotFoundError("Không tìm thấy điểm bán đã chọn.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        filter_loc_id = loc.id

    eff_as_of = _resolve_as_of_date(session, source_namespace=ns, explicit_as_of=as_of_date)

    locs_by_id = {
        l.id: l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    prods_by_id = {
        p.id: p
        for p in session.scalars(select(Product).where(Product.source_namespace == ns)).all()
    }
    pl_by_id = {
        pl.id: pl
        for pl in session.scalars(select(ProductPriceList).where(ProductPriceList.source_namespace == ns)).all()
    }

    campaigns_all = session.scalars(
        select(MarketingCampaign)
        .options(
            selectinload(MarketingCampaign.locations),
            selectinload(MarketingCampaign.targets),
            selectinload(MarketingCampaign.coupons),
        )
        .where(MarketingCampaign.source_namespace == ns)
        .order_by(MarketingCampaign.start_date.desc(), MarketingCampaign.id.desc())
    ).all()

    visible_campaigns: list[MarketingCampaign] = []
    for c in campaigns_all:
        if not _campaign_accessible_by_scope(c, scope):
            continue
        if filter_loc_id is not None:
            if c.location_scope_mode == "SELECTED_LOCATIONS" and all(
                cl.location_id != filter_loc_id for cl in c.locations
            ):
                continue
        visible_campaigns.append(c)

    if visible_campaigns:
        min_d = min(c.start_date - timedelta(days=max(1, (c.end_date - c.start_date).days + 1)) for c in visible_campaigns)
        max_d = max(c.end_date + timedelta(days=max(1, (c.end_date - c.start_date).days + 1)) for c in visible_campaigns)
        preloaded = _load_unified_orders_in_range(
            session,
            source_namespace=ns,
            date_from=min_d,
            date_to=max_d,
            scope=scope,
        )
        if filter_loc_id is not None:
            preloaded = [o for o in preloaded if o.location_id == filter_loc_id]
    else:
        preloaded = []

    summaries: list[MarketingCampaignSummaryItem] = []
    active_cpns = 0
    all_full_verified = True
    any_att_sales = False
    net_contrib_sum = Decimal("0")

    for c in visible_campaigns:
        active_cpns += sum(1 for cp in c.coupons if cp.status == "ACTIVE")
        ev = _evaluate_campaign(
            session,
            settings=settings,
            source_namespace=ns,
            campaign=c,
            locs_by_id=locs_by_id,
            prods_by_id=prods_by_id,
            pl_by_id=pl_by_id,
            as_of_date=eff_as_of,
            scope=scope,
            include_deep_detail=False,
            preloaded_orders=preloaded,
        )
        summaries.append(ev.summary)
        if ev.profitability.cost_coverage_status != "NO_ATTRIBUTED_SALES":
            any_att_sales = True
            if ev.profitability.cost_coverage_status != "FULL_VERIFIED":
                all_full_verified = False
            elif ev.profitability.net_campaign_contribution_vnd is not None:
                net_contrib_sum += Decimal(ev.profitability.net_campaign_contribution_vnd)

    exp_sum = sum(s.exposed_scope_orders_during for s in summaries)
    att_sum = sum(s.attributed_orders_during for s in summaries)
    disc_sum = sum((Decimal(s.attributed_discount_vnd) for s in summaries), Decimal("0"))
    net_rev_sum = sum((Decimal(s.attributed_net_revenue_after_returns_vnd) for s in summaries), Decimal("0"))
    cost_sum = sum((Decimal(s.total_campaign_cost_vnd) for s in summaries), Decimal("0"))

    if not any_att_sales:
        agg_cov: CostCoverageStatus = "NO_ATTRIBUTED_SALES"
        agg_contrib: str | None = None
    elif all_full_verified:
        agg_cov = "FULL_VERIFIED"
        agg_contrib = _fmt_vnd(net_contrib_sum)
    else:
        agg_cov = "PARTIAL_VERIFIED"
        agg_contrib = None

    top_sorted = sorted(
        summaries,
        key=lambda s: (
            0 if s.status == "ACTIVE" else (1 if s.status == "SCHEDULED" else 2),
            -int(s.attributed_net_revenue_after_returns_vnd),
        ),
    )[:4]

    return MarketingOverviewSummaryResponse(
        source_namespace=ns,
        currency=profile.currency,
        as_of_date=eff_as_of,
        window_days=90,
        total_campaigns_count=len(summaries),
        active_campaigns_count=sum(1 for s in summaries if s.status == "ACTIVE"),
        scheduled_campaigns_count=sum(1 for s in summaries if s.status == "SCHEDULED"),
        ended_campaigns_count=sum(1 for s in summaries if s.status == "ENDED"),
        active_coupons_count=active_cpns,
        exposed_scope_orders_in_window=exp_sum,
        attributed_orders_in_window=att_sum,
        redemption_rate_pct=round(float(att_sum * 100.0 / exp_sum), 2) if exp_sum > 0 else None,
        total_discount_given_vnd=_fmt_vnd(disc_sum),
        attributed_net_revenue_after_returns_vnd=_fmt_vnd(net_rev_sum),
        total_campaign_cost_vnd=_fmt_vnd(cost_sum),
        cost_coverage_status=agg_cov,
        verified_net_contribution_vnd=agg_contrib,
        top_campaigns=top_sorted,
        attribution_mode="OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY",
        is_causal_uplift=False,
        delivery_execution_mode="NO_AUTO_CUSTOMER_DELIVERY",
        methodology_note_vi=METHODOLOGY_NOTICE_VI,
        data_classification=profile.data_classification,  # type: ignore[arg-type]
        is_demo=(profile.data_classification != "REAL_DATA"),
    )


def get_marketing_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    status_filter: str | None = None,
    search: str | None = None,
    as_of_date: date | None = None,
) -> MarketingWorkspaceResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    overview = get_marketing_overview_summary(
        session,
        settings=settings,
        current_user=current_user,
        location_id=location_id,
        as_of_date=as_of_date,
    )

    locs_conds = [
        OrgLocation.source_namespace == ns,
        OrgLocation.status == "ACTIVE",
        OrgLocation.is_system_unknown.is_(False),
    ]
    if scope.enforced and not scope.has_all_access:
        locs_conds.append(OrgLocation.id.in_(scope.allowed_location_ids))
    locs = session.scalars(
        select(OrgLocation).where(*locs_conds).order_by(OrgLocation.location_name.asc())
    ).all()

    locs_by_id = {
        l.id: l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    prods = session.scalars(
        select(Product)
        .options(selectinload(Product.category))
        .where(Product.source_namespace == ns, Product.status == "ACTIVE")
        .order_by(Product.product_name.asc())
    ).all()
    prods_by_id = {p.id: p for p in prods}
    cats = sorted(
        {
            *(p.category.name for p in prods if p.category is not None),
            *(
                c.name
                for c in session.scalars(
                    select(ProductCategory).where(ProductCategory.source_namespace == ns)
                ).all()
            ),
        }
    )
    price_lists = session.scalars(
        select(ProductPriceList)
        .where(ProductPriceList.source_namespace == ns, ProductPriceList.is_active.is_(True))
        .order_by(ProductPriceList.price_list_name.asc())
    ).all()
    pl_by_id = {pl.id: pl for pl in price_lists}

    # Filter campaigns
    campaigns_all = session.scalars(
        select(MarketingCampaign)
        .options(
            selectinload(MarketingCampaign.locations),
            selectinload(MarketingCampaign.targets),
            selectinload(MarketingCampaign.coupons),
        )
        .where(MarketingCampaign.source_namespace == ns)
        .order_by(MarketingCampaign.start_date.desc(), MarketingCampaign.id.desc())
    ).all()

    filter_loc_int: int | None = None
    if location_id and location_id.strip():
        l_match = next((l for l in locs_by_id.values() if l.public_id == location_id.strip()), None)
        if l_match is not None:
            filter_loc_int = l_match.id

    filtered_camps: list[MarketingCampaign] = []
    q_norm = search.strip().lower() if search and search.strip() else None
    st_norm = status_filter.strip().upper() if status_filter and status_filter.strip() else None

    for c in campaigns_all:
        if not _campaign_accessible_by_scope(c, scope):
            continue
        if filter_loc_int is not None and c.location_scope_mode == "SELECTED_LOCATIONS":
            if all(cl.location_id != filter_loc_int for cl in c.locations):
                continue
        if st_norm and c.status != st_norm:
            continue
        if q_norm:
            in_code = q_norm in c.campaign_code.lower() or q_norm in c.campaign_name.lower()
            in_cpn = any(q_norm in cp.coupon_code.lower() for cp in c.coupons)
            if not (in_code or in_cpn):
                continue
        filtered_camps.append(c)

    eff_as_of = overview.as_of_date or vietnam_date(datetime.now(timezone.utc))
    if filtered_camps:
        min_d = min(c.start_date - timedelta(days=max(1, (c.end_date - c.start_date).days + 1)) for c in filtered_camps)
        max_d = max(c.end_date + timedelta(days=max(1, (c.end_date - c.start_date).days + 1)) for c in filtered_camps)
        preloaded = _load_unified_orders_in_range(
            session, source_namespace=ns, date_from=min_d, date_to=max_d, scope=scope
        )
        if filter_loc_int is not None:
            preloaded = [o for o in preloaded if o.location_id == filter_loc_int]
    else:
        preloaded = []

    summaries: list[MarketingCampaignSummaryItem] = []
    coupons_out: list[MarketingCouponItem] = []
    visible_camp_ids: set[int] = set()
    for c in filtered_camps:
        visible_camp_ids.add(c.id)
        ev = _evaluate_campaign(
            session,
            settings=settings,
            source_namespace=ns,
            campaign=c,
            locs_by_id=locs_by_id,
            prods_by_id=prods_by_id,
            pl_by_id=pl_by_id,
            as_of_date=eff_as_of,
            scope=scope,
            include_deep_detail=False,
            preloaded_orders=preloaded,
        )
        summaries.append(ev.summary)
        for cpn in sorted(c.coupons, key=lambda x: x.coupon_code):
            coupons_out.append(_coupon_to_item(cpn, c))

    ev_rows = session.scalars(
        select(MarketingCampaignEvent)
        .where(MarketingCampaignEvent.source_namespace == ns)
        .order_by(MarketingCampaignEvent.created_at.desc(), MarketingCampaignEvent.id.desc())
        .limit(25)
    ).all()
    actors = _resolve_user_names(session, [e.actor_user_id for e in ev_rows])
    camp_pub_by_int = {c.id: c.public_id for c in campaigns_all if _campaign_accessible_by_scope(c, scope)}
    recent_events = [
        MarketingCampaignEventView(
            event_id=e.public_id,
            campaign_id=camp_pub_by_int.get(e.campaign_id) if e.campaign_id else None,
            event_type=e.event_type,
            summary_vi=e.summary_vi,
            actor_display_name=actors.get(e.actor_user_id, "Hệ thống") if e.actor_user_id else "Hệ thống",
            created_at=e.created_at,
        )
        for e in ev_rows
        if e.campaign_id is None or e.campaign_id in camp_pub_by_int
    ]

    seg_opts = [
        {"segment_code": k, "label_vi": v[0]}
        for k, v in SEGMENT_META_VI.items()
    ]

    return MarketingWorkspaceResponse(
        source_namespace=ns,
        currency=profile.currency,
        as_of_date=eff_as_of,
        permissions=MarketingPermissionsContext(
            can_view=("marketing:view" in current_user.permissions),
            can_manage=("marketing:manage" in current_user.permissions),
        ),
        overview=overview,
        campaigns=summaries,
        coupons=coupons_out,
        filter_options=MarketingFilterOptions(
            locations=[
                MarketingLocationOption(
                    location_id=l.public_id,
                    location_code=l.location_code,
                    location_name=l.location_name,
                    location_type=l.location_type,
                )
                for l in locs
            ],
            categories=cats,
            products=[
                MarketingProductOption(
                    product_id=p.public_id,
                    external_product_id=p.external_product_id,
                    product_name=p.product_name,
                    category_name=p.category.name if p.category else "Chưa phân loại",
                    selling_price_vnd=_fmt_vnd(p.selling_price) if p.selling_price is not None else None,
                    unit=p.unit or "đơn vị",
                )
                for p in prods[:200]
            ],
            price_lists=[
                MarketingPriceListOption(
                    price_list_id=pl.public_id,
                    price_list_code=pl.price_list_code,
                    price_list_name=pl.price_list_name,
                    scope_type=pl.scope_type,
                )
                for pl in price_lists
            ],
            customer_segments=seg_opts,
        ),
        recent_events=recent_events,
        methodology_notice_vi=METHODOLOGY_NOTICE_VI,
        outbound_safety_notice_vi=OUTBOUND_SAFETY_NOTICE_VI,
        data_classification=profile.data_classification,  # type: ignore[arg-type]
        is_demo=(profile.data_classification != "REAL_DATA"),
    )


def get_marketing_campaign_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    campaign_public_id: str,
    as_of_date: date | None = None,
) -> MarketingCampaignDetailResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    camp = session.scalar(
        select(MarketingCampaign)
        .options(
            selectinload(MarketingCampaign.locations),
            selectinload(MarketingCampaign.targets),
            selectinload(MarketingCampaign.coupons),
        )
        .where(
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.public_id == campaign_public_id.strip(),
        )
    )
    if camp is None:
        raise MarketingNotFoundError()
    if not _campaign_accessible_by_scope(camp, scope):
        raise LocationAccessDeniedError(
            "Chiến dịch này thuộc cửa hàng nằm ngoài phạm vi chi nhánh được cấp quyền."
        )

    eff_as_of = _resolve_as_of_date(session, source_namespace=ns, explicit_as_of=as_of_date)
    locs_by_id = {
        l.id: l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    prods_by_id = {
        p.id: p
        for p in session.scalars(select(Product).where(Product.source_namespace == ns)).all()
    }
    vars_by_id = {
        v.id: v
        for v in session.scalars(select(ProductVariant).where(ProductVariant.source_namespace == ns)).all()
    }
    pl_by_id = {
        pl.id: pl
        for pl in session.scalars(select(ProductPriceList).where(ProductPriceList.source_namespace == ns)).all()
    }

    ev = _evaluate_campaign(
        session,
        settings=settings,
        source_namespace=ns,
        campaign=camp,
        locs_by_id=locs_by_id,
        prods_by_id=prods_by_id,
        pl_by_id=pl_by_id,
        as_of_date=eff_as_of,
        scope=scope,
        include_deep_detail=True,
    )

    target_views: list[CampaignTargetView] = []
    for t in camp.targets:
        p_obj = prods_by_id.get(t.product_id) if t.product_id else None
        v_obj = vars_by_id.get(t.variant_id) if t.variant_id else None
        target_views.append(
            CampaignTargetView(
                target_id=t.public_id,
                target_type=t.target_type,  # type: ignore[arg-type]
                category_name=t.category_name,
                product_id=p_obj.public_id if p_obj else None,
                external_product_id=p_obj.external_product_id if p_obj else None,
                product_name=p_obj.product_name if p_obj else None,
                variant_id=v_obj.public_id if v_obj else None,
                variant_sku=v_obj.variant_sku if v_obj else None,
                min_quantity=int(t.min_quantity),
                override_discount_value=_fmt_dec(t.override_discount_value),
            )
        )

    ev_rows = session.scalars(
        select(MarketingCampaignEvent)
        .where(
            MarketingCampaignEvent.source_namespace == ns,
            MarketingCampaignEvent.campaign_id == camp.id,
        )
        .order_by(MarketingCampaignEvent.created_at.desc(), MarketingCampaignEvent.id.desc())
        .limit(40)
    ).all()
    actors = _resolve_user_names(session, [e.actor_user_id for e in ev_rows])

    return MarketingCampaignDetailResponse(
        campaign=ev.summary,
        targets=target_views,
        coupons=[_coupon_to_item(cp, camp) for cp in sorted(camp.coupons, key=lambda x: x.coupon_code)],
        windows=ev.windows,
        daily_series=ev.daily_series,
        profitability=ev.profitability,
        cohort_repeat=ev.cohort_repeat,
        demand_forecast=ev.demand_forecast,
        attributed_orders=ev.attributed_orders_items,
        events=[
            MarketingCampaignEventView(
                event_id=e.public_id,
                campaign_id=camp.public_id,
                event_type=e.event_type,
                summary_vi=e.summary_vi,
                actor_display_name=actors.get(e.actor_user_id, "Hệ thống") if e.actor_user_id else "Hệ thống",
                created_at=e.created_at,
            )
            for e in ev_rows
        ],
        methodology_notice_vi=METHODOLOGY_NOTICE_VI,
        outbound_safety_notice_vi=OUTBOUND_SAFETY_NOTICE_VI,
    )


def create_marketing_campaign(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateMarketingCampaignRequest,
) -> MarketingCampaignDetailResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    if payload.dispatch_customer_notifications:
        session.add(
            MarketingCampaignEvent(
                public_id=_gen_id("mke"),
                source_namespace=ns,
                campaign_id=None,
                event_type="OUTBOUND_DISPATCH_BLOCKED",
                summary_vi=(
                    f"Đã chặn yêu cầu gửi thông báo tự động tới khách hàng khi khởi tạo '{payload.campaign_code}'."
                ),
                actor_user_id=current_user.id,
            )
        )
        session.commit()
        raise MarketingConflictError(
            "Hệ thống không tự động gửi thư điện tử hoặc tin nhắn quảng cáo tới khách hàng khi chưa có cấu hình nhà cung cấp và phê duyệt riêng.",
            error_code="OUTBOUND_CUSTOMER_MESSAGING_DISABLED",
        )

    _assert_code_unique_in_namespace(session, source_namespace=ns, code=payload.campaign_code)
    locs = _resolve_campaign_locations_for_write(
        session,
        source_namespace=ns,
        location_scope_mode=payload.location_scope_mode,
        location_ids=payload.location_ids,
        scope=scope,
    )
    targets = _resolve_campaign_targets_for_write(
        session,
        source_namespace=ns,
        target_scope_mode=payload.target_scope_mode,
        targets=payload.targets,
    )
    linked_pl = _resolve_linked_price_list(
        session,
        source_namespace=ns,
        price_list_public_id=payload.linked_price_list_id,
    )

    camp = MarketingCampaign(
        public_id=_gen_id("cmp"),
        source_namespace=ns,
        campaign_code=payload.campaign_code,
        campaign_name=payload.campaign_name,
        description=payload.description,
        campaign_type=payload.campaign_type,
        status=payload.status,
        start_date=payload.start_date,
        end_date=payload.end_date,
        currency=profile.currency,
        discount_value=payload.discount_value,
        min_order_subtotal_vnd=_round_vnd_int(payload.min_order_subtotal_vnd),
        max_discount_amount_vnd=(
            _round_vnd_int(payload.max_discount_amount_vnd)
            if payload.max_discount_amount_vnd is not None
            else None
        ),
        conflict_policy=payload.conflict_policy,
        priority_rank=payload.priority_rank,
        max_stack_discount_pct=payload.max_stack_discount_pct,
        usage_limit_total=payload.usage_limit_total,
        redeemed_orders_count=0,
        per_customer_limit=payload.per_customer_limit,
        budget_cap_vnd=(
            _round_vnd_int(payload.budget_cap_vnd)
            if payload.budget_cap_vnd is not None
            else None
        ),
        fixed_campaign_cost_vnd=_round_vnd_int(payload.fixed_campaign_cost_vnd),
        variable_cost_per_order_vnd=_round_vnd_int(payload.variable_cost_per_order_vnd),
        location_scope_mode=payload.location_scope_mode,
        target_scope_mode=payload.target_scope_mode,
        target_customer_segment=payload.target_customer_segment,
        exposure_channel=payload.exposure_channel,
        linked_price_list_id=linked_pl.id if linked_pl else None,
        delivery_execution_mode="NO_AUTO_CUSTOMER_DELIVERY",
        data_classification=profile.data_classification,
        created_by_user_id=current_user.id,
    )
    session.add(camp)
    session.flush()

    for loc in locs:
        session.add(MarketingCampaignLocation(campaign_id=camp.id, location_id=loc.id))
    for t in targets:
        t.campaign_id = camp.id
        session.add(t)

    session.add(
        MarketingCampaignEvent(
            public_id=_gen_id("mke"),
            source_namespace=ns,
            campaign_id=camp.id,
            event_type="CREATED",
            summary_vi=f"Khởi tạo chiến dịch '{camp.campaign_name}' ({camp.campaign_code}, trạng thái {camp.status}).",
            actor_user_id=current_user.id,
        )
    )
    session.commit()
    session.expire_all()
    return get_marketing_campaign_detail(
        session,
        settings=settings,
        current_user=current_user,
        campaign_public_id=camp.public_id,
    )


def update_marketing_campaign(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    campaign_public_id: str,
    payload: UpdateMarketingCampaignRequest,
) -> MarketingCampaignDetailResponse:
    """Update campaign rules/cost forward-only without mutating any historical OperationalSaleOrder snapshots."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    camp = session.scalar(
        select(MarketingCampaign)
        .options(
            selectinload(MarketingCampaign.locations),
            selectinload(MarketingCampaign.targets),
        )
        .where(
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.public_id == campaign_public_id.strip(),
        )
        .with_for_update()
    )
    if camp is None:
        raise MarketingNotFoundError()
    _ensure_campaign_manageable_by_scope(camp, scope)
    if camp.status == "CANCELLED":
        raise MarketingConflictError("Không thể chỉnh sửa chiến dịch đã hủy.")

    new_start = payload.start_date if payload.start_date is not None else camp.start_date
    new_end = payload.end_date if payload.end_date is not None else camp.end_date
    if new_end < new_start:
        raise InvalidMarketingOperationError("Ngày kết thúc chiến dịch phải lớn hơn hoặc bằng ngày bắt đầu.")

    if payload.campaign_name is not None:
        camp.campaign_name = payload.campaign_name
    if payload.description is not None:
        camp.description = payload.description
    camp.start_date = new_start
    camp.end_date = new_end

    if payload.discount_value is not None:
        if camp.campaign_type == "PERCENT_DISCOUNT" and payload.discount_value > Decimal("100"):
            raise InvalidMarketingOperationError("Mức chiết khấu phần trăm không được vượt quá 100%.")
        camp.discount_value = payload.discount_value
    if payload.min_order_subtotal_vnd is not None:
        camp.min_order_subtotal_vnd = _round_vnd_int(payload.min_order_subtotal_vnd)
    if payload.max_discount_amount_vnd is not None:
        camp.max_discount_amount_vnd = _round_vnd_int(payload.max_discount_amount_vnd)
    if payload.conflict_policy is not None:
        camp.conflict_policy = payload.conflict_policy
    if payload.priority_rank is not None:
        camp.priority_rank = payload.priority_rank
    if payload.max_stack_discount_pct is not None:
        camp.max_stack_discount_pct = payload.max_stack_discount_pct
    if payload.usage_limit_total is not None:
        if payload.usage_limit_total < camp.redeemed_orders_count:
            raise MarketingConflictError(
                f"Hạn mức lượt dùng mới ({payload.usage_limit_total}) nhỏ hơn số đơn đã áp dụng ({camp.redeemed_orders_count})."
            )
        camp.usage_limit_total = payload.usage_limit_total
    if payload.per_customer_limit is not None:
        camp.per_customer_limit = payload.per_customer_limit
    if payload.budget_cap_vnd is not None:
        camp.budget_cap_vnd = _round_vnd_int(payload.budget_cap_vnd)
    if payload.fixed_campaign_cost_vnd is not None:
        camp.fixed_campaign_cost_vnd = _round_vnd_int(payload.fixed_campaign_cost_vnd)
    if payload.variable_cost_per_order_vnd is not None:
        camp.variable_cost_per_order_vnd = _round_vnd_int(payload.variable_cost_per_order_vnd)
    if payload.target_customer_segment is not None:
        camp.target_customer_segment = payload.target_customer_segment
    if payload.exposure_channel is not None:
        camp.exposure_channel = payload.exposure_channel
    if payload.linked_price_list_id is not None:
        pl = _resolve_linked_price_list(
            session,
            source_namespace=ns,
            price_list_public_id=payload.linked_price_list_id,
        )
        camp.linked_price_list_id = pl.id if pl else None

    if payload.location_scope_mode is not None or payload.location_ids is not None:
        eff_loc_mode = payload.location_scope_mode or camp.location_scope_mode
        if payload.location_ids is not None or eff_loc_mode == "ALL_LOCATIONS":
            eff_loc_ids = payload.location_ids if payload.location_ids is not None else []
            locs = _resolve_campaign_locations_for_write(
                session,
                source_namespace=ns,
                location_scope_mode=eff_loc_mode,
                location_ids=eff_loc_ids,
                scope=scope,
            )
            camp.location_scope_mode = eff_loc_mode
            session.query(MarketingCampaignLocation).filter(
                MarketingCampaignLocation.campaign_id == camp.id
            ).delete()
            session.flush()
            for l_obj in locs:
                session.add(MarketingCampaignLocation(campaign_id=camp.id, location_id=l_obj.id))
        else:
            camp.location_scope_mode = eff_loc_mode

    if payload.target_scope_mode is not None or payload.targets is not None:
        eff_t_mode = payload.target_scope_mode or camp.target_scope_mode
        if payload.targets is not None or eff_t_mode == "ALL_STORE":
            eff_targets = payload.targets if payload.targets is not None else []
            new_targets = _resolve_campaign_targets_for_write(
                session,
                source_namespace=ns,
                target_scope_mode=eff_t_mode,
                targets=eff_targets,
            )
            camp.target_scope_mode = eff_t_mode
            session.query(MarketingCampaignTarget).filter(
                MarketingCampaignTarget.campaign_id == camp.id
            ).delete()
            session.flush()
            for t in new_targets:
                t.campaign_id = camp.id
                session.add(t)
        else:
            camp.target_scope_mode = eff_t_mode

    camp.updated_at = _utc_now()
    session.add(
        MarketingCampaignEvent(
            public_id=_gen_id("mke"),
            source_namespace=ns,
            campaign_id=camp.id,
            event_type="UPDATED",
            summary_vi=(
                f"Cập nhật cấu hình chiến dịch '{camp.campaign_code}' "
                "(chỉ áp dụng cho đơn mới, giữ nguyên 100% đơn bán đã chốt trước đó)."
            ),
            actor_user_id=current_user.id,
        )
    )
    session.commit()
    session.expire_all()
    return get_marketing_campaign_detail(
        session,
        settings=settings,
        current_user=current_user,
        campaign_public_id=camp.public_id,
    )


def transition_marketing_campaign_status(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    campaign_public_id: str,
    payload: TransitionCampaignStatusRequest,
) -> MarketingCampaignDetailResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    camp = session.scalar(
        select(MarketingCampaign)
        .options(selectinload(MarketingCampaign.locations))
        .where(
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.public_id == campaign_public_id.strip(),
        )
        .with_for_update()
    )
    if camp is None:
        raise MarketingNotFoundError()
    _ensure_campaign_manageable_by_scope(camp, scope)

    if payload.dispatch_customer_notifications:
        session.add(
            MarketingCampaignEvent(
                public_id=_gen_id("mke"),
                source_namespace=ns,
                campaign_id=camp.id,
                event_type="OUTBOUND_DISPATCH_BLOCKED",
                summary_vi=(
                    f"Đã chặn yêu cầu tự động gửi thông báo khách hàng trên chiến dịch '{camp.campaign_code}'."
                ),
                actor_user_id=current_user.id,
            )
        )
        session.commit()
        raise MarketingConflictError(
            "Hệ thống không tự động gửi thông điệp khuyến mãi tới khách hàng khi chưa có cấu hình nhà cung cấp và phê duyệt riêng.",
            error_code="OUTBOUND_CUSTOMER_MESSAGING_DISABLED",
        )

    if payload.target_status == camp.status:
        return get_marketing_campaign_detail(
            session,
            settings=settings,
            current_user=current_user,
            campaign_public_id=camp.public_id,
        )

    allowed = ALLOWED_STATUS_TRANSITIONS.get(camp.status, frozenset())
    if payload.target_status not in allowed:
        raise MarketingConflictError(
            f"Không thể chuyển trạng thái chiến dịch từ {camp.status} sang {payload.target_status}.",
            error_code="INVALID_CAMPAIGN_STATUS_TRANSITION",
        )

    prev = camp.status
    camp.status = payload.target_status
    camp.updated_at = _utc_now()
    note_suffix = f" — Ghi chú: {payload.reason_note}" if payload.reason_note else ""
    session.add(
        MarketingCampaignEvent(
            public_id=_gen_id("mke"),
            source_namespace=ns,
            campaign_id=camp.id,
            event_type="STATUS_CHANGED",
            summary_vi=f"Chuyển trạng thái chiến dịch '{camp.campaign_code}' từ {prev} sang {camp.status}{note_suffix}.",
            actor_user_id=current_user.id,
        )
    )
    session.commit()
    session.expire_all()
    return get_marketing_campaign_detail(
        session,
        settings=settings,
        current_user=current_user,
        campaign_public_id=camp.public_id,
    )


def create_marketing_coupon(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    campaign_public_id: str,
    payload: CreateMarketingCouponRequest,
) -> MarketingCouponItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    camp = session.scalar(
        select(MarketingCampaign)
        .options(selectinload(MarketingCampaign.locations))
        .where(
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.public_id == campaign_public_id.strip(),
        )
        .with_for_update()
    )
    if camp is None:
        raise MarketingNotFoundError()
    _ensure_campaign_manageable_by_scope(camp, scope)
    if camp.status in ("ENDED", "CANCELLED"):
        raise MarketingConflictError("Không thể phát hành mã ưu đãi mới cho chiến dịch đã kết thúc hoặc đã hủy.")

    _assert_code_unique_in_namespace(session, source_namespace=ns, code=payload.coupon_code)

    cpn = MarketingCoupon(
        public_id=_gen_id("cpn"),
        source_namespace=ns,
        campaign_id=camp.id,
        coupon_code=payload.coupon_code,
        coupon_label=payload.coupon_label,
        status="ACTIVE",
        min_order_subtotal_vnd=(
            _round_vnd_int(payload.min_order_subtotal_vnd)
            if payload.min_order_subtotal_vnd is not None
            else None
        ),
        max_redemptions=payload.max_redemptions,
        redeemed_count=0,
        per_customer_limit=payload.per_customer_limit,
        created_by_user_id=current_user.id,
    )
    session.add(cpn)
    session.add(
        MarketingCampaignEvent(
            public_id=_gen_id("mke"),
            source_namespace=ns,
            campaign_id=camp.id,
            event_type="COUPON_CREATED",
            summary_vi=f"Phát hành mã ưu đãi '{cpn.coupon_code}' thuộc chiến dịch '{camp.campaign_code}'.",
            actor_user_id=current_user.id,
        )
    )
    session.commit()
    session.refresh(cpn)
    return _coupon_to_item(cpn, camp)


def update_marketing_coupon(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    coupon_public_id: str,
    payload: UpdateMarketingCouponRequest,
) -> MarketingCouponItem:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    cpn = session.scalar(
        select(MarketingCoupon)
        .where(
            MarketingCoupon.source_namespace == ns,
            MarketingCoupon.public_id == coupon_public_id.strip(),
        )
        .with_for_update()
    )
    if cpn is None:
        raise MarketingNotFoundError("Không tìm thấy mã ưu đãi.")
    camp = session.scalar(
        select(MarketingCampaign)
        .options(selectinload(MarketingCampaign.locations))
        .where(MarketingCampaign.id == cpn.campaign_id)
    )
    if camp is None:
        raise MarketingNotFoundError()
    _ensure_campaign_manageable_by_scope(camp, scope)

    if payload.max_redemptions is not None:
        if payload.max_redemptions < cpn.redeemed_count:
            raise MarketingConflictError(
                f"Trần lượt dùng mới ({payload.max_redemptions}) nhỏ hơn số lượt đã dùng ({cpn.redeemed_count})."
            )
        cpn.max_redemptions = payload.max_redemptions
    if payload.coupon_label is not None:
        cpn.coupon_label = payload.coupon_label
    if payload.min_order_subtotal_vnd is not None:
        cpn.min_order_subtotal_vnd = _round_vnd_int(payload.min_order_subtotal_vnd)
    if payload.per_customer_limit is not None:
        cpn.per_customer_limit = payload.per_customer_limit
    if payload.status is not None and payload.status != cpn.status:
        prev = cpn.status
        cpn.status = payload.status
        session.add(
            MarketingCampaignEvent(
                public_id=_gen_id("mke"),
                source_namespace=ns,
                campaign_id=camp.id,
                event_type="COUPON_STATUS_CHANGED",
                summary_vi=f"Chuyển trạng thái mã ưu đãi '{cpn.coupon_code}' từ {prev} sang {cpn.status}.",
                actor_user_id=current_user.id,
            )
        )
    cpn.updated_at = _utc_now()
    session.commit()
    session.refresh(cpn)
    return _coupon_to_item(cpn, camp)


def import_marketing_attributions_csv(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ImportMarketingAttributionsRequest,
) -> ImportMarketingAttributionsResponse:
    """Import explicit order-to-campaign attributions in research namespaces while protecting legacy datasets."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    if ns in PROTECTED_LEGACY_NAMESPACES:
        raise MarketingConflictError(
            "Không gian dữ liệu gốc không cho phép nạp chồng quy thuộc chiến dịch giả lập; "
            "vui lòng sử dụng không gian dữ liệu nghiên cứu riêng.",
            error_code="LEGACY_NAMESPACE_BACKFILL_FORBIDDEN",
        )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Chỉ tài khoản quản trị phạm vi toàn hệ thống mới được nhập tệp quy thuộc chiến dịch."
        )

    reader = csv.DictReader(io.StringIO(payload.csv_text.strip()))
    required_cols = {"order_id", "campaign_code"}
    if not reader.fieldnames or not required_cols.issubset({c.strip() for c in reader.fieldnames if c}):
        raise InvalidMarketingOperationError(
            "Tệp CSV cần có tối thiểu các cột 'order_id' và 'campaign_code' (tùy chọn 'coupon_code', 'attributed_discount_vnd')."
        )

    camps_by_code = {
        c.campaign_code.upper(): c
        for c in session.scalars(select(MarketingCampaign).where(MarketingCampaign.source_namespace == ns)).all()
    }
    cpns_by_code = {
        cp.coupon_code.upper(): cp
        for cp in session.scalars(select(MarketingCoupon).where(MarketingCoupon.source_namespace == ns)).all()
    }
    channel_to_loc = _resolve_channel_to_location_map(session, ns)

    imported = 0
    skipped = 0
    rejected = 0
    reasons: list[str] = []

    for row_num, row in enumerate(reader, start=2):
        order_ref = (row.get("order_id") or "").strip()
        camp_code = (row.get("campaign_code") or "").strip().upper()
        cpn_code = (row.get("coupon_code") or "").strip().upper()
        raw_disc = (row.get("attributed_discount_vnd") or "0").strip()

        if not order_ref or not camp_code:
            rejected += 1
            if len(reasons) < 15:
                reasons.append(f"Dòng {row_num}: thiếu mã đơn hàng hoặc mã chiến dịch.")
            continue

        camp = camps_by_code.get(camp_code)
        if camp is None:
            rejected += 1
            if len(reasons) < 15:
                reasons.append(f"Dòng {row_num}: không tìm thấy chiến dịch '{camp_code}'.")
            continue

        cpn = cpns_by_code.get(cpn_code) if cpn_code else None
        if cpn_code and (cpn is None or cpn.campaign_id != camp.id):
            rejected += 1
            if len(reasons) < 15:
                reasons.append(f"Dòng {row_num}: mã ưu đãi '{cpn_code}' không thuộc chiến dịch '{camp_code}'.")
            continue

        try:
            disc_dec = _round_vnd_int(Decimal(raw_disc))
            if disc_dec < Decimal("0"):
                raise ValueError("negative")
        except Exception:  # noqa: BLE001
            rejected += 1
            if len(reasons) < 15:
                reasons.append(f"Dòng {row_num}: giá trị giảm giá '{raw_disc}' không hợp lệ.")
            continue

        op_sale = session.scalar(
            select(OperationalSaleOrder).where(
                OperationalSaleOrder.source_namespace == ns,
                OperationalSaleOrder.sale_code == order_ref,
                OperationalSaleOrder.status == "CONFIRMED",
            )
        )
        so = (
            None
            if op_sale is not None
            else session.scalar(
                select(SalesOrder).where(
                    SalesOrder.source_namespace == ns,
                    SalesOrder.external_order_id == order_ref,
                )
            )
        )
        if op_sale is None and so is None:
            rejected += 1
            if len(reasons) < 15:
                reasons.append(f"Dòng {row_num}: không tìm thấy đơn hàng '{order_ref}'.")
            continue

        if op_sale is not None:
            dup = session.scalar(
                select(MarketingOrderAttribution.id).where(
                    MarketingOrderAttribution.campaign_id == camp.id,
                    MarketingOrderAttribution.operational_sale_id == op_sale.id,
                )
            )
            if dup is not None:
                skipped += 1
                continue
            gross = _round_vnd_int(op_sale.subtotal_amount)
            capped_disc = min(gross, disc_dec if disc_dec > 0 else _round_vnd_int(op_sale.total_discount_amount))
            session.add(
                MarketingOrderAttribution(
                    public_id=_gen_id("mka"),
                    source_namespace=ns,
                    campaign_id=camp.id,
                    coupon_id=cpn.id if cpn else None,
                    operational_sale_id=op_sale.id,
                    sales_order_id=op_sale.linked_sales_order_id,
                    location_id=op_sale.location_id,
                    order_date=op_sale.sale_date,
                    external_customer_ref=op_sale.external_customer_ref,
                    gross_subtotal_vnd=gross,
                    attributed_discount_vnd=capped_disc,
                    net_revenue_vnd=_round_vnd_int(op_sale.net_revenue_amount),
                    attribution_source="EXPLICIT_RESEARCH_IMPORT",
                    idempotency_key=f"csv:{camp.public_id}:op:{op_sale.id}",
                    provenance_note=payload.provenance_note,
                    data_classification=payload.data_classification,
                    created_by_user_id=current_user.id,
                )
            )
        elif so is not None:
            dup = session.scalar(
                select(MarketingOrderAttribution.id).where(
                    MarketingOrderAttribution.campaign_id == camp.id,
                    MarketingOrderAttribution.sales_order_id == so.id,
                )
            )
            if dup is not None:
                skipped += 1
                continue
            net_so = _round_vnd_int(so.total_revenue)
            gross_so = net_so + disc_dec
            session.add(
                MarketingOrderAttribution(
                    public_id=_gen_id("mka"),
                    source_namespace=ns,
                    campaign_id=camp.id,
                    coupon_id=cpn.id if cpn else None,
                    operational_sale_id=None,
                    sales_order_id=so.id,
                    location_id=channel_to_loc.get(so.channel or ""),
                    order_date=so.order_date,
                    external_customer_ref=None,
                    gross_subtotal_vnd=gross_so,
                    attributed_discount_vnd=disc_dec,
                    net_revenue_vnd=net_so,
                    attribution_source="EXPLICIT_RESEARCH_IMPORT",
                    idempotency_key=f"csv:{camp.public_id}:so:{so.id}",
                    provenance_note=payload.provenance_note,
                    data_classification=payload.data_classification,
                    created_by_user_id=current_user.id,
                )
            )

        camp.redeemed_orders_count = int(camp.redeemed_orders_count) + 1
        if cpn is not None:
            cpn.redeemed_count = int(cpn.redeemed_count) + 1
        imported += 1

    if imported > 0:
        session.add(
            MarketingCampaignEvent(
                public_id=_gen_id("mke"),
                source_namespace=ns,
                campaign_id=None,
                event_type="RESEARCH_ATTRIBUTIONS_IMPORTED",
                summary_vi=f"Đã nhập {imported} liên kết đơn hàng – chiến dịch từ tệp CSV ({payload.provenance_note}).",
                actor_user_id=current_user.id,
            )
        )
    session.commit()
    return ImportMarketingAttributionsResponse(
        imported_count=imported,
        skipped_duplicate_count=skipped,
        rejected_count=rejected,
        rejected_reasons=reasons,
        data_classification=payload.data_classification,  # type: ignore[arg-type]
    )


def get_marketing_research_facts(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    product_id: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 250,
) -> MarketingResearchFactsResponse:
    """Export daily (date, location, product) price-history + discount allocation facts for downstream causal/elasticity research."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    eff_end = end_date or _resolve_as_of_date(session, source_namespace=ns, explicit_as_of=None)
    eff_start = start_date or (eff_end - timedelta(days=89))
    if eff_end < eff_start:
        raise InvalidMarketingOperationError("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.")

    filter_loc_int: int | None = None
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise MarketingNotFoundError("Không tìm thấy điểm bán đã chọn.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        filter_loc_int = loc.id

    filter_prod_int: int | None = None
    if product_id and product_id.strip():
        p = resolve_product_by_identifier(session, source_namespace=ns, product_ref=product_id.strip())
        filter_prod_int = p.id

    orders = _load_unified_orders_in_range(
        session,
        source_namespace=ns,
        date_from=eff_start,
        date_to=eff_end,
        scope=scope,
    )
    if filter_loc_int is not None:
        orders = [o for o in orders if o.location_id == filter_loc_int]

    prods_by_id = {
        p.id: p
        for p in session.scalars(
            select(Product)
            .options(selectinload(Product.category))
            .where(Product.source_namespace == ns)
        ).all()
    }
    locs_by_id = {
        l.id: l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }

    # Price list items & price audits in namespace
    pl_items = session.scalars(
        select(ProductPriceListItem)
        .join(ProductPriceList, ProductPriceList.id == ProductPriceListItem.price_list_id)
        .where(
            ProductPriceListItem.source_namespace == ns,
            ProductPriceList.is_active.is_(True),
        )
        .order_by(ProductPriceListItem.effective_from.desc())
    ).all()
    pl_by_id = {
        pl.id: pl
        for pl in session.scalars(select(ProductPriceList).where(ProductPriceList.source_namespace == ns)).all()
    }
    pl_items_by_prod: dict[int, list[ProductPriceListItem]] = defaultdict(list)
    for pli in pl_items:
        pl_items_by_prod[pli.product_id].append(pli)

    audit_rows = session.scalars(
        select(ProductPriceAudit).where(ProductPriceAudit.source_namespace == ns)
    ).all()
    audit_dates_by_prod: dict[int, set[date]] = defaultdict(set)
    for ar in audit_rows:
        d_ev = ar.effective_from or ar.created_at.date()
        audit_dates_by_prod[ar.product_id].add(d_ev)

    # Campaigns & attributions lookup
    camps = [
        c
        for c in session.scalars(
            select(MarketingCampaign)
            .options(
                selectinload(MarketingCampaign.locations),
                selectinload(MarketingCampaign.targets),
                selectinload(MarketingCampaign.coupons),
            )
            .where(MarketingCampaign.source_namespace == ns)
        ).all()
        if _campaign_accessible_by_scope(c, scope)
    ]
    attr_rows = session.scalars(
        select(MarketingOrderAttribution).where(MarketingOrderAttribution.source_namespace == ns)
    ).all()
    camp_by_int = {c.id: c for c in camps}
    op_attr_codes: dict[int, set[str]] = defaultdict(set)
    so_attr_codes: dict[int, set[str]] = defaultdict(set)
    so_attr_disc: dict[int, Decimal] = defaultdict(lambda: Decimal("0"))
    for ar in attr_rows:
        c_obj = camp_by_int.get(ar.campaign_id)
        if c_obj is None:
            continue
        if ar.operational_sale_id is not None:
            op_attr_codes[ar.operational_sale_id].add(c_obj.campaign_code)
        if ar.sales_order_id is not None:
            so_attr_codes[ar.sales_order_id].add(c_obj.campaign_code)
            so_attr_disc[ar.sales_order_id] += _round_vnd_int(ar.attributed_discount_vnd)

    # Aggregate daily (fact_date, location_id, product_id)
    buckets: dict[tuple[date, int | None, int], dict[str, object]] = {}
    for o in orders:
        matched_codes: set[str] = set()
        if o.operational_sale_id is not None and o.operational_sale_id in op_attr_codes:
            matched_codes.update(op_attr_codes[o.operational_sale_id])
        if o.sales_order_id is not None and o.sales_order_id in so_attr_codes:
            matched_codes.update(so_attr_codes[o.sales_order_id])
        if o.external_campaign_code:
            for c in camps:
                if o.external_campaign_code.upper() in _build_campaign_codes_set(c):
                    matched_codes.add(c.campaign_code)

        is_att_order = len(matched_codes) > 0
        extra_so_disc = (
            so_attr_disc.get(o.sales_order_id, Decimal("0"))
            if (o.sales_order_id is not None and o.discount_vnd == Decimal("0"))
            else Decimal("0")
        )
        ord_net_total = sum((ln.net_revenue_vnd for ln in o.lines), Decimal("0"))

        for ln in o.lines:
            if ln.product_id is None:
                continue
            if filter_prod_int is not None and ln.product_id != filter_prod_int:
                continue
            key = (o.order_date, o.location_id, ln.product_id)
            b = buckets.get(key)
            if b is None:
                b = {
                    "loc_name": o.location_name,
                    "gross": Decimal("0"),
                    "disc": Decimal("0"),
                    "net_after_ret": Decimal("0"),
                    "att_orders": set(),
                    "unatt_orders": set(),
                    "att_units": 0,
                    "unatt_units": 0,
                    "ret_units": 0,
                    "ver_cogs": Decimal("0"),
                    "ver_units": 0,
                    "unver_lines": 0,
                    "codes": set(),
                }
                buckets[key] = b

            ln_extra_disc = (
                _round_vnd_int(extra_so_disc * ln.net_revenue_vnd / ord_net_total)
                if (extra_so_disc > Decimal("0") and ord_net_total > Decimal("0"))
                else Decimal("0")
            )
            b["gross"] = Decimal(b["gross"]) + ln.gross_subtotal_vnd + ln_extra_disc  # type: ignore[arg-type]
            b["disc"] = Decimal(b["disc"]) + ln.discount_vnd + ln_extra_disc  # type: ignore[arg-type]
            b["net_after_ret"] = Decimal(b["net_after_ret"]) + max(  # type: ignore[arg-type]
                Decimal("0"), ln.net_revenue_vnd - ln.reversed_return_revenue_vnd
            )
            b["ret_units"] = int(b["ret_units"]) + ln.returned_qty  # type: ignore[arg-type]

            if is_att_order:
                b["att_orders"].add(o.key)  # type: ignore[attr-defined]
                b["att_units"] = int(b["att_units"]) + ln.quantity  # type: ignore[arg-type]
                b["codes"].update(matched_codes)  # type: ignore[attr-defined]
            else:
                b["unatt_orders"].add(o.key)  # type: ignore[attr-defined]
                b["unatt_units"] = int(b["unatt_units"]) + ln.quantity  # type: ignore[arg-type]

            if ln.cost_verified and ln.cogs_after_returns_vnd is not None:
                b["ver_cogs"] = Decimal(b["ver_cogs"]) + ln.cogs_after_returns_vnd  # type: ignore[arg-type]
                b["ver_units"] = int(b["ver_units"]) + max(0, ln.quantity - ln.returned_qty)  # type: ignore[arg-type]
            else:
                b["unver_lines"] = int(b["unver_lines"]) + 1  # type: ignore[arg-type]

    rows_out: list[MarketingPriceAllocationFactRow] = []
    for (f_date, loc_int, prod_int), b in sorted(
        buckets.items(), key=lambda kv: (kv[0][0], kv[0][1] or 0, kv[0][2]), reverse=True
    )[: max(1, min(limit, 1000))]:
        p_obj = prods_by_id[prod_int]
        l_obj = locs_by_id.get(loc_int) if loc_int is not None else None
        cat_base = _round_vnd_int(p_obj.selling_price) if p_obj.selling_price is not None else None

        # Effective list price on f_date without future leakage
        eff_list = cat_base
        for pli in pl_items_by_prod.get(prod_int, []):
            if pli.effective_from <= f_date and (pli.effective_to is None or pli.effective_to >= f_date):
                pl = pl_by_id.get(pli.price_list_id)
                if pl is not None and (pl.scope_type == "GLOBAL" or (pl.scope_type == "LOCATION" and pl.location_id == loc_int)):
                    eff_list = _round_vnd_int(pli.unit_price)
                    break

        # Active campaigns covering (f_date, loc_int, prod_int)
        active_codes_day: set[str] = set(b["codes"])  # type: ignore[arg-type]
        p_cat_low = (p_obj.category.name if p_obj.category else "Chưa phân loại").strip().lower()
        for c in camps:
            if c.status in ("ACTIVE", "ENDED") and c.start_date <= f_date <= c.end_date:
                if c.location_scope_mode == "SELECTED_LOCATIONS":
                    if loc_int is None or all(cl.location_id != loc_int for cl in c.locations):
                        continue
                if c.target_scope_mode == "CATEGORY":
                    if all((t.category_name or "").strip().lower() != p_cat_low for t in c.targets):
                        continue
                elif c.target_scope_mode == "PRODUCT":
                    if all(t.product_id != prod_int for t in c.targets):
                        continue
                active_codes_day.add(c.campaign_code)

        tot_sold_u = int(b["att_units"]) + int(b["unatt_units"])  # type: ignore[arg-type]
        net_sold_u = max(1, tot_sold_u - int(b["ret_units"]))  # type: ignore[arg-type]
        gross_d = Decimal(b["gross"])  # type: ignore[arg-type]
        disc_d = Decimal(b["disc"])  # type: ignore[arg-type]
        net_d = Decimal(b["net_after_ret"])  # type: ignore[arg-type]
        realized_unit = _round_vnd_int(net_d / Decimal(net_sold_u))
        depth_pct = round(float(disc_d * Decimal("100") / gross_d), 2) if gross_d > Decimal("0") else 0.0

        ver_u = int(b["ver_units"])  # type: ignore[arg-type]
        unver_l = int(b["unver_lines"])  # type: ignore[arg-type]
        if unver_l == 0 and ver_u > 0:
            c_status = "FULL_VERIFIED"
            ver_unit_cost = _fmt_vnd(Decimal(b["ver_cogs"]) / Decimal(ver_u))  # type: ignore[arg-type]
        elif ver_u > 0:
            c_status = "PARTIAL_VERIFIED"
            ver_unit_cost = _fmt_vnd(Decimal(b["ver_cogs"]) / Decimal(ver_u))  # type: ignore[arg-type]
        else:
            c_status = "NO_VERIFIED_COST"
            ver_unit_cost = None

        rows_out.append(
            MarketingPriceAllocationFactRow(
                fact_date=f_date,
                location_id=l_obj.public_id if l_obj else None,
                location_name=str(b["loc_name"]),
                product_id=p_obj.public_id,
                external_product_id=p_obj.external_product_id,
                product_name=p_obj.product_name,
                category_name=p_obj.category.name if p_obj.category else "Chưa phân loại",
                catalog_base_price_vnd=_fmt_vnd(cat_base) if cat_base is not None else None,
                effective_list_price_vnd=_fmt_vnd(eff_list) if eff_list is not None else None,
                price_audit_changed_on_day=(f_date in audit_dates_by_prod.get(prod_int, set())),
                realized_avg_unit_price_vnd=_fmt_vnd(realized_unit),
                gross_subtotal_vnd=_fmt_vnd(gross_d),
                allocated_discount_vnd=_fmt_vnd(disc_d),
                effective_discount_depth_pct=depth_pct,
                active_campaign_codes=sorted(active_codes_day),
                attributed_orders_count=len(b["att_orders"]),  # type: ignore[arg-type]
                unattributed_orders_count=len(b["unatt_orders"]),  # type: ignore[arg-type]
                attributed_units_sold=int(b["att_units"]),  # type: ignore[arg-type]
                unattributed_units_sold=int(b["unatt_units"]),  # type: ignore[arg-type]
                returned_units_count=int(b["ret_units"]),  # type: ignore[arg-type]
                net_revenue_after_returns_vnd=_fmt_vnd(net_d),
                verified_unit_cost_vnd=ver_unit_cost,
                cost_coverage_status=c_status,  # type: ignore[arg-type]
            )
        )

    return MarketingResearchFactsResponse(
        source_namespace=ns,
        currency=profile.currency,
        start_date=eff_start,
        end_date=eff_end,
        total_rows=len(rows_out),
        price_audit_events_count=len(audit_rows),
        rows=rows_out,
        leakage_guard_note_vi=(
            "Giá niêm yết hiệu lực và trạng thái chiến dịch tại mỗi ngày chỉ tra cứu các bản ghi có hiệu lực đến đúng ngày đó "
            "(không nhìn trước tương lai); đơn giá vốn thiếu xác thực giữ trống thay vì gán 0 ₫."
        ),
        downstream_consumer_note_vi=(
            "Bảng dữ liệu giá – chiết khấu – sản lượng đã tách riêng đơn gắn mã ưu đãi và đơn tự nhiên, sẵn sàng làm đầu vào "
            "cho phân tích độ co giãn giá và đối chứng nhân quả ở bước tiếp theo."
        ),
        data_classification=profile.data_classification,  # type: ignore[arg-type]
    )
