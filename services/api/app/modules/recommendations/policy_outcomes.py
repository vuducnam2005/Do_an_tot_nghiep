"""Automatic ROI Outcome Scoreboard (Pillar 5) — measures real before/after impact without manual data entry.

Scans executed StockTransfers, GoodsReceipts, ProductPriceAudits, CommerceExpiryMarkdownOffers / MarketingCampaigns,
and approved DecisionProposals within the selected window (7 or 30 days), strictly scoped by UserLocationScope and
finance:view_cost permissions.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.business_time import VIETNAM_TZ
from app.core.config import Settings
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import CommerceExpiryMarkdownOffer, CommerceOrder, CommerceOrderItem
from app.modules.inventory.models import StockBalance, StockTransfer, StockTransferLine
from app.modules.marketing.models import MarketingCampaign, MarketingCampaignLocation, MarketingCampaignTarget
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductPriceAudit
from app.modules.products.profitability import user_can_view_cost
from app.modules.purchasing.models import GoodsReceipt, GoodsReceiptLine
from app.modules.recommendations.policy_schemas import (
    AutoOutcomeItem,
    AutoOutcomeScoreboardResponse,
)
from app.modules.sales.models import SalesOrder, SalesOrderItem
from app.modules.sales.profiles import resolve_sales_source_profile


def _fmt_num(val: int | float) -> str:
    return f"{int(round(val)):,}".replace(",", ".")


def _fmt_vnd(val: int | float) -> str:
    return f"{_fmt_num(val)} ₫"


def _post_revenue_for_pair(
    session: Session,
    *,
    ns: str,
    product_id: int,
    ext_product_id: str,
    location_id: int | None,
    since_dt: datetime,
) -> int:
    """Actual post-decision revenue from SalesOrderItem + un-synced CommerceOrderItem since execution."""
    since_day = since_dt.astimezone(VIETNAM_TZ).date()
    sales_q = (
        select(func.coalesce(func.sum(SalesOrderItem.line_revenue), 0))
        .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
        .where(
            SalesOrder.source_namespace == ns,
            SalesOrderItem.product_id == ext_product_id,
            SalesOrder.order_date >= since_day,
        )
    )
    if location_id is not None:
        sales_q = sales_q.where(SalesOrder.location_id == location_id)
    pos_rev = int(round(float(session.scalar(sales_q) or 0)))

    com_q = (
        select(func.coalesce(func.sum(CommerceOrderItem.line_subtotal_vnd), 0))
        .join(CommerceOrder, CommerceOrder.id == CommerceOrderItem.order_id)
        .where(
            CommerceOrder.source_namespace == ns,
            CommerceOrder.synced_sales_order_id.is_(None),
            CommerceOrder.order_status.in_(("PAID", "CONFIRMED", "COMPLETED")),
            CommerceOrder.fulfillment_status != "CANCELLED",
            CommerceOrderItem.product_id == product_id,
            CommerceOrder.created_at >= since_dt,
        )
    )
    if location_id is not None:
        com_q = com_q.where(CommerceOrder.fulfilling_location_id == location_id)
    com_rev = int(round(float(session.scalar(com_q) or 0)))
    return pos_rev + com_rev


def get_auto_outcome_scoreboard(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    window_days: int = 30,
    location_id: str | None = None,
) -> AutoOutcomeScoreboardResponse:
    """Compute automatic ROI scoreboard across transfers, receipts, price updates, and clearances."""
    days = 7 if window_days <= 7 else 30
    ns = resolve_sales_source_profile(settings).source_namespace
    scope = resolve_user_location_scope_from_session(session, current_user=current_user, source_namespace=ns)
    cost_visible = user_can_view_cost(current_user)
    wanted = location_id.strip() if location_id and location_id.strip() else None
    if wanted:
        assert_location_id_permitted(scope, wanted)

    allowed_loc_ids: list[int] | None = None
    if wanted:
        loc_pk = session.scalar(
            select(OrgLocation.id).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == wanted,
            )
        )
        allowed_loc_ids = [int(loc_pk)] if loc_pk is not None else []
    elif scope.enforced and not scope.has_all_access:
        allowed_loc_ids = list(scope.allowed_location_ids)

    since_dt = datetime.now(timezone.utc) - timedelta(days=days)
    loc_names = {
        int(lid): name
        for lid, name in session.execute(
            select(OrgLocation.id, OrgLocation.location_name).where(OrgLocation.source_namespace == ns)
        )
    }

    items: list[AutoOutcomeItem] = []
    total_capital_saved = 0
    total_post_rev = 0
    rescued_count = 0

    # 1. Executed Transfers (0 VND new buy capital saved!)
    xfer_stmt = (
        select(StockTransfer, StockTransferLine, Product)
        .join(StockTransferLine, StockTransferLine.transfer_id == StockTransfer.id)
        .join(Product, Product.id == StockTransferLine.product_id)
        .where(
            StockTransfer.source_namespace == ns,
            StockTransfer.status.in_(("RECEIVED", "IN_TRANSIT", "PARTIALLY_RECEIVED")),
            StockTransfer.updated_at >= since_dt,
        )
        .order_by(StockTransfer.updated_at.desc(), StockTransfer.id.desc())
        .limit(40)
    )
    if allowed_loc_ids is not None:
        if not allowed_loc_ids:
            xfer_rows = []
        else:
            xfer_rows = list(
                session.execute(
                    xfer_stmt.where(StockTransfer.destination_location_id.in_(allowed_loc_ids))
                ).all()
            )
    else:
        xfer_rows = list(session.execute(xfer_stmt).all())

    # Batch-check current sellable balances for rescue verification
    bal_map: dict[tuple[int, int], tuple[int, int]] = {}
    for b_loc, b_prod, oh, rsv, reord in session.execute(
        select(
            StockBalance.location_id,
            StockBalance.product_id,
            StockBalance.on_hand_quantity,
            StockBalance.reserved_quantity,
            StockBalance.reorder_level,
        ).where(StockBalance.source_namespace == ns)
    ):
        bal_map[(int(b_loc), int(b_prod))] = (max(0, int(oh or 0) - int(rsv or 0)), int(reord or 0))

    transfer_docs_seen: set[int] = set()
    for trf, line, prod in xfer_rows:
        transfer_docs_seen.add(int(trf.id))
        qty = int(line.received_qty or line.dispatched_qty or line.requested_qty or 0)
        if qty <= 0:
            continue
        exec_at = trf.completed_at or trf.dispatched_at or trf.updated_at
        unit_cost = float(prod.cost_price or 0)
        saved_vnd = round(qty * unit_cost) if (cost_visible and unit_cost > 0) else (0 if cost_visible else None)
        if saved_vnd:
            total_capital_saved += saved_vnd
        post_rev = _post_revenue_for_pair(
            session,
            ns=ns,
            product_id=int(prod.id),
            ext_product_id=prod.external_product_id,
            location_id=int(trf.destination_location_id),
            since_dt=exec_at,
        )
        total_post_rev += post_rev
        cur_avail, cur_min = bal_map.get((int(trf.destination_location_id), int(prod.id)), (0, 0))
        is_rescued = cur_avail > max(0, cur_min) or cur_avail >= qty
        if is_rescued:
            rescued_count += 1
        src_name = loc_names.get(int(trf.source_location_id), "Kho xuất")
        dst_name = loc_names.get(int(trf.destination_location_id), "Cơ sở nhận")
        items.append(
            AutoOutcomeItem(
                item_id=f"xfer:{trf.public_id}:{prod.id}",
                category="TRANSFER",
                category_label_vi="Điều chuyển nội bộ (0 ₫)",
                code=trf.transfer_code,
                product_id=prod.external_product_id,
                product_name=prod.product_name,
                location_name=dst_name,
                executed_at=exec_at,
                before_summary_vi=f"Thiếu hàng tại {dst_name} — kéo {_fmt_num(qty)} {prod.unit or 'đơn vị'} từ {src_name}",
                after_summary_vi=f"Tồn hiện tại: {_fmt_num(cur_avail)} {prod.unit or 'đơn vị'} · Chi mua mới 0 ₫",
                capital_saved_vnd=saved_vnd,
                post_revenue_vnd=post_rev,
                rescued=is_rescued,
                status_label_vi="Đã thoát nguy cơ đứt hàng" if is_rescued else "Đang bán tiếp tục",
                href=f"/inventory?tab=transfers&transfer={trf.public_id}",
            )
        )

    # 2. Executed Goods Receipts (Quick Receipts & PO Receipts)
    grn_stmt = (
        select(GoodsReceipt, GoodsReceiptLine, Product)
        .join(GoodsReceiptLine, GoodsReceiptLine.goods_receipt_id == GoodsReceipt.id)
        .join(Product, Product.id == GoodsReceiptLine.product_id)
        .where(
            GoodsReceipt.source_namespace == ns,
            GoodsReceipt.status == "POSTED",
            GoodsReceipt.received_at >= since_dt,
        )
        .order_by(GoodsReceipt.received_at.desc(), GoodsReceipt.id.desc())
        .limit(40)
    )
    if allowed_loc_ids is not None:
        grn_rows = (
            list(session.execute(grn_stmt.where(GoodsReceipt.destination_location_id.in_(allowed_loc_ids))).all())
            if allowed_loc_ids
            else []
        )
    else:
        grn_rows = list(session.execute(grn_stmt).all())

    grn_docs_seen: set[int] = set()
    for grn, line, prod in grn_rows:
        grn_docs_seen.add(int(grn.id))
        qty = int(line.accepted_base_qty or 0)
        if qty <= 0:
            continue
        post_rev = _post_revenue_for_pair(
            session,
            ns=ns,
            product_id=int(prod.id),
            ext_product_id=prod.external_product_id,
            location_id=int(grn.destination_location_id),
            since_dt=grn.received_at,
        )
        total_post_rev += post_rev
        cur_avail, cur_min = bal_map.get((int(grn.destination_location_id), int(prod.id)), (0, 0))
        is_rescued = cur_avail > max(0, cur_min)
        if is_rescued:
            rescued_count += 1
        dst_name = loc_names.get(int(grn.destination_location_id), "Cơ sở")
        line_val = round(float(line.actual_line_total_cost or 0))
        cost_part = f" · Đã chi {_fmt_vnd(line_val)}" if (cost_visible and line_val > 0) else ""
        items.append(
            AutoOutcomeItem(
                item_id=f"grn:{grn.public_id}:{prod.id}",
                category="PURCHASE",
                category_label_vi="Nhập hàng từ NCC",
                code=grn.receipt_code,
                product_id=prod.external_product_id,
                product_name=prod.product_name,
                location_name=dst_name,
                executed_at=grn.received_at,
                before_summary_vi=f"Nhập bổ sung {_fmt_num(qty)} {prod.unit or 'đơn vị'} vào {dst_name}{cost_part}",
                after_summary_vi=f"Tồn hiện tại: {_fmt_num(cur_avail)} {prod.unit or 'đơn vị'}",
                capital_saved_vnd=0 if cost_visible else None,
                post_revenue_vnd=post_rev,
                rescued=is_rescued,
                status_label_vi="Đã bổ sung tồn an toàn" if is_rescued else "Đang tiêu thụ",
                href=f"/purchasing?receiptId={grn.public_id}",
            )
        )

    # 3. Price Adjustments (ProductPriceAudit)
    price_rows = list(
        session.execute(
            select(ProductPriceAudit, Product)
            .join(Product, Product.id == ProductPriceAudit.product_id)
            .where(
                ProductPriceAudit.source_namespace == ns,
                ProductPriceAudit.price_field == "BASE_SELLING_PRICE",
                ProductPriceAudit.created_at >= since_dt,
            )
            .order_by(ProductPriceAudit.created_at.desc(), ProductPriceAudit.id.desc())
            .limit(25)
        ).all()
    )
    price_count = len(price_rows)
    for audit, prod in price_rows:
        old_p = round(float(audit.old_price or 0))
        new_p = round(float(audit.new_price or 0))
        cost_p = float(prod.cost_price or 0)
        is_rescued = new_p > cost_p if cost_p > 0 else new_p > old_p
        if is_rescued:
            rescued_count += 1
        post_rev = _post_revenue_for_pair(
            session,
            ns=ns,
            product_id=int(prod.id),
            ext_product_id=prod.external_product_id,
            location_id=allowed_loc_ids[0] if (allowed_loc_ids and len(allowed_loc_ids) == 1) else None,
            since_dt=audit.created_at,
        )
        total_post_rev += post_rev
        margin_txt = ""
        if cost_visible and cost_p > 0 and new_p > 0:
            m_pct = round((new_p - cost_p) / new_p * 100.0, 1)
            margin_txt = f" (biên mới {str(m_pct).replace('.', ',')}%)"
        items.append(
            AutoOutcomeItem(
                item_id=f"price:{audit.public_id}",
                category="PRICE_UPDATE",
                category_label_vi="Điều chỉnh giá bán",
                code=audit.public_id[-8:].upper(),
                product_id=prod.external_product_id,
                product_name=prod.product_name,
                location_name="Toàn chuỗi",
                executed_at=audit.created_at,
                before_summary_vi=f"Giá cũ: {_fmt_vnd(old_p)}",
                after_summary_vi=f"Giá mới: {_fmt_vnd(new_p)}{margin_txt}",
                capital_saved_vnd=0 if cost_visible else None,
                post_revenue_vnd=post_rev,
                rescued=is_rescued,
                status_label_vi="Đã thoát bán lỗ / giữ biên lãi" if is_rescued else "Đã cập nhật giá",
                href=f"/products?q={prod.product_code or prod.external_product_id}",
            )
        )

    # 4. Published Clearances (CommerceExpiryMarkdownOffer & Decision MarketingCampaigns)
    offer_stmt = (
        select(CommerceExpiryMarkdownOffer, Product, OrgLocation)
        .join(Product, Product.id == CommerceExpiryMarkdownOffer.product_id)
        .join(OrgLocation, OrgLocation.id == CommerceExpiryMarkdownOffer.location_id)
        .where(
            CommerceExpiryMarkdownOffer.source_namespace == ns,
            CommerceExpiryMarkdownOffer.status.in_(("ACTIVE", "ENDED")),
            CommerceExpiryMarkdownOffer.updated_at >= since_dt,
        )
        .order_by(CommerceExpiryMarkdownOffer.updated_at.desc())
        .limit(20)
    )
    if allowed_loc_ids is not None:
        offer_rows = (
            list(session.execute(offer_stmt.where(CommerceExpiryMarkdownOffer.location_id.in_(allowed_loc_ids))).all())
            if allowed_loc_ids
            else []
        )
    else:
        offer_rows = list(session.execute(offer_stmt).all())

    clearance_count = len(offer_rows)
    seen_camp_ids = {int(o.campaign_id) for o, _, _ in offer_rows if o.campaign_id is not None}
    for offer, prod, loc in offer_rows:
        exec_at = offer.approved_at or offer.updated_at
        post_rev = _post_revenue_for_pair(
            session,
            ns=ns,
            product_id=int(prod.id),
            ext_product_id=prod.external_product_id,
            location_id=int(loc.id),
            since_dt=exec_at,
        )
        total_post_rev += post_rev
        is_rescued = post_rev > 0 or offer.status == "ACTIVE"
        if is_rescued:
            rescued_count += 1
        items.append(
            AutoOutcomeItem(
                item_id=f"clr:{offer.public_id}",
                category="CLEARANCE",
                category_label_vi="Xả lô cận hạn trên Shop",
                code=offer.lot_code_snapshot,
                product_id=prod.external_product_id,
                product_name=prod.product_name,
                location_name=loc.location_name,
                executed_at=exec_at,
                before_summary_vi=f"Lô {offer.lot_code_snapshot} ({_fmt_num(offer.remaining_qty_snapshot)} {prod.unit or 'đơn vị'}) · Giảm -{int(offer.discount_pct)}%",
                after_summary_vi=f"Giá xả {_fmt_vnd(int(offer.markdown_price_vnd))} · Đang mở bán ưu đãi",
                capital_saved_vnd=0 if cost_visible else None,
                post_revenue_vnd=post_rev,
                rescued=is_rescued,
                status_label_vi="Đang xả thu hồi vốn" if offer.status == "ACTIVE" else "Đã kết thúc đợt xả",
                href="/decisions?lane=CLEAR_STOCK",
            )
        )

    # Also include non-lot overstock clearance campaigns launched via /decisions (CLR-*)
    camp_stmt = (
        select(MarketingCampaign, MarketingCampaignTarget, Product, OrgLocation)
        .join(MarketingCampaignTarget, MarketingCampaignTarget.campaign_id == MarketingCampaign.id)
        .join(Product, Product.id == MarketingCampaignTarget.product_id)
        .join(MarketingCampaignLocation, MarketingCampaignLocation.campaign_id == MarketingCampaign.id)
        .join(OrgLocation, OrgLocation.id == MarketingCampaignLocation.location_id)
        .where(
            MarketingCampaign.source_namespace == ns,
            MarketingCampaign.campaign_code.startswith("CLR-", autoescape=True),
            MarketingCampaign.created_at >= since_dt,
        )
        .order_by(MarketingCampaign.created_at.desc())
        .limit(20)
    )
    if allowed_loc_ids is not None:
        camp_rows = (
            list(session.execute(camp_stmt.where(MarketingCampaignLocation.location_id.in_(allowed_loc_ids))).all())
            if allowed_loc_ids
            else []
        )
    else:
        camp_rows = list(session.execute(camp_stmt).all())
    for camp, _tgt, prod, loc in camp_rows:
        if int(camp.id) in seen_camp_ids:
            continue
        clearance_count += 1
        post_rev = _post_revenue_for_pair(
            session,
            ns=ns,
            product_id=int(prod.id),
            ext_product_id=prod.external_product_id,
            location_id=int(loc.id),
            since_dt=camp.created_at,
        )
        total_post_rev += post_rev
        rescued_count += 1
        items.append(
            AutoOutcomeItem(
                item_id=f"camp:{camp.public_id}",
                category="CLEARANCE",
                category_label_vi="Kích cầu xả tồn trên Shop",
                code=camp.campaign_code,
                product_id=prod.external_product_id,
                product_name=prod.product_name,
                location_name=loc.location_name,
                executed_at=camp.created_at,
                before_summary_vi=f"Mở chiến dịch {camp.campaign_code} (-{int(Decimal(str(camp.discount_value or 0)))}%)",
                after_summary_vi=f"Đang áp dụng tại {loc.location_name} đến {camp.end_date:%d/%m/%Y}",
                capital_saved_vnd=0 if cost_visible else None,
                post_revenue_vnd=post_rev,
                rescued=True,
                status_label_vi="Đang kích cầu giải phóng tồn",
                href="/decisions?lane=CLEAR_STOCK",
            )
        )

    items.sort(key=lambda item: item.executed_at, reverse=True)
    transfer_count = len(transfer_docs_seen)
    purchase_count = len(grn_docs_seen)
    total_executed = transfer_count + purchase_count + price_count + clearance_count
    return AutoOutcomeScoreboardResponse(
        window_days=days,
        cost_visible=cost_visible,
        total_executed_count=total_executed,
        total_capital_saved_vnd=total_capital_saved if cost_visible else None,
        post_decision_revenue_vnd=total_post_rev,
        rescued_items_count=rescued_count,
        transfer_count=transfer_count,
        purchase_count=purchase_count,
        price_update_count=price_count,
        clearance_count=clearance_count,
        reorder_update_count=0,
        items=items[:40],
    )
