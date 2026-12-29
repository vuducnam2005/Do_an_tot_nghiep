"""Product Recommender Engine: Market Basket Association Rules, Cross/Up-Sell, Consent-Gated Personalized Ranking & Temporal Top-K Evaluation (RECOMMEND-63).

Strictly separated from `app.modules.recommendations` (DS-06 business alert rules).
Never reads `CustomerPiiIdentity`; never auto-executes POS sales or purchase orders; never claims causal revenue lift or online storefront CTR.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, ROUND_HALF_UP
import itertools
import json
import math
import secrets
from typing import Iterable, Sequence

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.core.business_time import vietnam_today
from app.core.config import Settings
from app.core.errors import (
    InvalidRecommenderOperationError,
    LocationAccessDeniedError,
    RecommenderConflictError,
    RecommenderNotFoundError,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.customers.models import (
    CustomerOrderLink,
    CustomerPrivacyPolicy,
    CustomerProfile,
)
from app.modules.finance.models import SalesCustomerReturn, SalesCustomerReturnLine
from app.modules.inventory.lot_flow import lot_stock_map, sellable_units
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.marketing.models import MarketingCampaign
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.organization.service import ensure_org_baseline_for_namespace
from app.modules.product_recommender.models import (
    RecommenderEvalRun,
    RecommenderFeedbackEvent,
    RecommenderMerchandisingRule,
    RecommenderPolicy,
)
from app.modules.product_recommender.schemas import (
    BasketAssociationRuleItem,
    BasketSuggestionsRequest,
    BasketSuggestionsResponse,
    CandidateEvalMetricsItem,
    CreateMerchandisingRuleRequest,
    InStockStatus,
    MerchandisingRulePublic,
    PersonalizedStrategy,
    PersonalizedSuggestionCard,
    PersonalizedSuggestionsRequest,
    PersonalizedSuggestionsResponse,
    ProductRecommenderOverviewSummaryResponse,
    ProductRecommenderWorkspaceResponse,
    ProductSuggestionCard,
    RecommenderCatalogProductOption,
    RecommenderCustomerOption,
    RecommenderEvalRunPublic,
    RecommenderEvaluationResponse,
    RecommenderFeedbackPublic,
    RecommenderFilterOptions,
    RecommenderLocationOption,
    RecommenderPermissionsPublic,
    RecommenderPolicyPublic,
    SubmitRecommenderFeedbackRequest,
    TriggerRecommenderEvalRequest,
    UpdateMerchandisingRuleRequest,
    UpdateRecommenderPolicyRequest,
    UpsellSuggestionCard,
)
from app.modules.products.models import Product, ProductCategory
from app.modules.sales.models import (
    OperationalSaleLine,
    OperationalSaleOrder,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.profiles import resolve_sales_source_profile

BASKET_METHODOLOGY_NOTE_VI = (
    "Luật mua kèm (tỷ lệ xuất hiện chung, độ chụm mua kèm và hệ số mua chung) được trích xuất từ các hóa đơn đồng xuất hiện thực tế trong phạm vi lọc "
    "mà không cần mã khách hàng cá nhân. Hệ số mua chung phản ánh tần suất đi kèm cao gấp bao nhiêu lần so với ngẫu nhiên độc lập "
    "(không phải tác động nhân quả lên tổng doanh thu). Hệ thống chỉ gợi ý để nhân viên tham khảo, chưa tự động thêm vào đơn bán."
)

PERSONALIZED_METHODOLOGY_NOTE_VI = (
    "Gợi ý cá nhân hóa kết hợp lịch sử mua của khách hàng đã đồng thuận phân tích (không đọc họ tên, số điện thoại hay thư điện tử), "
    "độ tương đồng hành vi đồng mua, sở thích ngành hàng – phân khúc giá và cơ chế cân bằng độ đa dạng danh mục. "
    "Hệ thống chỉ đề xuất tham khảo, không tự động giao dịch hay gửi thông điệp ra bên ngoài."
)

MODEL_LABELS_VI: dict[str, str] = {
    "popularity_baseline": "Đối chứng phổ biến toàn cục",
    "category_complement_baseline": "Đối chứng bổ trợ khác ngành hàng",
    "association_lift_confidence": "Luật kết hợp giỏ hàng (độ chụm × hệ số mua chung)",
    "hybrid_basket_mmr": "Tổ hợp luật mua kèm + tương đồng danh mục + đa dạng hóa",
    "content_affinity_ranker": "Tương đồng nội dung ngành hàng & tầm giá",
    "collaborative_item_knn": "Lọc cộng tác tương đồng hành vi giữa các mặt hàng",
    "hybrid_personalized_mmr": "Tổ hợp cá nhân hóa đa nguồn + đa dạng hóa",
}


def _round_vnd(val: Decimal) -> Decimal:
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _fmt_pct(num: float) -> str:
    return f"{max(0.0, num):.2f}"


def _fmt_score(num: float) -> str:
    return f"{num:.4f}"


@dataclass(frozen=True)
class _CatalogItemMeta:
    db_id: int
    public_id: str
    external_product_id: str
    product_name: str
    category: str
    unit: str
    selling_price_vnd: Decimal
    price_tier: str  # ECONOMY | STANDARD | PREMIUM
    in_stock_status: InStockStatus
    sellable_qty: int | None
    active_campaign_badge_vi: str | None


@dataclass(frozen=True)
class _UnifiedBasketRecord:
    order_key: str
    order_date: date
    items: tuple[str, ...]  # sorted distinct external_product_id
    customer_db_id: int | None


@dataclass(frozen=True)
class _PairRuleStats:
    anchor_ext_id: str
    target_ext_id: str
    pair_count: int
    anchor_count: int
    target_count: int
    total_baskets: int
    support: float
    confidence: float
    lift: float


def _find_product_by_ref(
    session: Session,
    source_namespace: str,
    product_ref: str,
) -> Product | None:
    cleaned = (product_ref or "").strip()
    if not cleaned:
        return None
    return session.scalar(
        select(Product).where(
            Product.source_namespace == source_namespace,
            (Product.public_id == cleaned) | (Product.external_product_id == cleaned),
        )
    )


def _ensure_policy_in_tx(session: Session, source_namespace: str) -> RecommenderPolicy:
    row = session.scalar(
        select(RecommenderPolicy).where(RecommenderPolicy.source_namespace == source_namespace)
    )
    if row is not None:
        return row
    row = RecommenderPolicy(
        public_id=f"rpol_{secrets.token_hex(8)}",
        source_namespace=source_namespace,
        min_pair_support_count=3,
        min_confidence=Decimal("0.0500"),
        min_lift=Decimal("1.0500"),
        upsell_min_price_ratio=Decimal("1.10"),
        upsell_max_price_ratio=Decimal("2.50"),
        default_top_k=5,
        mmr_diversity_lambda=Decimal("0.70"),
        exclude_out_of_stock=True,
        lookback_days=365,
    )
    session.add(row)
    session.flush()
    return row


def _policy_to_public(row: RecommenderPolicy) -> RecommenderPolicyPublic:
    return RecommenderPolicyPublic(
        policy_id=row.public_id,
        source_namespace=row.source_namespace,
        min_pair_support_count=row.min_pair_support_count,
        min_confidence=f"{Decimal(row.min_confidence):.4f}",
        min_lift=f"{Decimal(row.min_lift):.4f}",
        upsell_min_price_ratio=f"{Decimal(row.upsell_min_price_ratio):.2f}",
        upsell_max_price_ratio=f"{Decimal(row.upsell_max_price_ratio):.2f}",
        default_top_k=row.default_top_k,
        mmr_diversity_lambda=f"{Decimal(row.mmr_diversity_lambda):.2f}",
        exclude_out_of_stock=bool(row.exclude_out_of_stock),
        lookback_days=row.lookback_days,
        updated_at=row.updated_at,
    )


def _resolve_scoped_location(
    session: Session,
    *,
    source_namespace: str,
    scope: UserLocationScope,
    requested_location_id: str | None,
) -> tuple[OrgLocation | None, list[int] | None, str]:
    ensure_org_baseline_for_namespace(session, source_namespace=source_namespace)
    if requested_location_id:
        assert_location_id_permitted(scope, requested_location_id)
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.public_id == requested_location_id,
            )
        )
        if loc is None:
            raise RecommenderNotFoundError(
                "Không tìm thấy điểm bán/chi nhánh được chọn trong không gian dữ liệu hiện tại.",
                error_code="LOCATION_NOT_FOUND",
            )
        return loc, [int(loc.id)], loc.location_name

    if scope.enforced and not scope.has_all_access:
        allowed_ids = [int(x) for x in scope.allowed_location_ids]
        if len(allowed_ids) == 1:
            loc_single = session.get(OrgLocation, allowed_ids[0])
            lbl = loc_single.location_name if loc_single else "Chi nhánh được phân quyền"
            return loc_single, allowed_ids, lbl
        return None, allowed_ids, f"{len(allowed_ids)} chi nhánh được phân quyền"

    return None, None, "Toàn bộ hệ thống cửa hàng"


def _load_catalog_metadata(
    session: Session,
    *,
    source_namespace: str,
    allowed_location_ids: list[int] | None,
    as_of_date: date,
) -> dict[str, _CatalogItemMeta]:
    cat_rows = session.scalars(
        select(ProductCategory).where(ProductCategory.source_namespace == source_namespace)
    ).all()
    cat_name_by_id = {int(c.id): c.name for c in cat_rows}

    prods = session.scalars(
        select(Product)
        .where(
            Product.source_namespace == source_namespace,
            Product.status == "ACTIVE",
        )
        .order_by(Product.external_product_id.asc())
    ).all()
    if not prods:
        return {}

    has_cutover = (
        session.scalar(
            select(StockCutoverRun.id)
            .where(
                StockCutoverRun.source_namespace == source_namespace,
                StockCutoverRun.status == "APPLIED",
            )
            .limit(1)
        )
        is not None
    )

    sellable_by_prod_id: dict[int, int] = defaultdict(int)
    if has_cutover:
        bal_stmt = select(StockBalance).where(StockBalance.source_namespace == source_namespace)
        if allowed_location_ids is not None:
            if allowed_location_ids:
                bal_stmt = bal_stmt.where(StockBalance.location_id.in_(allowed_location_ids))
            else:
                bal_stmt = bal_stmt.where(StockBalance.id == -1)
        lots = lot_stock_map(session, source_namespace=source_namespace, location_ids=allowed_location_ids)
        for b in session.scalars(bal_stmt).all():
            sellable_by_prod_id[int(b.product_id)] += sellable_units(b, lots)

    # Read-only active campaign badges from MARKETING-62 (never auto-applies discounts)
    active_camps = session.scalars(
        select(MarketingCampaign)
        .options(
            selectinload(MarketingCampaign.locations),
            selectinload(MarketingCampaign.targets),
        )
        .where(
            MarketingCampaign.source_namespace == source_namespace,
            MarketingCampaign.status == "ACTIVE",
            MarketingCampaign.start_date <= as_of_date,
            MarketingCampaign.end_date >= as_of_date,
        )
        .order_by(MarketingCampaign.priority_rank.asc(), MarketingCampaign.id.asc())
    ).all()

    def _campaign_badge_for_product(p: Product, cat_name: str) -> str | None:
        for cmp_row in active_camps:
            if cmp_row.location_scope_mode == "SELECTED_LOCATIONS":
                cmp_locs = {int(loc_link.location_id) for loc_link in cmp_row.locations}
                if allowed_location_ids is not None and not cmp_locs.intersection(allowed_location_ids):
                    continue
            t_mode = cmp_row.target_scope_mode
            matched = False
            if t_mode == "ALL_CATALOG":
                matched = True
            elif t_mode == "CATEGORY":
                matched = any(
                    (t.category_name or "").strip().lower() == cat_name.strip().lower()
                    for t in cmp_row.targets
                )
            elif t_mode == "PRODUCT":
                matched = any(t.product_id == p.id for t in cmp_row.targets)
            if matched:
                if cmp_row.campaign_type == "PERCENT_DISCOUNT":
                    pct_txt = f"{Decimal(cmp_row.discount_value).normalize():f}"
                    return f"Đang có ưu đãi -{pct_txt}% ({cmp_row.campaign_code})"
                return f"Đang có ưu đãi ({cmp_row.campaign_code})"
        return None

    # Compute within-category price tertiles for content-based affinity
    prices_by_cat: dict[str, list[Decimal]] = defaultdict(list)
    for p in prods:
        c_name = cat_name_by_id.get(int(p.category_id), "Chưa phân loại") if p.category_id else "Chưa phân loại"
        prices_by_cat[c_name].append(_round_vnd(Decimal(p.selling_price)))

    cat_thresholds: dict[str, tuple[Decimal, Decimal]] = {}
    for c_name, plist in prices_by_cat.items():
        s_prices = sorted(plist)
        low_t = s_prices[len(s_prices) // 3]
        high_t = s_prices[(2 * len(s_prices)) // 3]
        cat_thresholds[c_name] = (low_t, high_t)

    catalog: dict[str, _CatalogItemMeta] = {}
    for p in prods:
        c_name = cat_name_by_id.get(int(p.category_id), "Chưa phân loại") if p.category_id else "Chưa phân loại"
        sell_p = _round_vnd(Decimal(p.selling_price))
        low_t, high_t = cat_thresholds[c_name]
        if sell_p <= low_t and low_t < high_t:
            tier = "ECONOMY"
        elif sell_p >= high_t and high_t > low_t:
            tier = "PREMIUM"
        else:
            tier = "STANDARD"

        if has_cutover:
            sq = sellable_by_prod_id.get(int(p.id), 0)
            st_status: InStockStatus = "IN_STOCK" if sq > 0 else "OUT_OF_STOCK"
        else:
            sq = None
            st_status = "UNTRACKED_LEDGER"

        catalog[p.external_product_id] = _CatalogItemMeta(
            db_id=int(p.id),
            public_id=p.public_id,
            external_product_id=p.external_product_id,
            product_name=p.product_name,
            category=c_name,
            unit=p.unit,
            selling_price_vnd=sell_p,
            price_tier=tier,
            in_stock_status=st_status,
            sellable_qty=sq,
            active_campaign_badge_vi=_campaign_badge_for_product(p, c_name),
        )
    return catalog


def _resolve_latest_order_date(
    session: Session,
    *,
    source_namespace: str,
    allowed_location_ids: list[int] | None,
) -> date | None:
    so_stmt = select(SalesOrder.order_date).where(SalesOrder.source_namespace == source_namespace)
    op_stmt = select(OperationalSaleOrder.sale_date).where(
        OperationalSaleOrder.source_namespace == source_namespace,
        OperationalSaleOrder.status == "CONFIRMED",
    )
    if allowed_location_ids is not None:
        if not allowed_location_ids:
            return None
        ver_channels = list(
            session.scalars(
                select(OrgChannelLocationMapping.legacy_channel).where(
                    OrgChannelLocationMapping.source_namespace == source_namespace,
                    OrgChannelLocationMapping.mapping_status == "VERIFIED",
                    OrgChannelLocationMapping.location_id.in_(allowed_location_ids),
                )
            ).all()
        )
        if ver_channels:
            so_stmt = so_stmt.where(SalesOrder.channel.in_(ver_channels))
        else:
            so_stmt = so_stmt.where(SalesOrder.id == -1)
        op_stmt = op_stmt.where(OperationalSaleOrder.location_id.in_(allowed_location_ids))

    max_so = session.scalar(so_stmt.order_by(desc(SalesOrder.order_date)).limit(1))
    max_op = session.scalar(op_stmt.order_by(desc(OperationalSaleOrder.sale_date)).limit(1))
    candidates = [d for d in (max_so, max_op) if d is not None]
    return max(candidates) if candidates else None


def _load_unified_baskets(
    session: Session,
    *,
    source_namespace: str,
    allowed_location_ids: list[int] | None,
    start_date: date | None,
    end_date: date,
) -> list[_UnifiedBasketRecord]:
    """Load deduplicated order baskets (SalesOrder excluding POS-linked + OperationalSaleOrder net of returns)."""
    if allowed_location_ids is not None and len(allowed_location_ids) == 0:
        return []

    linked_so_subq = (
        select(OperationalSaleOrder.linked_sales_order_id)
        .where(
            OperationalSaleOrder.source_namespace == source_namespace,
            OperationalSaleOrder.linked_sales_order_id.is_not(None),
        )
        .scalar_subquery()
    )

    cust_by_so_id: dict[int, int] = {}
    cust_by_op_id: dict[int, int] = {}
    for link_so_id, link_op_id, c_id in session.execute(
        select(
            CustomerOrderLink.sales_order_id,
            CustomerOrderLink.operational_sale_id,
            CustomerOrderLink.customer_id,
        ).where(CustomerOrderLink.source_namespace == source_namespace)
    ).all():
        if link_so_id is not None:
            cust_by_so_id[int(link_so_id)] = int(c_id)
        if link_op_id is not None:
            cust_by_op_id[int(link_op_id)] = int(c_id)

    so_stmt = (
        select(
            SalesOrder.id,
            SalesOrder.public_id,
            SalesOrder.order_date,
            SalesOrderItem.product_id,
            SalesOrderItem.quantity,
        )
        .join(SalesOrderItem, SalesOrderItem.order_id == SalesOrder.id)
        .where(
            SalesOrder.source_namespace == source_namespace,
            SalesOrder.order_date <= end_date,
            ~SalesOrder.id.in_(linked_so_subq),
        )
    )
    if start_date is not None:
        so_stmt = so_stmt.where(SalesOrder.order_date >= start_date)

    if allowed_location_ids is not None:
        ver_channels = list(
            session.scalars(
                select(OrgChannelLocationMapping.legacy_channel).where(
                    OrgChannelLocationMapping.source_namespace == source_namespace,
                    OrgChannelLocationMapping.mapping_status == "VERIFIED",
                    OrgChannelLocationMapping.location_id.in_(allowed_location_ids),
                )
            ).all()
        )
        if ver_channels:
            so_stmt = so_stmt.where(SalesOrder.channel.in_(ver_channels))
        else:
            so_stmt = so_stmt.where(SalesOrder.id == -1)

    so_grouped: dict[int, tuple[str, date, set[str]]] = {}
    for oid, pub_id, odate, pid_ext, qty in session.execute(so_stmt).all():
        if int(qty) <= 0:
            continue
        oid_int = int(oid)
        entry = so_grouped.get(oid_int)
        if entry is None:
            so_grouped[oid_int] = (str(pub_id), odate, {str(pid_ext)})
        else:
            entry[2].add(str(pid_ext))

    baskets: list[_UnifiedBasketRecord] = []
    for oid_int, (pub_id, odate, item_set) in so_grouped.items():
        if item_set:
            baskets.append(
                _UnifiedBasketRecord(
                    order_key=f"so:{pub_id}",
                    order_date=odate,
                    items=tuple(sorted(item_set)),
                    customer_db_id=cust_by_so_id.get(oid_int),
                )
            )

    # Operational POS confirmed orders net of customer returns (FINANCE-31)
    ret_qty_by_line_id: dict[int, int] = defaultdict(int)
    for r_line_id, r_qty in session.execute(
        select(
            SalesCustomerReturnLine.operational_sale_line_id,
            SalesCustomerReturnLine.return_quantity_sold,
        )
        .join(
            SalesCustomerReturn,
            SalesCustomerReturn.id == SalesCustomerReturnLine.customer_return_id,
        )
        .where(
            SalesCustomerReturn.source_namespace == source_namespace,
            SalesCustomerReturnLine.operational_sale_line_id.is_not(None),
            SalesCustomerReturn.return_date <= end_date,
        )
    ).all():
        ret_qty_by_line_id[int(r_line_id)] += int(r_qty)

    op_stmt = (
        select(
            OperationalSaleOrder.id,
            OperationalSaleOrder.public_id,
            OperationalSaleOrder.sale_date,
            OperationalSaleOrder.customer_mode,
            OperationalSaleOrder.external_customer_ref,
            OperationalSaleLine.id,
            OperationalSaleLine.external_product_id_snapshot,
            OperationalSaleLine.quantity_sold,
        )
        .join(
            OperationalSaleLine,
            OperationalSaleLine.operational_sale_id == OperationalSaleOrder.id,
        )
        .where(
            OperationalSaleOrder.source_namespace == source_namespace,
            OperationalSaleOrder.status == "CONFIRMED",
            OperationalSaleOrder.sale_date <= end_date,
        )
    )
    if start_date is not None:
        op_stmt = op_stmt.where(OperationalSaleOrder.sale_date >= start_date)
    if allowed_location_ids is not None:
        op_stmt = op_stmt.where(OperationalSaleOrder.location_id.in_(allowed_location_ids))

    # Optional fallback lookup by external_customer_ref when CustomerOrderLink wasn't explicitly created
    cust_id_by_ext_ref = {
        str(ext_r): int(cid)
        for cid, ext_r in session.execute(
            select(CustomerProfile.id, CustomerProfile.external_customer_ref).where(
                CustomerProfile.source_namespace == source_namespace
            )
        ).all()
    }

    op_grouped: dict[int, tuple[str, date, set[str], int | None]] = {}
    for op_id, op_pub, s_date, c_mode, ext_cref, ln_id, ext_pid, q_sold in session.execute(op_stmt).all():
        net_q = int(q_sold) - ret_qty_by_line_id.get(int(ln_id), 0)
        if net_q <= 0:
            continue
        op_id_int = int(op_id)
        resolved_cust_id = cust_by_op_id.get(op_id_int)
        if resolved_cust_id is None and c_mode == "EXTERNAL_REF" and ext_cref:
            resolved_cust_id = cust_id_by_ext_ref.get(str(ext_cref).strip())
        entry_op = op_grouped.get(op_id_int)
        if entry_op is None:
            op_grouped[op_id_int] = (str(op_pub), s_date, {str(ext_pid)}, resolved_cust_id)
        else:
            entry_op[2].add(str(ext_pid))

    for _op_id_int, (op_pub, s_date, item_set, c_db_id) in op_grouped.items():
        if item_set:
            baskets.append(
                _UnifiedBasketRecord(
                    order_key=f"op:{op_pub}",
                    order_date=s_date,
                    items=tuple(sorted(item_set)),
                    customer_db_id=c_db_id,
                )
            )

    # Storefront Online Commerce paid/confirmed/completed orders (net of returned quantity)
    from app.modules.commerce.models import CommerceOrder, CommerceOrderItem

    com_stmt = (
        select(
            CommerceOrder.id,
            CommerceOrder.public_id,
            CommerceOrder.created_at,
            CommerceOrder.customer_profile_id,
            Product.external_product_id,
            CommerceOrderItem.quantity,
            CommerceOrderItem.returned_quantity,
        )
        .join(CommerceOrderItem, CommerceOrderItem.order_id == CommerceOrder.id)
        .join(Product, Product.id == CommerceOrderItem.product_id)
        .where(
            CommerceOrder.source_namespace == source_namespace,
            CommerceOrder.order_status.in_(("PAID", "CONFIRMED", "COMPLETED")),
        )
    )
    if allowed_location_ids is not None:
        com_stmt = com_stmt.where(CommerceOrder.fulfilling_location_id.in_(allowed_location_ids))

    com_grouped: dict[int, tuple[str, date, set[str], int | None]] = {}
    for co_id, co_pub, co_created, co_cprof, ext_pid, qty_ord, qty_ret in session.execute(com_stmt).all():
        net_q = int(qty_ord or 0) - int(qty_ret or 0)
        if net_q <= 0 or co_created is None:
            continue
        o_date = co_created.date()
        if o_date > end_date or (start_date is not None and o_date < start_date):
            continue
        co_id_int = int(co_id)
        entry_co = com_grouped.get(co_id_int)
        if entry_co is None:
            com_grouped[co_id_int] = (
                str(co_pub),
                o_date,
                {str(ext_pid)},
                int(co_cprof) if co_cprof is not None else None,
            )
        else:
            entry_co[2].add(str(ext_pid))

    for _co_id_int, (co_pub, o_date, item_set, c_db_id) in com_grouped.items():
        if item_set:
            baskets.append(
                _UnifiedBasketRecord(
                    order_key=f"com:{co_pub}",
                    order_date=o_date,
                    items=tuple(sorted(item_set)),
                    customer_db_id=c_db_id,
                )
            )

    baskets.sort(key=lambda b: (b.order_date, b.order_key))
    return baskets


def _mine_association_rules(
    baskets: Sequence[_UnifiedBasketRecord],
    *,
    min_support_count: int,
    min_confidence: float,
    min_lift: float,
    valid_ext_ids: set[str] | None = None,
) -> tuple[Counter[str], dict[str, list[_PairRuleStats]], list[_PairRuleStats]]:
    total_n = len(baskets)
    item_counts: Counter[str] = Counter()
    pair_counts: Counter[tuple[str, str]] = Counter()

    for b in baskets:
        filtered = [pid for pid in b.items if valid_ext_ids is None or pid in valid_ext_ids]
        if not filtered:
            continue
        for pid in filtered:
            item_counts[pid] += 1
        if len(filtered) >= 2:
            for a, c in itertools.combinations(filtered, 2):
                pair_counts[(a, c)] += 1

    if total_n == 0:
        return item_counts, {}, []

    by_anchor: dict[str, list[_PairRuleStats]] = defaultdict(list)
    all_rules: list[_PairRuleStats] = []

    for (a, b), p_cnt in pair_counts.items():
        if p_cnt < min_support_count:
            continue
        cnt_a = item_counts[a]
        cnt_b = item_counts[b]
        if cnt_a <= 0 or cnt_b <= 0:
            continue
        sup = p_cnt / total_n
        lift_ab = (p_cnt * total_n) / (cnt_a * cnt_b)
        if lift_ab + 1e-12 < min_lift:
            continue

        conf_a_to_b = p_cnt / cnt_a
        if conf_a_to_b + 1e-12 >= min_confidence:
            r1 = _PairRuleStats(
                anchor_ext_id=a,
                target_ext_id=b,
                pair_count=p_cnt,
                anchor_count=cnt_a,
                target_count=cnt_b,
                total_baskets=total_n,
                support=sup,
                confidence=conf_a_to_b,
                lift=lift_ab,
            )
            by_anchor[a].append(r1)
            all_rules.append(r1)

        conf_b_to_a = p_cnt / cnt_b
        if conf_b_to_a + 1e-12 >= min_confidence:
            r2 = _PairRuleStats(
                anchor_ext_id=b,
                target_ext_id=a,
                pair_count=p_cnt,
                anchor_count=cnt_b,
                target_count=cnt_a,
                total_baskets=total_n,
                support=sup,
                confidence=conf_b_to_a,
                lift=lift_ab,
            )
            by_anchor[b].append(r2)
            all_rules.append(r2)

    sort_key = lambda r: (
        -(r.confidence * math.log1p(r.lift)),
        -r.pair_count,
        -r.lift,
        r.anchor_ext_id,
        r.target_ext_id,
    )
    for k_list in by_anchor.values():
        k_list.sort(key=sort_key)
    all_rules.sort(key=sort_key)
    return item_counts, dict(by_anchor), all_rules


def _load_rule_and_feedback_maps(
    session: Session,
    *,
    source_namespace: str,
    catalog_by_db_id: dict[int, _CatalogItemMeta],
) -> tuple[set[tuple[str, str]], set[tuple[str, str]], Counter[tuple[str | None, str]], int]:
    blocked_pairs: set[tuple[str, str]] = set()
    boosted_pairs: set[tuple[str, str]] = set()

    merch_rows = session.scalars(
        select(RecommenderMerchandisingRule).where(
            RecommenderMerchandisingRule.source_namespace == source_namespace,
            RecommenderMerchandisingRule.status == "ACTIVE",
        )
    ).all()
    for mr in merch_rows:
        anc = catalog_by_db_id.get(int(mr.anchor_product_id))
        tgt = catalog_by_db_id.get(int(mr.target_product_id))
        if anc and tgt:
            pair = (anc.external_product_id, tgt.external_product_id)
            if mr.rule_type == "BLOCK_PAIR":
                blocked_pairs.add(pair)
            elif mr.rule_type == "BOOST_PAIR":
                boosted_pairs.add(pair)

    helpful_counts: Counter[tuple[str | None, str]] = Counter()
    total_helpful = 0
    fb_rows = session.scalars(
        select(RecommenderFeedbackEvent).where(
            RecommenderFeedbackEvent.source_namespace == source_namespace
        )
    ).all()
    for fb in fb_rows:
        if fb.verdict == "DO_NOT_PAIR" and fb.anchor_external_product_id:
            blocked_pairs.add((fb.anchor_external_product_id, fb.recommended_external_product_id))
        elif fb.verdict == "HELPFUL":
            helpful_counts[(fb.anchor_external_product_id, fb.recommended_external_product_id)] += 1
            total_helpful += 1

    return blocked_pairs, boosted_pairs, helpful_counts, total_helpful


def _item_similarity_for_mmr(a: _CatalogItemMeta, b: _CatalogItemMeta) -> float:
    sim = 0.0
    if a.category == b.category:
        sim += 0.75
    if a.price_tier == b.price_tier:
        sim += 0.25
    return sim


def _mmr_select(
    candidates: Sequence[tuple[str, float]],
    *,
    catalog: dict[str, _CatalogItemMeta],
    top_k: int,
    mmr_lambda: float,
) -> list[tuple[str, float, float]]:
    """Maximal Marginal Relevance greedy selection returning (ext_id, raw_rel, mmr_score)."""
    if not candidates or top_k <= 0:
        return []
    max_rel = max(score for _, score in candidates) or 1.0
    norm_pool = [(pid, score, (score / max_rel) if max_rel > 0 else 0.0) for pid, score in candidates]

    selected: list[tuple[str, float, float]] = []
    remaining = list(norm_pool)

    while remaining and len(selected) < top_k:
        best_idx = 0
        best_mmr = -1e9
        for idx, (cand_id, _raw_s, norm_s) in enumerate(remaining):
            if not selected:
                mmr_val = norm_s
            else:
                cand_meta = catalog[cand_id]
                max_sim = max(
                    _item_similarity_for_mmr(cand_meta, catalog[sel_id])
                    for sel_id, _, _ in selected
                )
                mmr_val = mmr_lambda * norm_s - (1.0 - mmr_lambda) * max_sim
            if mmr_val > best_mmr + 1e-12:
                best_mmr = mmr_val
                best_idx = idx
        chosen_id, chosen_raw, _ = remaining.pop(best_idx)
        selected.append((chosen_id, chosen_raw, best_mmr))
    return selected


def _compute_category_diversity_pct(
    ext_ids: Sequence[str],
    catalog: dict[str, _CatalogItemMeta],
) -> str:
    if not ext_ids:
        return "0.00"
    distinct_cats = {catalog[pid].category for pid in ext_ids if pid in catalog}
    return _fmt_pct((len(distinct_cats) * 100.0) / len(ext_ids))


def _format_rule_item(
    rank: int,
    rule: _PairRuleStats,
    catalog: dict[str, _CatalogItemMeta],
    blocked_pairs: set[tuple[str, str]],
    boosted_pairs: set[tuple[str, str]],
) -> BasketAssociationRuleItem:
    anc = catalog[rule.anchor_ext_id]
    tgt = catalog[rule.target_ext_id]
    pair_key = (anc.external_product_id, tgt.external_product_id)
    flag: str = "NONE"
    if pair_key in blocked_pairs:
        flag = "BLOCKED"
    elif pair_key in boosted_pairs:
        flag = "BOOSTED"

    conf_pct = rule.confidence * 100.0
    sup_pct = rule.support * 100.0
    return BasketAssociationRuleItem(
        rule_rank=rank,
        anchor_product_id=anc.public_id,
        anchor_external_product_id=anc.external_product_id,
        anchor_product_name=anc.product_name,
        anchor_category=anc.category,
        anchor_selling_price_vnd=str(anc.selling_price_vnd),
        recommended_product_id=tgt.public_id,
        recommended_external_product_id=tgt.external_product_id,
        recommended_product_name=tgt.product_name,
        recommended_category=tgt.category,
        recommended_unit=tgt.unit,
        recommended_selling_price_vnd=str(tgt.selling_price_vnd),
        recommended_sellable_qty=tgt.sellable_qty,
        in_stock_status=tgt.in_stock_status,
        active_campaign_badge_vi=tgt.active_campaign_badge_vi,
        pair_orders_count=rule.pair_count,
        anchor_orders_count=rule.anchor_count,
        target_orders_count=rule.target_count,
        total_baskets_count=rule.total_baskets,
        support_pct=_fmt_pct(sup_pct),
        confidence_pct=_fmt_pct(conf_pct),
        lift_ratio=f"{rule.lift:.2f}",
        is_cross_category=(anc.category != tgt.category),
        merchandising_flag=flag,  # type: ignore[arg-type]
        catalog_deep_link=f"/products?q={tgt.external_product_id}",
        explanation_vi=(
            f"Xuất hiện cùng nhau trong {rule.pair_count}/{rule.anchor_count} đơn có {anc.product_name} "
            f"({conf_pct:.1f}% đơn mua kèm, hệ số đồng xuất hiện gấp {rule.lift:.2f} lần mức ngẫu nhiên)."
        ),
    )


def _build_item_knn_similarity(
    baskets: Sequence[_UnifiedBasketRecord],
    valid_ext_ids: set[str],
) -> tuple[dict[int, Counter[str]], dict[str, dict[str, float]]]:
    """Build customer -> item interaction counts and item-to-item cosine similarity on baskets."""
    cust_item_counts: dict[int, Counter[str]] = defaultdict(Counter)
    item_co_vectors: dict[str, dict[int, float]] = defaultdict(dict)

    # Use customer ID when present, or basket index pseudo-session when customer IDs are sparse,
    # while keeping customer_item_counts strictly keyed by verified customer_db_id!
    for idx, b in enumerate(baskets):
        filtered = [pid for pid in b.items if pid in valid_ext_ids]
        if not filtered:
            continue
        session_key = int(b.customer_db_id) if b.customer_db_id is not None else -(idx + 1)
        if b.customer_db_id is not None:
            for pid in filtered:
                cust_item_counts[int(b.customer_db_id)][pid] += 1
        for pid in filtered:
            item_co_vectors[pid][session_key] = item_co_vectors[pid].get(session_key, 0.0) + 1.0

    # Log-scale weights and L2 normalize each item vector
    norms: dict[str, float] = {}
    log_vecs: dict[str, dict[int, float]] = {}
    for pid, vec in item_co_vectors.items():
        lv = {sk: math.log1p(cnt) for sk, cnt in vec.items()}
        norm = math.sqrt(sum(v * v for v in lv.values()))
        if norm > 0:
            log_vecs[pid] = lv
            norms[pid] = norm

    # Invert session -> items for fast sparse dot products
    by_session: dict[int, list[tuple[str, float]]] = defaultdict(list)
    for pid, lv in log_vecs.items():
        for sk, val in lv.items():
            by_session[sk].append((pid, val))

    dot_accum: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for _sk, entries in by_session.items():
        if len(entries) < 2 or len(entries) > 80:
            continue
        for i in range(len(entries)):
            pid_i, val_i = entries[i]
            for j in range(i + 1, len(entries)):
                pid_j, val_j = entries[j]
                prod_v = val_i * val_j
                dot_accum[pid_i][pid_j] += prod_v
                dot_accum[pid_j][pid_i] += prod_v

    item_sims: dict[str, dict[str, float]] = {}
    for pid_i, nbrs in dot_accum.items():
        n_i = norms[pid_i]
        scored = {
            pid_j: (dot_val / (n_i * norms[pid_j]))
            for pid_j, dot_val in nbrs.items()
            if norms.get(pid_j, 0.0) > 0
        }
        # Keep top 25 neighbors per item
        top_nbrs = dict(sorted(scored.items(), key=lambda kv: (-kv[1], kv[0]))[:25])
        item_sims[pid_i] = top_nbrs

    return dict(cust_item_counts), item_sims


def _evaluate_basket_temporal_holdout(
    baskets: Sequence[_UnifiedBasketRecord],
    *,
    catalog: dict[str, _CatalogItemMeta],
    policy: RecommenderPolicy,
    top_k: int,
) -> RecommenderEvalRunPublic:
    valid_ids = set(catalog.keys())
    multi_baskets = [
        _UnifiedBasketRecord(
            order_key=b.order_key,
            order_date=b.order_date,
            items=tuple(pid for pid in b.items if pid in valid_ids),
            customer_db_id=b.customer_db_id,
        )
        for b in baskets
    ]
    multi_baskets = [b for b in multi_baskets if len(b.items) >= 2]

    distinct_dates = sorted({b.order_date for b in baskets})
    if len(distinct_dates) < 6 or len(multi_baskets) < 12 or len(catalog) < 2:
        return RecommenderEvalRunPublic(
            eval_run_id="preview_basket_insufficient",
            eval_scope="BASKET_ANONYMOUS_SAFE",
            eval_status="INSUFFICIENT_DATA",
            top_k=top_k,
            train_orders_count=len(baskets),
            test_cases_count=0,
            catalog_size=len(catalog),
            candidates=[],
            note_vi="Chưa đủ số ngày lịch sử hoặc số hóa đơn mua nhiều mặt hàng để tách kỳ huấn luyện và kỳ kiểm định độc lập.",
        )

    cut_idx = max(1, min(len(distinct_dates) - 2, int(len(distinct_dates) * 0.75)))
    cutoff_d = distinct_dates[cut_idx]

    train_all = [b for b in baskets if b.order_date <= cutoff_d]
    test_multi = [b for b in multi_baskets if b.order_date > cutoff_d]

    if len(train_all) < 8 or len(test_multi) < 4:
        return RecommenderEvalRunPublic(
            eval_run_id="preview_basket_insufficient",
            eval_scope="BASKET_ANONYMOUS_SAFE",
            eval_status="INSUFFICIENT_DATA",
            top_k=top_k,
            cutoff_date=cutoff_d,
            train_orders_count=len(train_all),
            test_cases_count=len(test_multi),
            catalog_size=len(catalog),
            candidates=[],
            note_vi="Kỳ sau mốc chia thời gian chưa có đủ tối thiểu 4 giỏ hàng nhiều sản phẩm để đánh giá Top-K công bằng.",
        )

    # Strict zero-leakage invariant: max(train) <= cutoff_d < min(test)
    train_start = min(b.order_date for b in train_all)
    train_end = max(b.order_date for b in train_all)
    test_start = min(b.order_date for b in test_multi)
    test_end = max(b.order_date for b in test_multi)
    assert train_end <= cutoff_d < test_start

    # Fit ONLY on train_all!
    train_counts, train_by_anchor, _ = _mine_association_rules(
        train_all,
        min_support_count=max(1, min(policy.min_pair_support_count, 2)),
        min_confidence=float(policy.min_confidence),
        min_lift=1.0,
        valid_ext_ids=valid_ids,
    )
    _, train_item_sims = _build_item_knn_similarity(train_all, valid_ids)

    pop_ranked = [
        pid
        for pid, _ in sorted(
            ((p, train_counts.get(p, 0)) for p in valid_ids),
            key=lambda kv: (-kv[1], kv[0]),
        )
    ]
    pop_by_cat: dict[str, list[str]] = defaultdict(list)
    for pid in pop_ranked:
        pop_by_cat[catalog[pid].category].append(pid)

    # Cap deterministic test evaluation sample to 350 latest baskets for sub-second speed
    eval_sample = test_multi[-350:] if len(test_multi) > 350 else test_multi
    mmr_l = float(policy.mmr_diversity_lambda)

    def _predict_basket(model_code: str, seed_items: Sequence[str]) -> list[str]:
        seed_set = set(seed_items)
        seed_cats = {catalog[s].category for s in seed_items if s in catalog}

        if model_code == "popularity_baseline":
            return [p for p in pop_ranked if p not in seed_set][:top_k]

        if model_code == "category_complement_baseline":
            comp = [p for p in pop_ranked if p not in seed_set and catalog[p].category not in seed_cats]
            same = [p for p in pop_ranked if p not in seed_set and catalog[p].category in seed_cats]
            return (comp + same)[:top_k]

        # Association rules score
        assoc_scores: dict[str, float] = defaultdict(float)
        for s_id in seed_items:
            for r in train_by_anchor.get(s_id, ()):
                if r.target_ext_id not in seed_set:
                    assoc_scores[r.target_ext_id] += r.confidence * math.log1p(r.lift)

        if model_code == "association_lift_confidence":
            ordered = [
                pid
                for pid, _ in sorted(assoc_scores.items(), key=lambda kv: (-kv[1], kv[0]))
            ]
            if len(ordered) < top_k:
                for p in pop_ranked:
                    if p not in seed_set and p not in assoc_scores:
                        ordered.append(p)
                        if len(ordered) >= top_k:
                            break
            return ordered[:top_k]

        # hybrid_basket_mmr: combine association + item_knn cosine + popularity prior + MMR
        max_pop = max(train_counts.values(), default=1) or 1
        combined: list[tuple[str, float]] = []
        for pid in valid_ids:
            if pid in seed_set:
                continue
            a_sc = assoc_scores.get(pid, 0.0)
            knn_sc = sum(train_item_sims.get(s_id, {}).get(pid, 0.0) for s_id in seed_items)
            pop_sc = math.log1p(train_counts.get(pid, 0)) / math.log1p(max_pop)
            comp_bonus = 0.05 if catalog[pid].category not in seed_cats else 0.0
            tot_sc = 0.60 * a_sc + 0.25 * knn_sc + 0.10 * pop_sc + comp_bonus
            combined.append((pid, tot_sc))
        combined.sort(key=lambda kv: (-kv[1], kv[0]))
        picked = _mmr_select(combined[:40], catalog=catalog, top_k=top_k, mmr_lambda=mmr_l)
        return [pid for pid, _, _ in picked]

    model_specs = (
        ("popularity_baseline", True),
        ("category_complement_baseline", True),
        ("association_lift_confidence", False),
        ("hybrid_basket_mmr", False),
    )

    raw_metrics: list[dict[str, object]] = []
    for m_code, is_base in model_specs:
        sum_prec = 0.0
        sum_rec = 0.0
        sum_hit = 0.0
        sum_ndcg = 0.0
        sum_div = 0.0
        recommended_union: set[str] = set()
        cases_n = 0

        for b in eval_sample:
            split_at = max(1, len(b.items) // 2)
            seed_part = b.items[:split_at]
            truth_set = set(b.items[split_at:])
            if not truth_set:
                continue
            preds = _predict_basket(m_code, seed_part)
            recommended_union.update(preds)
            hits = [1 if p in truth_set else 0 for p in preds]
            n_hits = sum(hits)
            sum_prec += n_hits / float(top_k)
            sum_rec += n_hits / float(len(truth_set))
            sum_hit += 1.0 if n_hits > 0 else 0.0

            dcg = sum(
                1.0 / math.log2(rank_i + 2.0)
                for rank_i, h in enumerate(hits)
                if h > 0
            )
            ideal_len = min(len(truth_set), top_k)
            idcg = sum(1.0 / math.log2(rank_i + 2.0) for rank_i in range(ideal_len))
            sum_ndcg += (dcg / idcg) if idcg > 0 else 0.0

            if preds:
                d_cats = {catalog[p].category for p in preds if p in catalog}
                sum_div += len(d_cats) / float(len(preds))
            cases_n += 1

        denom = max(1, cases_n)
        raw_metrics.append(
            {
                "model_code": m_code,
                "is_baseline": is_base,
                "cases": cases_n,
                "prec": (sum_prec * 100.0) / denom,
                "rec": (sum_rec * 100.0) / denom,
                "hit": (sum_hit * 100.0) / denom,
                "ndcg": (sum_ndcg * 100.0) / denom,
                "cov": (len(recommended_union) * 100.0) / max(1, len(catalog)),
                "div": (sum_div * 100.0) / denom,
            }
        )

    champion = max(
        raw_metrics,
        key=lambda m: (float(m["ndcg"]), float(m["hit"]), -int(bool(m["is_baseline"]))),  # type: ignore[arg-type]
    )
    champ_code = str(champion["model_code"])

    cand_items = [
        CandidateEvalMetricsItem(
            model_code=str(m["model_code"]),
            model_label_vi=MODEL_LABELS_VI[str(m["model_code"])],
            is_baseline=bool(m["is_baseline"]),
            is_champion=(str(m["model_code"]) == champ_code),
            evaluated_cases=int(m["cases"]),  # type: ignore[arg-type]
            precision_at_k_pct=_fmt_pct(float(m["prec"])),  # type: ignore[arg-type]
            recall_at_k_pct=_fmt_pct(float(m["rec"])),  # type: ignore[arg-type]
            hit_rate_at_k_pct=_fmt_pct(float(m["hit"])),  # type: ignore[arg-type]
            ndcg_at_k_pct=_fmt_pct(float(m["ndcg"])),  # type: ignore[arg-type]
            catalog_coverage_pct=_fmt_pct(float(m["cov"])),  # type: ignore[arg-type]
            avg_category_diversity_pct=_fmt_pct(float(m["div"])),  # type: ignore[arg-type]
        )
        for m in raw_metrics
    ]

    return RecommenderEvalRunPublic(
        eval_run_id="preview_basket_temporal",
        eval_scope="BASKET_ANONYMOUS_SAFE",
        eval_status="READY",
        top_k=top_k,
        cutoff_date=cutoff_d,
        train_start_date=train_start,
        train_end_date=train_end,
        test_start_date=test_start,
        test_end_date=test_end,
        train_orders_count=len(train_all),
        test_cases_count=int(champion["cases"]),  # type: ignore[arg-type]
        catalog_size=len(catalog),
        leakage_check_passed=True,
        champion_model_code=champ_code,
        champion_model_label_vi=MODEL_LABELS_VI[champ_code],
        candidates=cand_items,
        note_vi=(
            f"Chia nghiêm ngặt theo mốc thời gian {cutoff_d.isoformat()}: huấn luyện trên {len(train_all)} đơn (<= mốc cắt) "
            f"và kiểm định ẩn nửa sau giỏ hàng trên {champion['cases']} hóa đơn phát sinh sau mốc cắt (không cần mã khách hàng)."
        ),
    )


def _score_personalized_for_customer(
    *,
    hist_counts: Counter[str],
    train_item_counts: Counter[str],
    item_sims: dict[str, dict[str, float]],
    catalog: dict[str, _CatalogItemMeta],
    strategy: PersonalizedStrategy,
    exclude_already_purchased: bool,
    exclude_out_of_stock: bool,
    cart_exclude_ids: set[str],
    top_k: int,
    mmr_lambda: float,
) -> list[tuple[str, float, float, float, float]]:
    """Return list of (ext_id, collab_s, content_s, pop_s, mmr_s)."""
    valid_ids = [
        pid
        for pid, meta in catalog.items()
        if pid not in cart_exclude_ids
        and (not exclude_out_of_stock or meta.in_stock_status != "OUT_OF_STOCK")
        and (not exclude_already_purchased or pid not in hist_counts)
    ]
    if not valid_ids:
        return []

    max_pop = max(train_item_counts.values(), default=1) or 1
    tot_hist_units = sum(hist_counts.values()) or 1

    cat_pref: Counter[str] = Counter()
    tier_pref: Counter[str] = Counter()
    for h_pid, h_cnt in hist_counts.items():
        if h_pid in catalog:
            cat_pref[catalog[h_pid].category] += h_cnt
            tier_pref[catalog[h_pid].price_tier] += h_cnt

    raw_collab: dict[str, float] = {}
    raw_content: dict[str, float] = {}
    raw_pop: dict[str, float] = {}

    for pid in valid_ids:
        meta = catalog[pid]
        pop_s = math.log1p(train_item_counts.get(pid, 0)) / math.log1p(max_pop)
        raw_pop[pid] = pop_s

        if not hist_counts:
            raw_collab[pid] = 0.0
            raw_content[pid] = 0.0
        else:
            c_sim = sum(
                math.log1p(h_cnt) * item_sims.get(h_pid, {}).get(pid, 0.0)
                for h_pid, h_cnt in hist_counts.items()
            )
            raw_collab[pid] = c_sim
            cat_aff = cat_pref.get(meta.category, 0) / float(tot_hist_units)
            tier_aff = tier_pref.get(meta.price_tier, 0) / float(tot_hist_units)
            promo_aff = 0.10 if meta.active_campaign_badge_vi else 0.0
            raw_content[pid] = 0.65 * cat_aff + 0.25 * tier_aff + promo_aff

    max_col = max(raw_collab.values(), default=0.0)
    max_con = max(raw_content.values(), default=0.0)

    scored_pool: list[tuple[str, float]] = []
    norm_components: dict[str, tuple[float, float, float]] = {}

    for pid in valid_ids:
        col_n = (raw_collab[pid] / max_col) if max_col > 1e-9 else 0.0
        con_n = (raw_content[pid] / max_con) if max_con > 1e-9 else 0.0
        pop_n = raw_pop[pid]
        norm_components[pid] = (col_n, con_n, pop_n)

        if not hist_counts or strategy == "POPULARITY_BASELINE":
            rel = pop_n
        elif strategy == "COLLABORATIVE_ITEM_KNN":
            rel = 0.85 * col_n + 0.15 * pop_n
        elif strategy == "CONTENT_AFFINITY":
            rel = 0.85 * con_n + 0.15 * pop_n
        else:
            rel = 0.50 * col_n + 0.35 * con_n + 0.15 * pop_n
        scored_pool.append((pid, rel))

    scored_pool.sort(key=lambda kv: (-kv[1], kv[0]))
    eff_lambda = mmr_lambda if strategy in ("HYBRID_MMR", "POPULARITY_BASELINE") else 0.92
    picked = _mmr_select(scored_pool[:45], catalog=catalog, top_k=top_k, mmr_lambda=eff_lambda)

    out: list[tuple[str, float, float, float, float]] = []
    for pid, _raw_r, mmr_s in picked:
        col_n, con_n, pop_n = norm_components[pid]
        out.append((pid, col_n, con_n, pop_n, mmr_s))
    return out


def _evaluate_personalized_temporal_holdout(
    baskets: Sequence[_UnifiedBasketRecord],
    *,
    consenting_customer_ids: set[int],
    catalog: dict[str, _CatalogItemMeta],
    policy: RecommenderPolicy,
    top_k: int,
) -> RecommenderEvalRunPublic:
    valid_ids = set(catalog.keys())
    cust_baskets = [
        b
        for b in baskets
        if b.customer_db_id is not None and int(b.customer_db_id) in consenting_customer_ids
    ]
    distinct_dates = sorted({b.order_date for b in cust_baskets})

    if len(distinct_dates) < 6 or len(cust_baskets) < 16 or len(consenting_customer_ids) < 6:
        return RecommenderEvalRunPublic(
            eval_run_id="preview_personalized_insufficient",
            eval_scope="CUSTOMER_PERSONALIZED",
            eval_status="INSUFFICIENT_DATA",
            top_k=top_k,
            train_orders_count=len(cust_baskets),
            test_cases_count=0,
            catalog_size=len(catalog),
            candidates=[],
            note_vi=(
                "Không gian dữ liệu hiện chưa có đủ hồ sơ khách hàng định danh đã đồng thuận ở cả hai kỳ trước và sau mốc cắt "
                "(đánh giá giỏ hàng không định danh vẫn hoạt động bình thường)."
            ),
        )

    cut_idx = max(1, min(len(distinct_dates) - 2, int(len(distinct_dates) * 0.70)))
    cutoff_d = distinct_dates[cut_idx]

    train_b = [b for b in baskets if b.order_date <= cutoff_d]
    test_cust_b = [b for b in cust_baskets if b.order_date > cutoff_d]

    train_cust_hist, train_item_sims = _build_item_knn_similarity(train_b, valid_ids)
    train_item_counts: Counter[str] = Counter()
    for b in train_b:
        for pid in b.items:
            if pid in valid_ids:
                train_item_counts[pid] += 1

    test_truth_by_cust: dict[int, set[str]] = defaultdict(set)
    for b in test_cust_b:
        if b.customer_db_id is not None:
            for pid in b.items:
                if pid in valid_ids:
                    test_truth_by_cust[int(b.customer_db_id)].add(pid)

    qualifying_custs = sorted(
        cid
        for cid, truth_items in test_truth_by_cust.items()
        if cid in consenting_customer_ids and len(train_cust_hist.get(cid, ())) > 0 and len(truth_items) > 0
    )

    if len(qualifying_custs) < 5:
        return RecommenderEvalRunPublic(
            eval_run_id="preview_personalized_insufficient",
            eval_scope="CUSTOMER_PERSONALIZED",
            eval_status="INSUFFICIENT_DATA",
            top_k=top_k,
            cutoff_date=cutoff_d,
            train_orders_count=len(train_b),
            test_cases_count=len(qualifying_custs),
            catalog_size=len(catalog),
            candidates=[],
            note_vi="Chưa đủ tối thiểu 5 khách hàng định danh xuất hiện đồng thời ở kỳ huấn luyện và kỳ kiểm định độc lập.",
        )

    train_start = min(b.order_date for b in train_b)
    train_end = max(b.order_date for b in train_b)
    test_start = min(b.order_date for b in test_cust_b)
    test_end = max(b.order_date for b in test_cust_b)
    assert train_end <= cutoff_d < test_start

    strat_specs: tuple[tuple[str, PersonalizedStrategy, bool], ...] = (
        ("popularity_baseline", "POPULARITY_BASELINE", True),
        ("content_affinity_ranker", "CONTENT_AFFINITY", False),
        ("collaborative_item_knn", "COLLABORATIVE_ITEM_KNN", False),
        ("hybrid_personalized_mmr", "HYBRID_MMR", False),
    )

    mmr_l = float(policy.mmr_diversity_lambda)
    raw_metrics: list[dict[str, object]] = []

    for m_code, strat_key, is_base in strat_specs:
        sum_prec = 0.0
        sum_rec = 0.0
        sum_hit = 0.0
        sum_ndcg = 0.0
        sum_div = 0.0
        rec_union: set[str] = set()

        for cid in qualifying_custs:
            hist_c = train_cust_hist[cid]
            truth_set = test_truth_by_cust[cid]
            scored = _score_personalized_for_customer(
                hist_counts=hist_c,
                train_item_counts=train_item_counts,
                item_sims=train_item_sims,
                catalog=catalog,
                strategy=strat_key,
                exclude_already_purchased=False,  # retail repeat + cross-buy in future window
                exclude_out_of_stock=False,
                cart_exclude_ids=set(),
                top_k=top_k,
                mmr_lambda=mmr_l,
            )
            preds = [pid for pid, *_ in scored]
            rec_union.update(preds)
            hits = [1 if p in truth_set else 0 for p in preds]
            n_hits = sum(hits)
            sum_prec += n_hits / float(top_k)
            sum_rec += n_hits / float(len(truth_set))
            sum_hit += 1.0 if n_hits > 0 else 0.0
            dcg = sum(
                1.0 / math.log2(rank_i + 2.0)
                for rank_i, h in enumerate(hits)
                if h > 0
            )
            idcg = sum(
                1.0 / math.log2(rank_i + 2.0)
                for rank_i in range(min(len(truth_set), top_k))
            )
            sum_ndcg += (dcg / idcg) if idcg > 0 else 0.0
            if preds:
                sum_div += len({catalog[p].category for p in preds}) / float(len(preds))

        denom = float(len(qualifying_custs))
        raw_metrics.append(
            {
                "model_code": m_code,
                "is_baseline": is_base,
                "cases": len(qualifying_custs),
                "prec": (sum_prec * 100.0) / denom,
                "rec": (sum_rec * 100.0) / denom,
                "hit": (sum_hit * 100.0) / denom,
                "ndcg": (sum_ndcg * 100.0) / denom,
                "cov": (len(rec_union) * 100.0) / max(1, len(catalog)),
                "div": (sum_div * 100.0) / denom,
            }
        )

    champion = max(
        raw_metrics,
        key=lambda m: (float(m["ndcg"]), float(m["hit"]), -int(bool(m["is_baseline"]))),  # type: ignore[arg-type]
    )
    champ_code = str(champion["model_code"])

    cand_items = [
        CandidateEvalMetricsItem(
            model_code=str(m["model_code"]),
            model_label_vi=MODEL_LABELS_VI[str(m["model_code"])],
            is_baseline=bool(m["is_baseline"]),
            is_champion=(str(m["model_code"]) == champ_code),
            evaluated_cases=int(m["cases"]),  # type: ignore[arg-type]
            precision_at_k_pct=_fmt_pct(float(m["prec"])),  # type: ignore[arg-type]
            recall_at_k_pct=_fmt_pct(float(m["rec"])),  # type: ignore[arg-type]
            hit_rate_at_k_pct=_fmt_pct(float(m["hit"])),  # type: ignore[arg-type]
            ndcg_at_k_pct=_fmt_pct(float(m["ndcg"])),  # type: ignore[arg-type]
            catalog_coverage_pct=_fmt_pct(float(m["cov"])),  # type: ignore[arg-type]
            avg_category_diversity_pct=_fmt_pct(float(m["div"])),  # type: ignore[arg-type]
        )
        for m in raw_metrics
    ]

    return RecommenderEvalRunPublic(
        eval_run_id="preview_personalized_temporal",
        eval_scope="CUSTOMER_PERSONALIZED",
        eval_status="READY",
        top_k=top_k,
        cutoff_date=cutoff_d,
        train_start_date=train_start,
        train_end_date=train_end,
        test_start_date=test_start,
        test_end_date=test_end,
        train_orders_count=len(train_b),
        test_cases_count=len(qualifying_custs),
        catalog_size=len(catalog),
        leakage_check_passed=True,
        champion_model_code=champ_code,
        champion_model_label_vi=MODEL_LABELS_VI[champ_code],
        candidates=cand_items,
        note_vi=(
            f"Chia nghiêm ngặt theo mốc thời gian {cutoff_d.isoformat()}: chỉ học từ lịch sử <= mốc cắt và kiểm định dự đoán mặt hàng mua kỳ kế tiếp "
            f"trên {len(qualifying_custs)} khách hàng định danh đã đồng thuận (0 thông tin liên hệ cá nhân)."
        ),
    )


def _eval_row_to_public(row: RecommenderEvalRun) -> RecommenderEvalRunPublic:
    parsed = json.loads(row.metrics_summary_json)
    cands = [CandidateEvalMetricsItem.model_validate(c) for c in parsed.get("candidates", [])]
    champ_lbl = MODEL_LABELS_VI.get(row.champion_model_code or "", None)
    return RecommenderEvalRunPublic(
        eval_run_id=row.public_id,
        eval_scope=row.eval_scope,  # type: ignore[arg-type]
        eval_status=row.eval_status,  # type: ignore[arg-type]
        top_k=row.top_k,
        cutoff_date=row.cutoff_date,
        train_start_date=row.train_start_date,
        train_end_date=row.train_end_date,
        test_start_date=row.test_start_date,
        test_end_date=row.test_end_date,
        train_orders_count=row.train_orders_count,
        test_cases_count=row.test_cases_count,
        catalog_size=row.catalog_size,
        leakage_check_passed=True,
        champion_model_code=row.champion_model_code,
        champion_model_label_vi=champ_lbl,
        candidates=cands,
        note_vi=str(parsed.get("note_vi") or ""),
        created_at=row.created_at,
    )


def _load_consenting_customer_ids(
    session: Session,
    *,
    source_namespace: str,
    allowed_location_ids: list[int] | None,
) -> tuple[bool, set[int], list[CustomerProfile]]:
    priv_pol = session.scalar(
        select(CustomerPrivacyPolicy).where(
            CustomerPrivacyPolicy.source_namespace == source_namespace
        )
    )
    seg_allowed = True if priv_pol is None else bool(priv_pol.allow_behavioral_segmentation)

    c_stmt = select(CustomerProfile).where(CustomerProfile.source_namespace == source_namespace)
    if allowed_location_ids is not None:
        if allowed_location_ids:
            c_stmt = c_stmt.where(CustomerProfile.home_location_id.in_(allowed_location_ids))
        else:
            c_stmt = c_stmt.where(CustomerProfile.id == -1)
    profiles = list(session.scalars(c_stmt.order_by(CustomerProfile.customer_code.asc())).all())

    consenting_ids: set[int] = set()
    if seg_allowed:
        for cp in profiles:
            if cp.privacy_status == "ACTIVE" and cp.consent_status == "ANALYTICS_OPT_IN":
                consenting_ids.add(int(cp.id))
    return seg_allowed, consenting_ids, profiles


def get_product_recommender_overview_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    as_of_date: date | None = None,
) -> ProductRecommenderOverviewSummaryResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    loc_obj, allowed_loc_ids, loc_lbl = _resolve_scoped_location(
        session,
        source_namespace=ns,
        scope=scope,
        requested_location_id=location_id,
    )
    policy = _ensure_policy_in_tx(session, ns)

    eff_as_of = as_of_date or _resolve_latest_order_date(
        session, source_namespace=ns, allowed_location_ids=allowed_loc_ids
    )
    ref_date = eff_as_of or vietnam_today()
    start_d = ref_date - timedelta(days=policy.lookback_days - 1)

    catalog = _load_catalog_metadata(
        session,
        source_namespace=ns,
        allowed_location_ids=allowed_loc_ids,
        as_of_date=ref_date,
    )
    catalog_by_db_id = {m.db_id: m for m in catalog.values()}
    blocked_pairs, boosted_pairs, _helpful_map, total_helpful = _load_rule_and_feedback_maps(
        session, source_namespace=ns, catalog_by_db_id=catalog_by_db_id
    )

    baskets = (
        _load_unified_baskets(
            session,
            source_namespace=ns,
            allowed_location_ids=allowed_loc_ids,
            start_date=start_d,
            end_date=eff_as_of,
        )
        if eff_as_of is not None
        else []
    )
    multi_cnt = sum(1 for b in baskets if len(b.items) >= 2)
    multi_share = _fmt_pct((multi_cnt * 100.0) / len(baskets)) if baskets else None

    _item_counts, _by_anchor, all_rules = _mine_association_rules(
        baskets,
        min_support_count=policy.min_pair_support_count,
        min_confidence=float(policy.min_confidence),
        min_lift=float(policy.min_lift),
        valid_ext_ids=set(catalog.keys()) if catalog else None,
    )
    active_rules = [
        r
        for r in all_rules
        if r.anchor_ext_id in catalog
        and r.target_ext_id in catalog
        and (r.anchor_ext_id, r.target_ext_id) not in blocked_pairs
        and (not policy.exclude_out_of_stock or catalog[r.target_ext_id].in_stock_status != "OUT_OF_STOCK")
    ]
    top_pair_views = [
        _format_rule_item(idx + 1, r, catalog, blocked_pairs, boosted_pairs)
        for idx, r in enumerate(active_rules[:6])
    ]

    _seg_ok, consenting_ids, _profiles = _load_consenting_customer_ids(
        session, source_namespace=ns, allowed_location_ids=allowed_loc_ids
    )

    # Check latest saved basket eval or compute lightweight summary
    saved_basket = session.scalar(
        select(RecommenderEvalRun)
        .where(
            RecommenderEvalRun.source_namespace == ns,
            RecommenderEvalRun.eval_scope == "BASKET_ANONYMOUS_SAFE",
            RecommenderEvalRun.location_id == (loc_obj.id if loc_obj else None),
        )
        .order_by(desc(RecommenderEvalRun.created_at), desc(RecommenderEvalRun.id))
        .limit(1)
    )
    if saved_basket is not None:
        b_eval = _eval_row_to_public(saved_basket)
    else:
        b_eval = _evaluate_basket_temporal_holdout(
            baskets, catalog=catalog, policy=policy, top_k=5
        )

    champ_cand = next((c for c in b_eval.candidates if c.is_champion), None)

    return ProductRecommenderOverviewSummaryResponse(
        source_namespace=ns,
        data_classification=profile.data_classification,
        is_demo=(profile.data_classification != "REAL_DATA"),
        currency="VND",
        as_of_date=eff_as_of,
        location_id=loc_obj.public_id if loc_obj else None,
        location_label_vi=loc_lbl,
        total_orders_in_window=len(baskets),
        multi_item_baskets_count=multi_cnt,
        multi_item_basket_share_pct=multi_share,
        active_association_rules_count=len(active_rules),
        active_catalog_products_count=len(catalog),
        consenting_customers_count=len(consenting_ids),
        personalization_readiness_status=(
            "READY" if len(consenting_ids) > 0 else "ANONYMOUS_BASKET_ONLY"
        ),
        helpful_feedback_count=total_helpful,
        suppressed_pairs_count=len(blocked_pairs),
        basket_eval_status=b_eval.eval_status,
        basket_champion_label_vi=b_eval.champion_model_label_vi,
        basket_hit_rate_at_5_pct=champ_cand.hit_rate_at_k_pct if champ_cand else None,
        basket_ndcg_at_5_pct=champ_cand.ndcg_at_k_pct if champ_cand else None,
        top_pairs=top_pair_views,
    )


def get_product_recommender_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    category: str | None = None,
    as_of_date: date | None = None,
) -> ProductRecommenderWorkspaceResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    loc_obj, allowed_loc_ids, loc_lbl = _resolve_scoped_location(
        session,
        source_namespace=ns,
        scope=scope,
        requested_location_id=location_id,
    )
    policy = _ensure_policy_in_tx(session, ns)

    eff_as_of = as_of_date or _resolve_latest_order_date(
        session, source_namespace=ns, allowed_location_ids=allowed_loc_ids
    )
    ref_date = eff_as_of or vietnam_today()
    start_d = ref_date - timedelta(days=policy.lookback_days - 1)

    catalog = _load_catalog_metadata(
        session,
        source_namespace=ns,
        allowed_location_ids=allowed_loc_ids,
        as_of_date=ref_date,
    )
    catalog_by_db_id = {m.db_id: m for m in catalog.values()}
    blocked_pairs, boosted_pairs, _helpful_map, _tot_h = _load_rule_and_feedback_maps(
        session, source_namespace=ns, catalog_by_db_id=catalog_by_db_id
    )

    baskets = (
        _load_unified_baskets(
            session,
            source_namespace=ns,
            allowed_location_ids=allowed_loc_ids,
            start_date=start_d,
            end_date=eff_as_of,
        )
        if eff_as_of is not None
        else []
    )

    item_counts, _by_anchor, all_rules = _mine_association_rules(
        baskets,
        min_support_count=policy.min_pair_support_count,
        min_confidence=float(policy.min_confidence),
        min_lift=float(policy.min_lift),
        valid_ext_ids=set(catalog.keys()) if catalog else None,
    )

    clean_cat = (category or "").strip()
    filtered_rules = [
        r
        for r in all_rules
        if r.anchor_ext_id in catalog
        and r.target_ext_id in catalog
        and (
            not clean_cat
            or catalog[r.anchor_ext_id].category == clean_cat
            or catalog[r.target_ext_id].category == clean_cat
        )
    ]
    rule_views = [
        _format_rule_item(idx + 1, r, catalog, blocked_pairs, boosted_pairs)
        for idx, r in enumerate(filtered_rules[:40])
    ]

    seg_ok, consenting_ids, cust_profiles = _load_consenting_customer_ids(
        session, source_namespace=ns, allowed_location_ids=allowed_loc_ids
    )
    cust_order_cnt: Counter[int] = Counter()
    cust_prod_sets: dict[int, set[str]] = defaultdict(set)
    for b in baskets:
        if b.customer_db_id is not None:
            cid = int(b.customer_db_id)
            cust_order_cnt[cid] += 1
            cust_prod_sets[cid].update(b.items)

    customer_options = [
        RecommenderCustomerOption(
            customer_id=cp.public_id,
            customer_code=cp.customer_code,
            privacy_status=cp.privacy_status,
            consent_status=cp.consent_status,
            is_personalization_allowed=(seg_ok and int(cp.id) in consenting_ids),
            orders_count=cust_order_cnt.get(int(cp.id), 0),
            distinct_products_count=len(cust_prod_sets.get(int(cp.id), set())),
        )
        for cp in cust_profiles[:60]
    ]

    # Locations options
    loc_stmt = select(OrgLocation).where(
        OrgLocation.source_namespace == ns,
        OrgLocation.status == "ACTIVE",
        OrgLocation.is_system_unknown.is_(False),
    )
    if allowed_loc_ids is not None:
        loc_stmt = loc_stmt.where(OrgLocation.id.in_(allowed_loc_ids))
    loc_options = [
        RecommenderLocationOption(
            location_id=l_row.public_id,
            location_code=l_row.location_code,
            location_name=l_row.location_name,
        )
        for l_row in session.scalars(loc_stmt.order_by(OrgLocation.location_code.asc())).all()
    ]

    prod_options = [
        RecommenderCatalogProductOption(
            product_id=m.public_id,
            external_product_id=m.external_product_id,
            product_name=m.product_name,
            category=m.category,
            unit=m.unit,
            selling_price_vnd=str(m.selling_price_vnd),
            in_stock_status=m.in_stock_status,
            sellable_qty=m.sellable_qty,
            active_campaign_badge_vi=m.active_campaign_badge_vi,
            orders_count_in_window=item_counts.get(m.external_product_id, 0),
        )
        for m in sorted(
            catalog.values(),
            key=lambda x: (-item_counts.get(x.external_product_id, 0), x.product_name),
        )
    ]

    categories_sorted = sorted({m.category for m in catalog.values()})

    # Merchandising rules & recent feedback
    users_by_id = {
        int(u.id): u.display_name
        for u in session.scalars(select(AuthUser)).all()
    }
    merch_views: list[MerchandisingRulePublic] = []
    for mr in session.scalars(
        select(RecommenderMerchandisingRule)
        .where(RecommenderMerchandisingRule.source_namespace == ns)
        .order_by(desc(RecommenderMerchandisingRule.updated_at), desc(RecommenderMerchandisingRule.id))
        .limit(40)
    ).all():
        anc_m = catalog_by_db_id.get(int(mr.anchor_product_id))
        tgt_m = catalog_by_db_id.get(int(mr.target_product_id))
        if anc_m and tgt_m:
            merch_views.append(
                MerchandisingRulePublic(
                    rule_id=mr.public_id,
                    anchor_product_id=anc_m.public_id,
                    anchor_external_product_id=anc_m.external_product_id,
                    anchor_product_name=anc_m.product_name,
                    target_product_id=tgt_m.public_id,
                    target_external_product_id=tgt_m.external_product_id,
                    target_product_name=tgt_m.product_name,
                    rule_type=mr.rule_type,  # type: ignore[arg-type]
                    status=mr.status,  # type: ignore[arg-type]
                    reason_note=mr.reason_note,
                    created_by_display_name=users_by_id.get(
                        int(mr.created_by_user_id or 0), "Hệ thống"
                    ),
                    updated_at=mr.updated_at,
                )
            )

    cust_code_by_id = {int(cp.id): cp.customer_code for cp in cust_profiles}
    fb_views: list[RecommenderFeedbackPublic] = []
    for fb in session.scalars(
        select(RecommenderFeedbackEvent)
        .where(RecommenderFeedbackEvent.source_namespace == ns)
        .order_by(desc(RecommenderFeedbackEvent.created_at), desc(RecommenderFeedbackEvent.id))
        .limit(25)
    ).all():
        anc_meta = catalog.get(fb.anchor_external_product_id or "")
        rec_meta = catalog.get(fb.recommended_external_product_id)
        fb_views.append(
            RecommenderFeedbackPublic(
                feedback_id=fb.public_id,
                recommendation_mode=fb.recommendation_mode,  # type: ignore[arg-type]
                anchor_external_product_id=fb.anchor_external_product_id,
                anchor_product_name=anc_meta.product_name if anc_meta else None,
                recommended_external_product_id=fb.recommended_external_product_id,
                recommended_product_name=(
                    rec_meta.product_name if rec_meta else fb.recommended_external_product_id
                ),
                customer_code=(
                    cust_code_by_id.get(int(fb.customer_id)) if fb.customer_id else None
                ),
                verdict=fb.verdict,  # type: ignore[arg-type]
                reason_note=fb.reason_note,
                actor_display_name=users_by_id.get(int(fb.actor_user_id or 0), "Nhân viên"),
                created_at=fb.created_at,
            )
        )

    b_eval = _evaluate_basket_temporal_holdout(
        baskets, catalog=catalog, policy=policy, top_k=policy.default_top_k
    )
    p_eval = _evaluate_personalized_temporal_holdout(
        baskets,
        consenting_customer_ids=consenting_ids,
        catalog=catalog,
        policy=policy,
        top_k=policy.default_top_k,
    )
    overview = get_product_recommender_overview_summary(
        session,
        settings=settings,
        current_user=current_user,
        location_id=location_id,
        as_of_date=eff_as_of,
    )

    perms = set(current_user.permissions)
    return ProductRecommenderWorkspaceResponse(
        source_namespace=ns,
        data_classification=profile.data_classification,
        is_demo=(profile.data_classification != "REAL_DATA"),
        currency="VND",
        as_of_date=eff_as_of,
        location_id=loc_obj.public_id if loc_obj else None,
        location_label_vi=loc_lbl,
        permissions=RecommenderPermissionsPublic(
            can_view=("recommender:view" in perms),
            can_manage=("recommender:manage" in perms),
            can_operate_sales=("sales:operate" in perms),
        ),
        policy=_policy_to_public(policy),
        overview=overview,
        top_association_rules=rule_views,
        merchandising_rules=merch_views,
        recent_feedback=fb_views,
        latest_basket_eval=b_eval,
        latest_personalized_eval=p_eval,
        filter_options=RecommenderFilterOptions(
            locations=loc_options,
            categories=categories_sorted,
            products=prod_options,
            eligible_customers=customer_options,
        ),
    )


def compute_basket_suggestions(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: BasketSuggestionsRequest,
) -> BasketSuggestionsResponse:
    """Compute cross-sell & up-sell suggestions for any cart without requiring a customer ID."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    loc_obj, allowed_loc_ids, loc_lbl = _resolve_scoped_location(
        session,
        source_namespace=ns,
        scope=scope,
        requested_location_id=payload.location_id,
    )
    policy = _ensure_policy_in_tx(session, ns)

    eff_as_of = payload.as_of_date or _resolve_latest_order_date(
        session, source_namespace=ns, allowed_location_ids=allowed_loc_ids
    )
    ref_date = eff_as_of or vietnam_today()
    start_d = ref_date - timedelta(days=policy.lookback_days - 1)

    catalog = _load_catalog_metadata(
        session,
        source_namespace=ns,
        allowed_location_ids=allowed_loc_ids,
        as_of_date=ref_date,
    )
    catalog_by_pub = {m.public_id: m for m in catalog.values()}
    catalog_by_db_id = {m.db_id: m for m in catalog.values()}

    anchor_metas: list[_CatalogItemMeta] = []
    seen_ext: set[str] = set()
    for raw_pid in payload.cart_product_ids:
        meta = catalog.get(raw_pid) or catalog_by_pub.get(raw_pid)
        if meta is None:
            # Check inactive or missing product
            prod_obj = _find_product_by_ref(session, ns, raw_pid)
            if prod_obj is not None and prod_obj.status != "ACTIVE":
                raise InvalidRecommenderOperationError(
                    f"Sản phẩm '{prod_obj.product_name}' hiện đã ngừng kinh doanh nên không dùng làm giỏ hàng gợi ý.",
                    error_code="INACTIVE_CART_PRODUCT",
                )
            raise RecommenderNotFoundError(
                f"Không tìm thấy sản phẩm '{raw_pid}' trong danh mục đang hoạt động.",
                error_code="PRODUCT_NOT_FOUND",
            )
        if meta.external_product_id not in seen_ext:
            seen_ext.add(meta.external_product_id)
            anchor_metas.append(meta)

    blocked_pairs, boosted_pairs, helpful_map, _ = _load_rule_and_feedback_maps(
        session, source_namespace=ns, catalog_by_db_id=catalog_by_db_id
    )
    baskets = (
        _load_unified_baskets(
            session,
            source_namespace=ns,
            allowed_location_ids=allowed_loc_ids,
            start_date=start_d,
            end_date=eff_as_of,
        )
        if eff_as_of is not None
        else []
    )
    item_counts, by_anchor, _ = _mine_association_rules(
        baskets,
        min_support_count=policy.min_pair_support_count,
        min_confidence=float(policy.min_confidence),
        min_lift=float(policy.min_lift),
        valid_ext_ids=set(catalog.keys()),
    )

    top_k = payload.top_k or policy.default_top_k
    mmr_l = float(policy.mmr_diversity_lambda)
    suppressed_count = 0

    best_rule_by_target: dict[str, _PairRuleStats] = {}
    agg_score_by_target: dict[str, float] = defaultdict(float)

    for anc in anchor_metas:
        for r in by_anchor.get(anc.external_product_id, ()):
            tgt_id = r.target_ext_id
            if tgt_id in seen_ext or tgt_id not in catalog:
                continue
            if (anc.external_product_id, tgt_id) in blocked_pairs:
                suppressed_count += 1
                continue
            tgt_meta = catalog[tgt_id]
            if policy.exclude_out_of_stock and tgt_meta.in_stock_status == "OUT_OF_STOCK":
                continue

            base_s = r.confidence * math.log1p(r.lift)
            if (anc.external_product_id, tgt_id) in boosted_pairs:
                base_s *= 1.35
            h_cnt = helpful_map.get((anc.external_product_id, tgt_id), 0)
            if h_cnt > 0:
                base_s *= 1.0 + min(0.25, 0.05 * h_cnt)

            agg_score_by_target[tgt_id] += base_s
            prev_best = best_rule_by_target.get(tgt_id)
            if prev_best is None or (r.confidence * r.lift) > (prev_best.confidence * prev_best.lift):
                best_rule_by_target[tgt_id] = r

        # Also check manager BOOST_PAIR even when historical pair count < min_pair_support_count
        for (b_anc, b_tgt) in boosted_pairs:
            if b_anc == anc.external_product_id and b_tgt not in seen_ext and b_tgt in catalog:
                if (b_anc, b_tgt) in blocked_pairs:
                    continue
                if policy.exclude_out_of_stock and catalog[b_tgt].in_stock_status == "OUT_OF_STOCK":
                    continue
                if b_tgt not in agg_score_by_target:
                    agg_score_by_target[b_tgt] = 0.25

    assoc_pool = sorted(agg_score_by_target.items(), key=lambda kv: (-kv[1], kv[0]))
    picked_assoc = _mmr_select(assoc_pool, catalog=catalog, top_k=top_k, mmr_lambda=mmr_l)

    cross_cards: list[ProductSuggestionCard] = []
    chosen_ext_ids: set[str] = set()

    for pid, raw_rel, mmr_s in picked_assoc:
        t_meta = catalog[pid]
        chosen_ext_ids.add(pid)
        b_rule = best_rule_by_target.get(pid)
        anc_ext = b_rule.anchor_ext_id if b_rule else anchor_metas[0].external_product_id
        anc_name = catalog[anc_ext].product_name if anc_ext in catalog else anchor_metas[0].product_name
        is_boosted = any((a.external_product_id, pid) in boosted_pairs for a in anchor_metas)
        h_fb = sum(helpful_map.get((a.external_product_id, pid), 0) for a in anchor_metas)

        if b_rule is not None:
            expl = (
                f"Khách mua {anc_name} đồng thời chọn {t_meta.product_name} trong "
                f"{b_rule.pair_count}/{b_rule.anchor_count} đơn ({b_rule.confidence * 100.0:.1f}% đơn, "
                f"hệ số đồng xuất hiện {b_rule.lift:.2f}×)."
            )
            sup_str: str | None = _fmt_pct(b_rule.support * 100.0)
            conf_str: str | None = _fmt_pct(b_rule.confidence * 100.0)
            lift_str: str | None = f"{b_rule.lift:.2f}"
            p_cnt = b_rule.pair_count
        else:
            expl = f"Được ưu tiên ghép cặp bổ trợ cùng {anc_name} theo quy tắc trưng bày của cửa hàng."
            sup_str = None
            conf_str = None
            lift_str = None
            p_cnt = 0

        cross_cards.append(
            ProductSuggestionCard(
                rank=len(cross_cards) + 1,
                recommendation_mode="BASKET_CROSS_SELL",
                product_id=t_meta.public_id,
                external_product_id=t_meta.external_product_id,
                product_name=t_meta.product_name,
                category=t_meta.category,
                unit=t_meta.unit,
                selling_price_vnd=str(t_meta.selling_price_vnd),
                in_stock_status=t_meta.in_stock_status,
                sellable_qty=t_meta.sellable_qty,
                active_campaign_badge_vi=t_meta.active_campaign_badge_vi,
                matched_anchor_external_id=anc_ext,
                matched_anchor_name=anc_name,
                pair_orders_count=p_cnt,
                support_pct=sup_str,
                confidence_pct=conf_str,
                lift_ratio=lift_str,
                relevance_score=_fmt_score(raw_rel),
                mmr_final_score=_fmt_score(mmr_s),
                merchandising_boosted=is_boosted,
                helpful_feedback_count=h_fb,
                catalog_deep_link=f"/products?q={t_meta.external_product_id}",
                explanation_vi=expl,
            )
        )

    # Cold-start complementary fallback when new/sparse anchor items have fewer than top_k rules
    cold_start_used = False
    if len(cross_cards) < top_k:
        anchor_cats = {a.category for a in anchor_metas}
        fallback_pool: list[tuple[str, float]] = []
        max_pop = max(item_counts.values(), default=1) or 1
        for pid, m in catalog.items():
            if pid in seen_ext or pid in chosen_ext_ids:
                continue
            if any((a.external_product_id, pid) in blocked_pairs for a in anchor_metas):
                suppressed_count += 1
                continue
            if policy.exclude_out_of_stock and m.in_stock_status == "OUT_OF_STOCK":
                continue
            pop_score = math.log1p(item_counts.get(pid, 0)) / math.log1p(max_pop)
            comp_bonus = 0.30 if m.category not in anchor_cats else 0.05
            fallback_pool.append((pid, pop_score + comp_bonus))

        fallback_pool.sort(key=lambda kv: (-kv[1], kv[0]))
        needed = top_k - len(cross_cards)
        picked_fb = _mmr_select(fallback_pool, catalog=catalog, top_k=needed, mmr_lambda=mmr_l)
        if picked_fb:
            cold_start_used = True
        for pid, raw_rel, mmr_s in picked_fb:
            t_meta = catalog[pid]
            chosen_ext_ids.add(pid)
            cross_cards.append(
                ProductSuggestionCard(
                    rank=len(cross_cards) + 1,
                    recommendation_mode="COLD_START_FALLBACK",
                    product_id=t_meta.public_id,
                    external_product_id=t_meta.external_product_id,
                    product_name=t_meta.product_name,
                    category=t_meta.category,
                    unit=t_meta.unit,
                    selling_price_vnd=str(t_meta.selling_price_vnd),
                    in_stock_status=t_meta.in_stock_status,
                    sellable_qty=t_meta.sellable_qty,
                    active_campaign_badge_vi=t_meta.active_campaign_badge_vi,
                    matched_anchor_external_id=anchor_metas[0].external_product_id,
                    matched_anchor_name=anchor_metas[0].product_name,
                    pair_orders_count=0,
                    support_pct=None,
                    confidence_pct=None,
                    lift_ratio=None,
                    relevance_score=_fmt_score(raw_rel),
                    mmr_final_score=_fmt_score(mmr_s),
                    merchandising_boosted=False,
                    helpful_feedback_count=0,
                    catalog_deep_link=f"/products?q={t_meta.external_product_id}",
                    explanation_vi=(
                        f"Bổ sung khởi đầu lạnh đa dạng ngành hàng ({t_meta.category}, "
                        f"{item_counts.get(pid, 0)} đơn trong kỳ) khi mặt hàng trong giỏ chưa đủ cặp mua chung đạt ngưỡng."
                    ),
                )
            )

    # Up-sell within the same category with governed price ratio bounds
    upsell_cards: list[UpsellSuggestionCard] = []
    if payload.include_upsell:
        u_min = Decimal(policy.upsell_min_price_ratio)
        u_max = Decimal(policy.upsell_max_price_ratio)
        seen_upsell_targets: set[str] = set()
        for anc in anchor_metas:
            if anc.selling_price_vnd <= Decimal("0"):
                continue
            min_p = anc.selling_price_vnd * u_min
            max_p = anc.selling_price_vnd * u_max
            cands_u = [
                m
                for m in catalog.values()
                if m.category == anc.category
                and m.external_product_id not in seen_ext
                and m.external_product_id not in seen_upsell_targets
                and (anc.external_product_id, m.external_product_id) not in blocked_pairs
                and min_p <= m.selling_price_vnd <= max_p
                and (not policy.exclude_out_of_stock or m.in_stock_status != "OUT_OF_STOCK")
            ]
            cands_u.sort(
                key=lambda m: (
                    -item_counts.get(m.external_product_id, 0),
                    m.selling_price_vnd,
                    m.external_product_id,
                )
            )
            for u_meta in cands_u[:2]:
                seen_upsell_targets.add(u_meta.external_product_id)
                delta = _round_vnd(u_meta.selling_price_vnd - anc.selling_price_vnd)
                ratio = (u_meta.selling_price_vnd / anc.selling_price_vnd).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                u_orders = item_counts.get(u_meta.external_product_id, 0)
                upsell_cards.append(
                    UpsellSuggestionCard(
                        rank=len(upsell_cards) + 1,
                        anchor_product_id=anc.public_id,
                        anchor_external_product_id=anc.external_product_id,
                        anchor_product_name=anc.product_name,
                        anchor_selling_price_vnd=str(anc.selling_price_vnd),
                        product_id=u_meta.public_id,
                        external_product_id=u_meta.external_product_id,
                        product_name=u_meta.product_name,
                        category=u_meta.category,
                        unit=u_meta.unit,
                        selling_price_vnd=str(u_meta.selling_price_vnd),
                        price_delta_vnd=str(delta),
                        price_ratio=f"{ratio:.2f}",
                        target_orders_count=u_orders,
                        in_stock_status=u_meta.in_stock_status,
                        sellable_qty=u_meta.sellable_qty,
                        active_campaign_badge_vi=u_meta.active_campaign_badge_vi,
                        catalog_deep_link=f"/products?q={u_meta.external_product_id}",
                        explanation_vi=(
                            f"Phiên bản cao hơn cùng danh mục {u_meta.category} thay cho {anc.product_name} "
                            f"(chênh lệch +{delta:,} ₫, tỷ lệ {ratio:.2f}×, {u_orders} đơn lịch sử).".replace(",", ".")
                        ),
                    )
                )
                if len(upsell_cards) >= top_k:
                    break
            if len(upsell_cards) >= top_k:
                break

    anchor_options = [
        RecommenderCatalogProductOption(
            product_id=a.public_id,
            external_product_id=a.external_product_id,
            product_name=a.product_name,
            category=a.category,
            unit=a.unit,
            selling_price_vnd=str(a.selling_price_vnd),
            in_stock_status=a.in_stock_status,
            sellable_qty=a.sellable_qty,
            active_campaign_badge_vi=a.active_campaign_badge_vi,
            orders_count_in_window=item_counts.get(a.external_product_id, 0),
        )
        for a in anchor_metas
    ]

    return BasketSuggestionsResponse(
        source_namespace=ns,
        data_classification=profile.data_classification,
        is_demo=(profile.data_classification != "REAL_DATA"),
        currency="VND",
        as_of_date=eff_as_of,
        location_id=loc_obj.public_id if loc_obj else None,
        location_label_vi=loc_lbl,
        total_baskets_analyzed=len(baskets),
        multi_item_baskets_count=sum(1 for b in baskets if len(b.items) >= 2),
        cold_start_triggered=cold_start_used,
        suppressed_by_rules_count=suppressed_count,
        category_diversity_pct=_compute_category_diversity_pct(
            [c.external_product_id for c in cross_cards], catalog
        ),
        anchor_items=anchor_options,
        cross_sell_items=cross_cards,
        upsell_items=upsell_cards,
        methodology_note_vi=BASKET_METHODOLOGY_NOTE_VI,
    )


def compute_personalized_suggestions(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: PersonalizedSuggestionsRequest,
) -> PersonalizedSuggestionsResponse:
    """Compute personalized item suggestions — strictly requires a valid consenting customer ID."""
    if not payload.customer_id:
        raise InvalidRecommenderOperationError(
            "Gợi ý cá nhân hóa bắt buộc phải có mã hồ sơ khách hàng hợp lệ. Với khách lẻ không định danh, vui lòng sử dụng gợi ý mua kèm theo giỏ hàng.",
            error_code="PERSONALIZED_REQUIRES_CUSTOMER_ID",
        )

    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    loc_obj, allowed_loc_ids, loc_lbl = _resolve_scoped_location(
        session,
        source_namespace=ns,
        scope=scope,
        requested_location_id=payload.location_id,
    )
    policy = _ensure_policy_in_tx(session, ns)

    raw_cid = payload.customer_id.strip()
    cust = session.scalar(
        select(CustomerProfile).where(
            CustomerProfile.source_namespace == ns,
            (CustomerProfile.public_id == raw_cid)
            | (CustomerProfile.customer_code == raw_cid)
            | (CustomerProfile.external_customer_ref == raw_cid),
        )
    )
    if cust is None:
        raise RecommenderNotFoundError(
            f"Không tìm thấy hồ sơ khách hàng '{raw_cid}' trong không gian dữ liệu hiện tại.",
            error_code="CUSTOMER_NOT_FOUND",
        )

    if allowed_loc_ids is not None and cust.home_location_id is not None:
        if int(cust.home_location_id) not in allowed_loc_ids:
            raise LocationAccessDeniedError()

    priv_pol = session.scalar(
        select(CustomerPrivacyPolicy).where(CustomerPrivacyPolicy.source_namespace == ns)
    )
    if priv_pol is not None and not priv_pol.allow_behavioral_segmentation:
        raise RecommenderConflictError(
            "Chính sách quyền riêng tư của không gian dữ liệu hiện đang tắt phân tích cá nhân hóa; chỉ cho phép gợi ý mua kèm theo giỏ hàng.",
            error_code="PERSONALIZATION_CONSENT_BLOCKED",
        )
    if cust.privacy_status != "ACTIVE" or cust.consent_status != "ANALYTICS_OPT_IN":
        raise RecommenderConflictError(
            f"Hồ sơ khách hàng '{cust.customer_code}' chưa đồng thuận phân tích cá nhân hóa hoặc đã ẩn danh; chỉ cho phép gợi ý mua kèm chung theo giỏ hàng.",
            error_code="PERSONALIZATION_CONSENT_BLOCKED",
        )

    eff_as_of = payload.as_of_date or _resolve_latest_order_date(
        session, source_namespace=ns, allowed_location_ids=allowed_loc_ids
    )
    ref_date = eff_as_of or vietnam_today()
    start_d = ref_date - timedelta(days=policy.lookback_days - 1)

    catalog = _load_catalog_metadata(
        session,
        source_namespace=ns,
        allowed_location_ids=allowed_loc_ids,
        as_of_date=ref_date,
    )
    catalog_by_pub = {m.public_id: m for m in catalog.values()}

    cart_excl: set[str] = set()
    for c_pid in payload.cart_product_ids:
        m = catalog.get(c_pid) or catalog_by_pub.get(c_pid)
        if m:
            cart_excl.add(m.external_product_id)

    baskets = (
        _load_unified_baskets(
            session,
            source_namespace=ns,
            allowed_location_ids=allowed_loc_ids,
            start_date=start_d,
            end_date=eff_as_of,
        )
        if eff_as_of is not None
        else []
    )
    valid_ids = set(catalog.keys())
    cust_hist_map, item_sims = _build_item_knn_similarity(baskets, valid_ids)
    train_item_counts: Counter[str] = Counter()
    cust_orders_cnt = 0
    for b in baskets:
        if b.customer_db_id == cust.id:
            cust_orders_cnt += 1
        for pid in b.items:
            if pid in valid_ids:
                train_item_counts[pid] += 1

    user_hist = cust_hist_map.get(int(cust.id), Counter())
    is_cold = len(user_hist) == 0

    cat_counter: Counter[str] = Counter()
    for h_pid, h_cnt in user_hist.items():
        if h_pid in catalog:
            cat_counter[catalog[h_pid].category] += h_cnt
    top_cats = [c for c, _ in cat_counter.most_common(3)]

    top_k = payload.top_k or policy.default_top_k
    scored = _score_personalized_for_customer(
        hist_counts=user_hist,
        train_item_counts=train_item_counts,
        item_sims=item_sims,
        catalog=catalog,
        strategy=payload.strategy,
        exclude_already_purchased=payload.exclude_already_purchased,
        exclude_out_of_stock=bool(policy.exclude_out_of_stock),
        cart_exclude_ids=cart_excl,
        top_k=top_k,
        mmr_lambda=float(policy.mmr_diversity_lambda),
    )

    cards: list[PersonalizedSuggestionCard] = []
    for idx, (pid, col_s, con_s, pop_s, mmr_s) in enumerate(scored, start=1):
        meta = catalog[pid]
        bought_before = pid in user_hist
        if is_cold:
            mode_lit = "COLD_START_FALLBACK"
            expl = (
                f"Khách hàng {cust.customer_code} chưa có đơn hàng trong kỳ phân tích — "
                f"gợi ý khởi đầu lạnh đa dạng hóa từ mặt hàng bán tốt ({meta.category})."
            )
        else:
            mode_lit = "PERSONALIZED_HYBRID"
            reasons: list[str] = []
            if col_s >= 0.35:
                reasons.append("tương đồng cao với các giỏ mua có cùng hành vi")
            if con_s >= 0.35:
                reasons.append(f"khớp nhóm ngành hàng ưa chuộng ({meta.category})")
            if not reasons:
                reasons.append("phổ biến ổn định và bổ trợ đa dạng danh mục")
            expl = f"Đề xuất cho mã {cust.customer_code}: {', '.join(reasons)}."

        cards.append(
            PersonalizedSuggestionCard(
                rank=idx,
                recommendation_mode=mode_lit,  # type: ignore[arg-type]
                product_id=meta.public_id,
                external_product_id=meta.external_product_id,
                product_name=meta.product_name,
                category=meta.category,
                unit=meta.unit,
                selling_price_vnd=str(meta.selling_price_vnd),
                in_stock_status=meta.in_stock_status,
                sellable_qty=meta.sellable_qty,
                active_campaign_badge_vi=meta.active_campaign_badge_vi,
                already_purchased_before=bought_before,
                collaborative_score=_fmt_score(col_s),
                content_affinity_score=_fmt_score(con_s),
                popularity_score=_fmt_score(pop_s),
                mmr_final_score=_fmt_score(mmr_s),
                catalog_deep_link=f"/products?q={meta.external_product_id}",
                explanation_vi=expl,
            )
        )

    return PersonalizedSuggestionsResponse(
        source_namespace=ns,
        data_classification=profile.data_classification,
        is_demo=(profile.data_classification != "REAL_DATA"),
        currency="VND",
        as_of_date=eff_as_of,
        location_id=loc_obj.public_id if loc_obj else None,
        location_label_vi=loc_lbl,
        customer_id=cust.public_id,
        customer_code=cust.customer_code,
        consent_status=cust.consent_status,
        historical_orders_count=cust_orders_cnt,
        distinct_products_bought=len(user_hist),
        top_historical_categories=top_cats,
        cold_start_status="COLD_START_POPULAR_DIVERSIFIED" if is_cold else "WARM_HISTORY",
        selected_strategy=payload.strategy,
        exclude_already_purchased=payload.exclude_already_purchased,
        category_diversity_pct=_compute_category_diversity_pct(
            [c.external_product_id for c in cards], catalog
        ),
        items=cards,
        methodology_note_vi=PERSONALIZED_METHODOLOGY_NOTE_VI,
    )


def get_or_run_recommender_evaluation(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    top_k: int = 5,
    as_of_date: date | None = None,
    persist_run: bool = False,
) -> RecommenderEvaluationResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    loc_obj, allowed_loc_ids, loc_lbl = _resolve_scoped_location(
        session,
        source_namespace=ns,
        scope=scope,
        requested_location_id=location_id,
    )
    policy = _ensure_policy_in_tx(session, ns)

    eff_as_of = as_of_date or _resolve_latest_order_date(
        session, source_namespace=ns, allowed_location_ids=allowed_loc_ids
    )
    ref_date = eff_as_of or vietnam_today()
    start_d = ref_date - timedelta(days=policy.lookback_days - 1)

    catalog = _load_catalog_metadata(
        session,
        source_namespace=ns,
        allowed_location_ids=allowed_loc_ids,
        as_of_date=ref_date,
    )
    baskets = (
        _load_unified_baskets(
            session,
            source_namespace=ns,
            allowed_location_ids=allowed_loc_ids,
            start_date=start_d,
            end_date=eff_as_of,
        )
        if eff_as_of is not None
        else []
    )
    _seg_ok, consenting_ids, _ = _load_consenting_customer_ids(
        session, source_namespace=ns, allowed_location_ids=allowed_loc_ids
    )

    b_eval = _evaluate_basket_temporal_holdout(
        baskets, catalog=catalog, policy=policy, top_k=top_k
    )
    p_eval = _evaluate_personalized_temporal_holdout(
        baskets,
        consenting_customer_ids=consenting_ids,
        catalog=catalog,
        policy=policy,
        top_k=top_k,
    )

    if persist_run:
        actor_id = int(current_user.id)
        for ev in (b_eval, p_eval):
            run_row = RecommenderEvalRun(
                public_id=f"revl_{secrets.token_hex(9)}",
                source_namespace=ns,
                location_id=int(loc_obj.id) if loc_obj else None,
                eval_scope=ev.eval_scope,
                eval_protocol="TEMPORAL_CHRONOLOGICAL_SPLIT_V1",
                eval_status=ev.eval_status,
                top_k=ev.top_k,
                cutoff_date=ev.cutoff_date,
                train_start_date=ev.train_start_date,
                train_end_date=ev.train_end_date,
                test_start_date=ev.test_start_date,
                test_end_date=ev.test_end_date,
                train_orders_count=ev.train_orders_count,
                test_cases_count=ev.test_cases_count,
                catalog_size=ev.catalog_size,
                champion_model_code=ev.champion_model_code,
                metrics_summary_json=json.dumps(
                    {
                        "candidates": [c.model_dump() for c in ev.candidates],
                        "note_vi": ev.note_vi,
                    },
                    ensure_ascii=False,
                ),
                data_classification=profile.data_classification,
                created_by_user_id=actor_id,
            )
            session.add(run_row)
            session.flush()
            if ev.eval_scope == "BASKET_ANONYMOUS_SAFE":
                b_eval = _eval_row_to_public(run_row)
            else:
                p_eval = _eval_row_to_public(run_row)

    recent_stmt = select(RecommenderEvalRun).where(RecommenderEvalRun.source_namespace == ns)
    if allowed_loc_ids is not None:
        recent_stmt = recent_stmt.where(RecommenderEvalRun.location_id.in_(allowed_loc_ids))
    recent_rows = session.scalars(
        recent_stmt.order_by(desc(RecommenderEvalRun.created_at), desc(RecommenderEvalRun.id)).limit(12)
    ).all()

    return RecommenderEvaluationResponse(
        source_namespace=ns,
        data_classification=profile.data_classification,
        is_demo=(profile.data_classification != "REAL_DATA"),
        location_id=loc_obj.public_id if loc_obj else None,
        location_label_vi=loc_lbl,
        top_k=top_k,
        basket_temporal_eval=b_eval,
        personalized_temporal_eval=p_eval,
        recent_runs=[_eval_row_to_public(r) for r in recent_rows],
    )


def update_recommender_policy(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateRecommenderPolicyRequest,
) -> RecommenderPolicyPublic:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Chỉ quản trị viên hoặc quản lý cấp toàn hệ thống mới được chỉnh ngưỡng cấu hình gợi ý chung."
        )

    policy = _ensure_policy_in_tx(session, ns)
    policy.min_pair_support_count = payload.min_pair_support_count
    policy.min_confidence = Decimal(payload.min_confidence).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    policy.min_lift = Decimal(payload.min_lift).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    policy.upsell_min_price_ratio = Decimal(payload.upsell_min_price_ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    policy.upsell_max_price_ratio = Decimal(payload.upsell_max_price_ratio).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    policy.default_top_k = payload.default_top_k
    policy.mmr_diversity_lambda = Decimal(payload.mmr_diversity_lambda).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    policy.exclude_out_of_stock = payload.exclude_out_of_stock
    policy.lookback_days = payload.lookback_days
    policy.updated_by_user_id = int(current_user.id)
    session.flush()
    return _policy_to_public(policy)


def create_merchandising_rule(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateMerchandisingRuleRequest,
) -> MerchandisingRulePublic:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace

    anc_p = _find_product_by_ref(session, ns, payload.anchor_product_id)
    tgt_p = _find_product_by_ref(session, ns, payload.target_product_id)
    if anc_p is None or tgt_p is None:
        raise RecommenderNotFoundError("Không tìm thấy sản phẩm gốc hoặc sản phẩm đích trong danh mục.")
    if anc_p.id == tgt_p.id:
        raise InvalidRecommenderOperationError(
            "Sản phẩm gốc và sản phẩm gợi ý trong quy tắc trưng bày phải khác nhau.",
            error_code="SELF_PAIR_RULE_FORBIDDEN",
        )

    existing = session.scalar(
        select(RecommenderMerchandisingRule).where(
            RecommenderMerchandisingRule.source_namespace == ns,
            RecommenderMerchandisingRule.anchor_product_id == anc_p.id,
            RecommenderMerchandisingRule.target_product_id == tgt_p.id,
        )
    )
    if existing is not None:
        existing.rule_type = payload.rule_type
        existing.status = "ACTIVE"
        existing.reason_note = payload.reason_note
        existing.created_by_user_id = int(current_user.id)
        session.flush()
        rule_row = existing
    else:
        rule_row = RecommenderMerchandisingRule(
            public_id=f"rmrl_{secrets.token_hex(8)}",
            source_namespace=ns,
            anchor_product_id=int(anc_p.id),
            target_product_id=int(tgt_p.id),
            rule_type=payload.rule_type,
            status="ACTIVE",
            reason_note=payload.reason_note,
            created_by_user_id=int(current_user.id),
        )
        session.add(rule_row)
        session.flush()

    return MerchandisingRulePublic(
        rule_id=rule_row.public_id,
        anchor_product_id=anc_p.public_id,
        anchor_external_product_id=anc_p.external_product_id,
        anchor_product_name=anc_p.product_name,
        target_product_id=tgt_p.public_id,
        target_external_product_id=tgt_p.external_product_id,
        target_product_name=tgt_p.product_name,
        rule_type=rule_row.rule_type,  # type: ignore[arg-type]
        status=rule_row.status,  # type: ignore[arg-type]
        reason_note=rule_row.reason_note,
        created_by_display_name=current_user.display_name,
        updated_at=rule_row.updated_at,
    )


def update_merchandising_rule(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    rule_id: str,
    payload: UpdateMerchandisingRuleRequest,
) -> MerchandisingRulePublic:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace

    rule_row = session.scalar(
        select(RecommenderMerchandisingRule).where(
            RecommenderMerchandisingRule.source_namespace == ns,
            RecommenderMerchandisingRule.public_id == rule_id,
        )
    )
    if rule_row is None:
        raise RecommenderNotFoundError("Không tìm thấy quy tắc trưng bày cần cập nhật.")

    if payload.rule_type is not None:
        rule_row.rule_type = payload.rule_type
    if payload.status is not None:
        rule_row.status = payload.status
    if payload.reason_note is not None:
        rule_row.reason_note = payload.reason_note
    session.flush()

    anc_p = session.get(Product, rule_row.anchor_product_id)
    tgt_p = session.get(Product, rule_row.target_product_id)
    if anc_p is None or tgt_p is None:
        raise RecommenderNotFoundError("Sản phẩm tham chiếu của quy tắc không còn tồn tại.")

    return MerchandisingRulePublic(
        rule_id=rule_row.public_id,
        anchor_product_id=anc_p.public_id,
        anchor_external_product_id=anc_p.external_product_id,
        anchor_product_name=anc_p.product_name,
        target_product_id=tgt_p.public_id,
        target_external_product_id=tgt_p.external_product_id,
        target_product_name=tgt_p.product_name,
        rule_type=rule_row.rule_type,  # type: ignore[arg-type]
        status=rule_row.status,  # type: ignore[arg-type]
        reason_note=rule_row.reason_note,
        created_by_display_name=current_user.display_name,
        updated_at=rule_row.updated_at,
    )


def submit_recommender_feedback(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: SubmitRecommenderFeedbackRequest,
) -> RecommenderFeedbackPublic:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    loc_obj, _allowed, _lbl = _resolve_scoped_location(
        session,
        source_namespace=ns,
        scope=scope,
        requested_location_id=payload.location_id,
    )

    rec_prod = _find_product_by_ref(session, ns, payload.recommended_external_product_id)
    if rec_prod is None:
        raise RecommenderNotFoundError("Không tìm thấy sản phẩm được gợi ý trong danh mục.")

    anc_prod: Product | None = None
    if payload.anchor_external_product_id:
        anc_prod = _find_product_by_ref(session, ns, payload.anchor_external_product_id)
        if anc_prod is None:
            raise RecommenderNotFoundError("Không tìm thấy sản phẩm gốc trong danh mục.")

    cust_obj: CustomerProfile | None = None
    if payload.customer_id:
        cust_obj = session.scalar(
            select(CustomerProfile).where(
                CustomerProfile.source_namespace == ns,
                (CustomerProfile.public_id == payload.customer_id)
                | (CustomerProfile.customer_code == payload.customer_id),
            )
        )

    fb_row = RecommenderFeedbackEvent(
        public_id=f"rfbk_{secrets.token_hex(8)}",
        source_namespace=ns,
        location_id=int(loc_obj.id) if loc_obj else None,
        recommendation_mode=payload.recommendation_mode,
        anchor_external_product_id=anc_prod.external_product_id if anc_prod else None,
        recommended_external_product_id=rec_prod.external_product_id,
        customer_id=int(cust_obj.id) if cust_obj else None,
        verdict=payload.verdict,
        reason_note=payload.reason_note,
        actor_user_id=int(current_user.id),
    )
    session.add(fb_row)
    session.flush()

    return RecommenderFeedbackPublic(
        feedback_id=fb_row.public_id,
        recommendation_mode=fb_row.recommendation_mode,  # type: ignore[arg-type]
        anchor_external_product_id=fb_row.anchor_external_product_id,
        anchor_product_name=anc_prod.product_name if anc_prod else None,
        recommended_external_product_id=rec_prod.external_product_id,
        recommended_product_name=rec_prod.product_name,
        customer_code=cust_obj.customer_code if cust_obj else None,
        verdict=fb_row.verdict,  # type: ignore[arg-type]
        reason_note=fb_row.reason_note,
        actor_display_name=current_user.display_name,
        created_at=fb_row.created_at,
    )
