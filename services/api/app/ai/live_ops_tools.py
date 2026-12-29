"""Real-time operational read tools for the Retail AI Assistant.

Every tool in this module is:
- Strictly read-only (zero SQL/mutation execution, zero raw PII, zero secrets).
- Strictly RBAC & ORG-45 location-scope enforced before any DB read.
- Strictly cost-gated (`can_view_cost`) so non-cost roles never see COGS, unit cost, gross profit, or payables.
- Grounded in `EvidenceLedger` so the post-generation numeric verifier validates every emitted figure.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
import re
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.ai.context_builder import sanitize_context_label
from app.ai.conversational_schemas import AssistantCitationItem, AssistantToolCallAudit
from app.ai.question_scope import fold
from app.core.business_time import VIETNAM_TZ, vietnam_today
from app.core.config import Settings
from app.db.session import session_scope
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import (
    CommerceOrder,
    CommerceOrderServiceReview,
    CommerceRefund,
    CommerceReturnRequest,
    CommerceReview,
)
from app.modules.cskh.models import CskhConversation
from app.modules.finance.models import SalesCustomerReturn, SalesCustomerReturnLine
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.models import StockBalance
from app.modules.marketing.models import MarketingCampaign
from app.modules.organization.access import UserLocationScope
from app.modules.organization.models import OrgLocation
from app.modules.products.models import Product, ProductCategory
from app.modules.products.profitability import user_can_view_cost
from app.modules.purchasing.cashflow_service import (
    compute_receipt_remaining_payable,
    get_purchasing_cashflow_summary,
)
from app.modules.purchasing.models import GoodsReceipt, PurchaseOrder, Supplier
from app.modules.sales.models import OperationalSaleOrder, SalesOrder, SalesOrderItem

_SANDBOX_CHANNEL = "ONLINE_SANDBOX_TEST"

_SEARCH_STOPWORDS = frozenset(
    {
        "hom", "nay", "qua", "tuan", "thang", "nam", "ngay", "gio", "hien", "tai",
        "ban", "duoc", "nhieu", "nhat", "it", "chay", "cham", "top", "xep", "hang",
        "ton", "kho", "con", "bao", "nhieu", "het", "sap", "thieu", "lo", "can", "date",
        "han", "su", "dung", "gia", "tien", "chi", "nhanh", "co", "so", "cua", "toan",
        "chuoi", "he", "thong", "san", "pham", "mat", "mon", "nao", "cai", "gi", "la",
        "the", "ra", "sao", "cho", "toi", "xem", "kiem", "tra", "tim", "biet", "ve",
        "va", "hay", "hoac", "voi", "cung", "cac", "nhung", "trong", "tai", "o", "tu",
        "den", "cua", "da", "dang", "se", "khong", "chua", "phai", "can", "lam", "di",
        "nha", "cap", "mua", "nhap", "don", "online", "quay", "tong", "khoi", "luong",
        "doanh", "thu", "loi", "nhuan", "lai", "dong", "phieu", "bao", "cao", "danh",
        "muc", "nganh", "nguon", "du", "lieu", "ai", "tro", "ly", "giup", "minh", "em",
        "anh", "chi", "bac", "hoi", "sieu", "thi", "khach", "truc", "tuyen", "website",
    }
)

_PO_STATUS_VI: dict[str, str] = {
    "DRAFT": "Nháp",
    "SUBMITTED": "Chờ duyệt",
    "APPROVED": "Đã duyệt / Đang chờ nhận",
    "PARTIALLY_RECEIVED": "Đã nhận một phần",
    "RECEIVED": "Đã nhận đủ",
    "CLOSED": "Đã đóng",
    "CANCELLED": "Đã hủy",
}


def _fmt_vnd(amount: int | float | Decimal | None, currency: str = "VND") -> str:
    if amount is None:
        return "Chưa xác định"
    rounded = int(round(float(amount)))
    formatted = f"{rounded:,}".replace(",", ".")
    return f"{formatted} ₫" if currency == "VND" else f"{formatted} {currency}"


def _fmt_int(val: int | float | None, suffix: str = "") -> str:
    if val is None:
        return "Chưa xác định"
    rounded = int(round(float(val)))
    formatted = f"{rounded:,}".replace(",", ".")
    return f"{formatted}{(' ' + suffix) if suffix else ''}"


def _fmt_pct(val: float | None) -> str:
    if val is None:
        return "Chưa xác định"
    return f"{val:.1f}%".replace(".", ",")


def _fmt_period(start: date | None, end: date | None) -> str:
    if start and end:
        if start == end:
            return f"Ngày {start.strftime('%d/%m/%Y')}"
        return f"{start.strftime('%d/%m/%Y')} – {end.strftime('%d/%m/%Y')}"
    if start:
        return f"Từ {start.strftime('%d/%m/%Y')}"
    if end:
        return f"Đến {end.strftime('%d/%m/%Y')}"
    return "Hiện tại"


def _vn_day_bounds_utc(start_day: date, end_day: date) -> tuple[datetime, datetime]:
    start_local = datetime.combine(start_day, time.min, tzinfo=VIETNAM_TZ)
    end_excl_local = datetime.combine(end_day + timedelta(days=1), time.min, tzinfo=VIETNAM_TZ)
    return start_local.astimezone(timezone.utc), end_excl_local.astimezone(timezone.utc)


def _channel_label_vi(raw_channel: str | None) -> str:
    ch = (raw_channel or "").strip().upper()
    if ch in ("ONLINE_STOREFRONT", "ONLINE", "WEBSITE", "ECOMMERCE"):
        return "Website trực tuyến"
    if ch in ("POS", "COUNTER", "IN_STORE", "OFFLINE", "STORE", "TAI_QUAY") or ch.startswith("CH_") or not ch:
        return "Tại quầy"
    return sanitize_context_label(raw_channel or "Tại quầy")


def _resolve_allowed_loc_db_ids(
    session: Session,
    *,
    source_namespace: str,
    scope: UserLocationScope,
    eff_loc_public_id: str | None,
) -> tuple[list[int] | None, dict[int, OrgLocation], str]:
    """Return (allowed_db_ids_or_None, all_active_locs_by_id, scope_label_vi)."""
    all_locs = list(
        session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.status == "ACTIVE",
                OrgLocation.is_system_unknown.is_(False),
            )
            .order_by(OrgLocation.id.asc())
        )
    )
    by_id = {int(loc.id): loc for loc in all_locs}
    by_pub = {str(loc.public_id): loc for loc in all_locs}

    if eff_loc_public_id:
        chosen = by_pub.get(eff_loc_public_id)
        if chosen is not None:
            return [int(chosen.id)], by_id, sanitize_context_label(chosen.location_name)
        return [-1], by_id, eff_loc_public_id

    if scope.enforced and not scope.has_all_access:
        allowed_ids = [int(i) for i in scope.allowed_location_ids]
        names = [sanitize_context_label(by_id[i].location_name) for i in allowed_ids if i in by_id]
        label = ", ".join(names) if names else "Các cơ sở được phân quyền"
        return allowed_ids or [-1], by_id, label

    return None, by_id, "Toàn chuỗi"


def _add_fact(
    bundle: Any,
    *,
    fact_id: str,
    source_tool: str,
    source_tool_label_vi: str,
    label_vi: str,
    value: float | int,
    formatted_value: str,
    kind: str,
    period_label: str,
    scope_label_vi: str,
    deep_link_href: str,
) -> str:
    cite_id = bundle.next_cite_id()
    unit = "VND" if kind == "currency" else ("PERCENT" if kind == "percent" else "COUNT")
    bundle.ledger.add_fact(
        fact_id=fact_id,
        cite=AssistantCitationItem(
            cite_id=cite_id,
            fact_id=fact_id,
            source_tool=source_tool,
            source_tool_label_vi=source_tool_label_vi,
            label_vi=label_vi,
            formatted_value=formatted_value,
            raw_value=float(value),
            unit=unit,
            currency="VND" if kind == "currency" else None,
            period_label=period_label,
            scope_label_vi=scope_label_vi,
            snapshot_id=bundle.pinned_snapshot_id,
            deep_link_href=deep_link_href,
        ),
        value=value,
        kind=kind,
    )
    return cite_id


def _add_support(
    bundle: Any,
    *,
    fact_id: str,
    cite_id: str,
    label_vi: str,
    value: float | int | None,
    kind: str,
    source_tool: str,
) -> None:
    if value is None:
        return
    bundle.ledger.add_supporting_value(
        fact_id=fact_id,
        cite_id=cite_id,
        label_vi=label_vi,
        value=value,
        kind=kind,
        source_tool=source_tool,
    )


def _extract_product_search_tokens(raw_query: str | None) -> list[str]:
    if not raw_query:
        return []
    folded = fold(raw_query)
    # Strip store names so searching "tồn kho sữa ở Phố Xốm" searches "sữa", not "phố xốm"
    for store_noise in (
        "pho xom", "tran duy hung", "huynh thuc khang", "cau giay", "minh khai",
        "hn01", "hn02", "hn03", "hn04", "hn05", "kho tong", "kho trung tam",
    ):
        folded = re.sub(rf"\b{re.escape(store_noise)}\b", " ", folded)
    raw_tokens = re.findall(r"[a-z0-9]+", folded)
    meaningful = [tok for tok in raw_tokens if len(tok) >= 2 and tok not in _SEARCH_STOPWORDS]
    # Deduplicate preserving order
    seen: set[str] = set()
    out: list[str] = []
    for tok in meaningful:
        if tok not in seen:
            seen.add(tok)
            out.append(tok)
    return out[:6]


# ---------------------------------------------------------------------------
# 1. LIVE SALES & PRODUCT RANKING SNAPSHOT (REAL-TIME POSTGRESQL)
# ---------------------------------------------------------------------------
def run_live_sales_and_products_snapshot(
    bundle: Any,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
    source_namespace: str,
    data_classification: str,
    currency: str,
    call_idx: int,
    start_date: date | None,
    end_date: date | None,
    eff_loc_public_id: str | None,
    category: str | None = None,
) -> AssistantToolCallAudit:
    tool_id = "query_live_sales_and_products_snapshot"
    tool_label = "Tra cứu bán hàng & xếp hạng mặt hàng trực tiếp"
    today_vn = vietnam_today()
    s_day = start_date or end_date or today_vn
    e_day = end_date or start_date or today_vn
    if s_day > e_day:
        s_day, e_day = e_day, s_day
    period_label = _fmt_period(s_day, e_day)
    can_cost = user_can_view_cost(current_user)
    before_facts = len(bundle.ledger.facts)

    with session_scope(settings) as session:
        allowed_loc_ids, locs_by_id, scope_label = _resolve_allowed_loc_db_ids(
            session,
            source_namespace=source_namespace,
            scope=scope,
            eff_loc_public_id=eff_loc_public_id,
        )

        sales_where: list[Any] = [
            SalesOrder.source_namespace == source_namespace,
            SalesOrder.currency == currency,
            SalesOrder.data_classification == data_classification,
            SalesOrder.order_date >= s_day,
            SalesOrder.order_date <= e_day,
        ]
        if data_classification == "REAL_DATA":
            sales_where.append(SalesOrder.channel != _SANDBOX_CHANNEL)
        if allowed_loc_ids is not None:
            sales_where.append(SalesOrder.location_id.in_(allowed_loc_ids))
        if category:
            sales_where.append(func.lower(SalesOrderItem.category) == category.strip().lower())

        sale_rows = session.execute(
            select(
                SalesOrder.id.label("order_db_id"),
                SalesOrder.order_date,
                SalesOrder.location_id,
                SalesOrder.channel,
                SalesOrderItem.product_id,
                SalesOrderItem.product_name,
                SalesOrderItem.category,
                SalesOrderItem.quantity,
                SalesOrderItem.line_revenue,
                SalesOrderItem.line_cogs,
            )
            .join(SalesOrderItem, SalesOrderItem.order_id == SalesOrder.id)
            .where(*sales_where)
        ).all()

        # Load posted returns in the same window so net revenue & units match Dashboard/Analytics 100%
        ret_where: list[Any] = [
            SalesCustomerReturn.source_namespace == source_namespace,
            SalesCustomerReturn.status == "POSTED",
            SalesCustomerReturn.return_date >= s_day,
            SalesCustomerReturn.return_date <= e_day,
        ]
        if allowed_loc_ids is not None:
            ret_where.append(SalesCustomerReturn.location_id.in_(allowed_loc_ids))
        if category:
            ret_where.append(
                func.lower(SalesCustomerReturnLine.category_name_snapshot) == category.strip().lower()
            )

        sale_link_expr = func.coalesce(
            OperationalSaleOrder.linked_sales_order_id,
            CommerceOrder.synced_sales_order_id,
        )
        ret_rows = session.execute(
            select(
                SalesCustomerReturn.id.label("return_id"),
                SalesCustomerReturn.location_id,
                SalesOrder.channel,
                SalesCustomerReturnLine.external_product_id_snapshot.label("product_id"),
                SalesCustomerReturnLine.product_name_snapshot.label("product_name"),
                SalesCustomerReturnLine.category_name_snapshot.label("category"),
                SalesCustomerReturnLine.return_base_qty,
                SalesCustomerReturnLine.reversed_net_revenue_amount,
                SalesCustomerReturnLine.item_condition,
                SalesCustomerReturnLine.restocked_cogs_reversed_amount,
            )
            .join(SalesCustomerReturnLine, SalesCustomerReturnLine.customer_return_id == SalesCustomerReturn.id)
            .outerjoin(OperationalSaleOrder, OperationalSaleOrder.id == SalesCustomerReturn.operational_sale_id)
            .outerjoin(CommerceOrder, CommerceOrder.id == SalesCustomerReturn.commerce_order_id)
            .outerjoin(SalesOrder, SalesOrder.id == sale_link_expr)
            .where(*ret_where)
        ).all()

        # Optional yesterday comparison when asking specifically about today
        yesterday_rev: int | None = None
        yesterday_orders: int | None = None
        if s_day == today_vn and e_day == today_vn:
            y_day = today_vn - timedelta(days=1)
            y_where: list[Any] = [
                SalesOrder.source_namespace == source_namespace,
                SalesOrder.currency == currency,
                SalesOrder.data_classification == data_classification,
                SalesOrder.order_date == y_day,
            ]
            if data_classification == "REAL_DATA":
                y_where.append(SalesOrder.channel != _SANDBOX_CHANNEL)
            if allowed_loc_ids is not None:
                y_where.append(SalesOrder.location_id.in_(allowed_loc_ids))
            y_row = session.execute(
                select(
                    func.coalesce(func.sum(SalesOrderItem.line_revenue), 0),
                    func.count(func.distinct(SalesOrder.id)),
                )
                .join(SalesOrderItem, SalesOrderItem.order_id == SalesOrder.id)
                .where(*y_where)
            ).one()
            yesterday_rev = int(round(float(y_row[0] or 0)))
            yesterday_orders = int(y_row[1] or 0)

    if not sale_rows and not ret_rows:
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id=tool_id,
            tool_label_vi=tool_label,
            status="EMPTY_DATA",
            arguments_summary_vi=f"{period_label} · {scope_label}",
            facts_emitted_count=0,
            note_vi="Chưa có giao dịch bán hàng nào phát sinh trong khoảng ngày và phạm vi đang hỏi.",
        )

    bundle.data_classification = data_classification
    bundle.is_demo = data_classification != "REAL_DATA"
    if bundle.pinned_snapshot_id is None:
        bundle.pinned_snapshot_id = f"live_sales_{e_day.isoformat()}"

    order_ids: set[int] = set()
    total_rev = 0
    total_units = 0
    total_cogs = 0
    has_any_cogs = False

    prod_agg: dict[str, dict[str, Any]] = {}
    cat_agg: dict[str, dict[str, Any]] = defaultdict(lambda: {"revenue": 0, "units": 0, "orders": set()})
    branch_agg: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"revenue": 0, "units": 0, "orders": set(), "cogs": 0, "has_cogs": False}
    )
    channel_agg: dict[str, dict[str, Any]] = defaultdict(lambda: {"revenue": 0, "units": 0, "orders": set()})

    for r in sale_rows:
        oid = int(r.order_db_id)
        qty = int(r.quantity or 0)
        rev = int(round(float(r.line_revenue or 0)))
        cogs_val = int(round(float(r.line_cogs))) if r.line_cogs is not None else None
        pid = str(r.product_id or "")
        pname = sanitize_context_label(str(r.product_name or pid))
        cname = sanitize_context_label(str(r.category or "Khác"))
        loc_obj = locs_by_id.get(int(r.location_id)) if r.location_id is not None else None
        bname = sanitize_context_label(loc_obj.location_name) if loc_obj else "Chưa phân cơ sở"
        ch_lbl = _channel_label_vi(r.channel)

        order_ids.add(oid)
        total_rev += rev
        total_units += qty
        if cogs_val is not None:
            total_cogs += cogs_val
            has_any_cogs = True

        p_entry = prod_agg.setdefault(
            pid,
            {
                "product_id": pid,
                "product_name": pname,
                "category": cname,
                "revenue": 0,
                "units": 0,
                "orders": set(),
                "cogs": 0,
                "has_cogs": False,
            },
        )
        p_entry["revenue"] += rev
        p_entry["units"] += qty
        p_entry["orders"].add(oid)
        if cogs_val is not None:
            p_entry["cogs"] += cogs_val
            p_entry["has_cogs"] = True

        cat_agg[cname]["revenue"] += rev
        cat_agg[cname]["units"] += qty
        cat_agg[cname]["orders"].add(oid)

        branch_agg[bname]["revenue"] += rev
        branch_agg[bname]["units"] += qty
        branch_agg[bname]["orders"].add(oid)
        if cogs_val is not None:
            branch_agg[bname]["cogs"] += cogs_val
            branch_agg[bname]["has_cogs"] = True

        channel_agg[ch_lbl]["revenue"] += rev
        channel_agg[ch_lbl]["units"] += qty
        channel_agg[ch_lbl]["orders"].add(oid)

    return_ids: set[int] = set()
    total_returned_rev = 0
    for rr in ret_rows:
        return_ids.add(int(rr.return_id))
        r_rev = int(round(float(rr.reversed_net_revenue_amount or 0)))
        r_qty = int(rr.return_base_qty or 0)
        r_cogs = (
            int(round(float(rr.restocked_cogs_reversed_amount or 0)))
            if rr.item_condition == "RESTOCKABLE" and rr.restocked_cogs_reversed_amount is not None
            else 0
        )
        total_returned_rev += r_rev
        total_rev -= r_rev
        total_units -= r_qty
        if has_any_cogs:
            total_cogs = max(0, total_cogs - r_cogs)

        pid = str(rr.product_id or "")
        if pid in prod_agg:
            prod_agg[pid]["revenue"] = max(0, prod_agg[pid]["revenue"] - r_rev)
            prod_agg[pid]["units"] = max(0, prod_agg[pid]["units"] - r_qty)
        cname = sanitize_context_label(str(rr.category or "Khác"))
        if cname in cat_agg:
            cat_agg[cname]["revenue"] = max(0, cat_agg[cname]["revenue"] - r_rev)
            cat_agg[cname]["units"] = max(0, cat_agg[cname]["units"] - r_qty)
        loc_obj = locs_by_id.get(int(rr.location_id)) if rr.location_id is not None else None
        bname = sanitize_context_label(loc_obj.location_name) if loc_obj else "Chưa phân cơ sở"
        if bname in branch_agg:
            branch_agg[bname]["revenue"] = max(0, branch_agg[bname]["revenue"] - r_rev)
            branch_agg[bname]["units"] = max(0, branch_agg[bname]["units"] - r_qty)
        ch_lbl = _channel_label_vi(rr.channel)
        if ch_lbl in channel_agg:
            channel_agg[ch_lbl]["revenue"] = max(0, channel_agg[ch_lbl]["revenue"] - r_rev)
            channel_agg[ch_lbl]["units"] = max(0, channel_agg[ch_lbl]["units"] - r_qty)

    orders_count = len(order_ids)
    aov = int(round(total_rev / orders_count)) if orders_count > 0 else 0
    deep_link = (
        f"/dashboard?preset=today"
        if s_day == today_vn and e_day == today_vn
        else f"/analytics?start_date={s_day.isoformat()}&end_date={e_day.isoformat()}"
    )
    if eff_loc_public_id:
        deep_link += f"&location_id={eff_loc_public_id}"

    c_rev = _add_fact(
        bundle,
        fact_id="live_sales:net_revenue",
        source_tool=tool_id,
        source_tool_label_vi=tool_label,
        label_vi=f"Doanh thu thuần ({period_label})",
        value=total_rev,
        formatted_value=_fmt_vnd(total_rev, currency),
        kind="currency",
        period_label=period_label,
        scope_label_vi=scope_label,
        deep_link_href=deep_link,
    )
    _add_fact(
        bundle,
        fact_id="live_sales:orders",
        source_tool=tool_id,
        source_tool_label_vi=tool_label,
        label_vi=f"Số đơn hàng hoàn tất ({period_label})",
        value=orders_count,
        formatted_value=_fmt_int(orders_count, "đơn"),
        kind="count",
        period_label=period_label,
        scope_label_vi=scope_label,
        deep_link_href=deep_link,
    )
    _add_support(bundle, fact_id="live_sales:units", cite_id=c_rev, label_vi="Tổng sản lượng bán", value=total_units, kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_sales:aov", cite_id=c_rev, label_vi="Giá trị đơn bình quân", value=aov, kind="currency", source_tool=tool_id)
    _add_support(bundle, fact_id="live_sales:returns_count", cite_id=c_rev, label_vi="Số phiếu hoàn trả", value=len(return_ids), kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_sales:returned_rev", cite_id=c_rev, label_vi="Tiền hoàn trả", value=total_returned_rev, kind="currency", source_tool=tool_id)

    summary_dict: dict[str, Any] = {
        "cite_id": c_rev,
        "doanh_thu_thuan": _fmt_vnd(total_rev, currency),
        "doanh_thu_thuan_vnd": total_rev,
        "so_don_hang": orders_count,
        "tong_so_luong_ban": total_units,
        "gia_tri_don_binh_quan": _fmt_vnd(aov, currency),
        "so_phieu_hoan_tra": len(return_ids),
        "tien_hoan_tra": _fmt_vnd(total_returned_rev, currency),
    }
    if can_cost and has_any_cogs:
        gp = total_rev - total_cogs
        gm_pct = round((gp / total_rev) * 100.0, 1) if total_rev > 0 else 0.0
        _add_support(bundle, fact_id="live_sales:gross_profit", cite_id=c_rev, label_vi="Lãi gộp", value=gp, kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id="live_sales:gross_margin_pct", cite_id=c_rev, label_vi="Biên lãi gộp", value=gm_pct, kind="percent", source_tool=tool_id)
        summary_dict["lai_gop"] = _fmt_vnd(gp, currency)
        summary_dict["bien_lai_gop_pct"] = _fmt_pct(gm_pct)
    if yesterday_rev is not None:
        _add_support(bundle, fact_id="live_sales:yesterday_rev", cite_id=c_rev, label_vi="Doanh thu hôm qua", value=yesterday_rev, kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id="live_sales:yesterday_orders", cite_id=c_rev, label_vi="Số đơn hôm qua", value=yesterday_orders or 0, kind="count", source_tool=tool_id)
        summary_dict["doanh_thu_hom_qua"] = _fmt_vnd(yesterday_rev, currency)
        summary_dict["so_don_hom_qua"] = yesterday_orders or 0
        if yesterday_rev > 0:
            diff_pct = round(((total_rev - yesterday_rev) / yesterday_rev) * 100.0, 1)
            _add_support(bundle, fact_id="live_sales:diff_yesterday_pct", cite_id=c_rev, label_vi="Thay đổi so với hôm qua", value=diff_pct, kind="percent", source_tool=tool_id)
            summary_dict["so_voi_hom_qua_pct"] = _fmt_pct(diff_pct)

    # Top 10 by revenue
    active_prods = [p for p in prod_agg.values() if p["revenue"] > 0 or p["units"] > 0]
    by_rev = sorted(active_prods, key=lambda x: (-x["revenue"], -x["units"], x["product_name"]))
    by_qty = sorted(active_prods, key=lambda x: (-x["units"], -x["revenue"], x["product_name"]))
    slowest = sorted(active_prods, key=lambda x: (x["units"], x["revenue"], x["product_name"]))[:5]

    top_rev_out: list[dict[str, Any]] = []
    for idx, p in enumerate(by_rev[:10], start=1):
        share = round((p["revenue"] / total_rev) * 100.0, 1) if total_rev > 0 else 0.0
        cid = _add_fact(
            bundle,
            fact_id=f"live_sales:top_rev:{idx}",
            source_tool=tool_id,
            source_tool_label_vi="Mặt hàng doanh thu cao nhất",
            label_vi=p["product_name"],
            value=p["revenue"],
            formatted_value=f"{_fmt_vnd(p['revenue'], currency)} ({_fmt_int(p['units'], 'đơn vị')})",
            kind="currency",
            period_label=period_label,
            scope_label_vi=scope_label,
            deep_link_href=deep_link,
        )
        bundle.ledger.add_entity_label(p["product_name"])
        bundle.ledger.add_entity_label(p["category"])
        _add_support(bundle, fact_id=f"live_sales:top_rev:{idx}:units", cite_id=cid, label_vi=f"Sản lượng {p['product_name']}", value=p["units"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:top_rev:{idx}:orders", cite_id=cid, label_vi=f"Số đơn {p['product_name']}", value=len(p["orders"]), kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:top_rev:{idx}:share", cite_id=cid, label_vi=f"Tỷ trọng {p['product_name']}", value=share, kind="percent", source_tool=tool_id)
        row_out: dict[str, Any] = {
            "hang": idx,
            "ten_mat_hang": p["product_name"],
            "danh_muc": p["category"],
            "doanh_thu": _fmt_vnd(p["revenue"], currency),
            "so_luong_ban": p["units"],
            "so_don": len(p["orders"]),
            "ty_trong_pct": _fmt_pct(share),
        }
        if can_cost and p["has_cogs"]:
            p_gp = p["revenue"] - p["cogs"]
            _add_support(bundle, fact_id=f"live_sales:top_rev:{idx}:gp", cite_id=cid, label_vi=f"Lãi gộp {p['product_name']}", value=p_gp, kind="currency", source_tool=tool_id)
            row_out["lai_gop"] = _fmt_vnd(p_gp, currency)
        top_rev_out.append(row_out)

    top_qty_out: list[dict[str, Any]] = []
    for idx, p in enumerate(by_qty[:10], start=1):
        bundle.ledger.add_entity_label(p["product_name"])
        _add_support(bundle, fact_id=f"live_sales:top_qty:{idx}:units", cite_id=c_rev, label_vi=f"Sản lượng {p['product_name']}", value=p["units"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:top_qty:{idx}:rev", cite_id=c_rev, label_vi=f"Doanh thu {p['product_name']}", value=p["revenue"], kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:top_qty:{idx}:orders", cite_id=c_rev, label_vi=f"Số đơn {p['product_name']}", value=len(p["orders"]), kind="count", source_tool=tool_id)
        top_qty_out.append(
            {
                "hang": idx,
                "ten_mat_hang": p["product_name"],
                "danh_muc": p["category"],
                "so_luong_ban": p["units"],
                "doanh_thu": _fmt_vnd(p["revenue"], currency),
                "so_don": len(p["orders"]),
            }
        )

    slowest_out: list[dict[str, Any]] = []
    for idx, p in enumerate(slowest, start=1):
        bundle.ledger.add_entity_label(p["product_name"])
        _add_support(bundle, fact_id=f"live_sales:slow:{idx}:units", cite_id=c_rev, label_vi=p["product_name"], value=p["units"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:slow:{idx}:rev", cite_id=c_rev, label_vi=p["product_name"], value=p["revenue"], kind="currency", source_tool=tool_id)
        slowest_out.append(
            {
                "ten_mat_hang": p["product_name"],
                "so_luong_ban": p["units"],
                "doanh_thu": _fmt_vnd(p["revenue"], currency),
            }
        )

    cats_out: list[dict[str, Any]] = []
    for idx, (cname, cdata) in enumerate(
        sorted(cat_agg.items(), key=lambda kv: (-kv[1]["revenue"], -kv[1]["units"]))[:8], start=1
    ):
        share = round((cdata["revenue"] / total_rev) * 100.0, 1) if total_rev > 0 else 0.0
        bundle.ledger.add_entity_label(cname)
        _add_support(bundle, fact_id=f"live_sales:cat:{idx}:rev", cite_id=c_rev, label_vi=cname, value=cdata["revenue"], kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:cat:{idx}:units", cite_id=c_rev, label_vi=cname, value=cdata["units"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:cat:{idx}:share", cite_id=c_rev, label_vi=cname, value=share, kind="percent", source_tool=tool_id)
        cats_out.append(
            {
                "danh_muc": cname,
                "doanh_thu": _fmt_vnd(cdata["revenue"], currency),
                "so_luong_ban": cdata["units"],
                "ty_trong_pct": _fmt_pct(share),
            }
        )

    branches_out: list[dict[str, Any]] = []
    for idx, (bname, bdata) in enumerate(
        sorted(branch_agg.items(), key=lambda kv: (-kv[1]["revenue"], kv[0]))[:10], start=1
    ):
        share = round((bdata["revenue"] / total_rev) * 100.0, 1) if total_rev > 0 else 0.0
        bundle.ledger.add_entity_label(bname)
        _add_support(bundle, fact_id=f"live_sales:br:{idx}:rev", cite_id=c_rev, label_vi=bname, value=bdata["revenue"], kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:br:{idx}:orders", cite_id=c_rev, label_vi=bname, value=len(bdata["orders"]), kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:br:{idx}:units", cite_id=c_rev, label_vi=bname, value=bdata["units"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:br:{idx}:share", cite_id=c_rev, label_vi=bname, value=share, kind="percent", source_tool=tool_id)
        b_row: dict[str, Any] = {
            "co_so": bname,
            "doanh_thu": _fmt_vnd(bdata["revenue"], currency),
            "so_don": len(bdata["orders"]),
            "so_luong_ban": bdata["units"],
            "ty_trong_pct": _fmt_pct(share),
        }
        if can_cost and bdata["has_cogs"]:
            b_gp = bdata["revenue"] - bdata["cogs"]
            _add_support(bundle, fact_id=f"live_sales:br:{idx}:gp", cite_id=c_rev, label_vi=bname, value=b_gp, kind="currency", source_tool=tool_id)
            b_row["lai_gop"] = _fmt_vnd(b_gp, currency)
        branches_out.append(b_row)

    channels_out: list[dict[str, Any]] = []
    for idx, (ch_lbl, ch_data) in enumerate(
        sorted(channel_agg.items(), key=lambda kv: (-kv[1]["revenue"], kv[0])), start=1
    ):
        share = round((ch_data["revenue"] / total_rev) * 100.0, 1) if total_rev > 0 else 0.0
        _add_support(bundle, fact_id=f"live_sales:ch:{idx}:rev", cite_id=c_rev, label_vi=ch_lbl, value=ch_data["revenue"], kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:ch:{idx}:orders", cite_id=c_rev, label_vi=ch_lbl, value=len(ch_data["orders"]), kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_sales:ch:{idx}:share", cite_id=c_rev, label_vi=ch_lbl, value=share, kind="percent", source_tool=tool_id)
        channels_out.append(
            {
                "kenh_ban": ch_lbl,
                "doanh_thu": _fmt_vnd(ch_data["revenue"], currency),
                "so_don": len(ch_data["orders"]),
                "ty_trong_pct": _fmt_pct(share),
            }
        )

    bundle.facts_payloads.append(
        {
            "tool": tool_id,
            "ky_so_lieu": period_label,
            "pham_vi": scope_label,
            "tong_quan": summary_dict,
            "ban_chay_nhat_theo_doanh_thu": top_rev_out,
            "ban_nhieu_nhat_theo_so_luong": top_qty_out,
            "ban_it_nhat_trong_ky": slowest_out,
            "co_cau_danh_muc": cats_out,
            "theo_co_so": branches_out,
            "theo_kenh_ban": channels_out,
        }
    )
    return AssistantToolCallAudit(
        call_index=call_idx,
        tool_id=tool_id,
        tool_label_vi=tool_label,
        status="SUCCEEDED",
        arguments_summary_vi=f"{period_label} · {scope_label} ({len(active_prods)} mặt hàng có phát sinh)",
        snapshot_id=bundle.pinned_snapshot_id,
        facts_emitted_count=len(bundle.ledger.facts) - before_facts,
    )


# ---------------------------------------------------------------------------
# 2. LIVE INVENTORY, SPECIFIC PRODUCT LOOKUP & EXPIRING LOTS
# ---------------------------------------------------------------------------
def run_live_inventory_and_product_lookup(
    bundle: Any,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
    source_namespace: str,
    call_idx: int,
    eff_loc_public_id: str | None,
    search_query: str | None = None,
) -> AssistantToolCallAudit:
    tool_id = "query_live_inventory_and_product_lookup"
    tool_label = "Tra cứu tồn kho thực tế, sản phẩm & lô hàng sắp hết hạn"
    today_vn = vietnam_today()
    can_cost = user_can_view_cost(current_user)
    before_facts = len(bundle.ledger.facts)
    tokens = _extract_product_search_tokens(search_query)

    with session_scope(settings) as session:
        allowed_loc_ids, locs_by_id, scope_label = _resolve_allowed_loc_db_ids(
            session,
            source_namespace=source_namespace,
            scope=scope,
            eff_loc_public_id=eff_loc_public_id,
        )

        # Load active products + categories
        prod_rows = session.execute(
            select(
                Product.id,
                Product.product_code,
                Product.product_name,
                Product.brand_name,
                Product.unit,
                Product.selling_price,
                Product.cost_price,
                Product.reorder_point,
                Product.search_text_normalized,
                ProductCategory.name.label("category_name"),
            )
            .join(ProductCategory, ProductCategory.id == Product.category_id)
            .where(
                Product.source_namespace == source_namespace,
                Product.status == "ACTIVE",
            )
        ).all()
        prod_by_id = {int(r.id): r for r in prod_rows}

        bal_where: list[Any] = [StockBalance.source_namespace == source_namespace]
        if allowed_loc_ids is not None:
            bal_where.append(StockBalance.location_id.in_(allowed_loc_ids))
        bal_rows = session.execute(
            select(
                StockBalance.location_id,
                StockBalance.product_id,
                StockBalance.on_hand_quantity,
                StockBalance.reserved_quantity,
                StockBalance.reorder_level,
                StockBalance.verified_cost_pool_amount,
                StockBalance.latest_verified_unit_cost,
            ).where(*bal_where)
        ).all()

        # Near-expiry & expired lots (within 30 days)
        lot_where: list[Any] = [
            InventoryLot.source_namespace == source_namespace,
            InventoryLot.remaining_quantity > 0,
            InventoryLot.expiry_date.is_not(None),
            InventoryLot.expiry_date <= today_vn + timedelta(days=30),
        ]
        if allowed_loc_ids is not None:
            lot_where.append(InventoryLot.location_id.in_(allowed_loc_ids))
        lot_rows = session.execute(
            select(
                InventoryLot.location_id,
                InventoryLot.product_id,
                InventoryLot.remaining_quantity,
                InventoryLot.expiry_date,
                InventoryLot.status,
            )
            .where(*lot_where)
            .order_by(InventoryLot.expiry_date.asc(), InventoryLot.remaining_quantity.desc())
            .limit(120)
        ).all()

    if not prod_rows and not bal_rows:
        return AssistantToolCallAudit(
            call_index=call_idx,
            tool_id=tool_id,
            tool_label_vi=tool_label,
            status="EMPTY_DATA",
            arguments_summary_vi=f"Tồn kho hiện tại · {scope_label}",
            facts_emitted_count=0,
            note_vi="Chưa có dữ liệu tồn kho trong phạm vi được phân quyền.",
        )

    if bundle.pinned_snapshot_id is None:
        bundle.pinned_snapshot_id = f"live_inv_{today_vn.isoformat()}"

    total_on_hand = 0
    total_reserved = 0
    total_sellable = 0
    total_verified_value = Decimal("0")
    oos_items: list[dict[str, Any]] = []
    low_items: list[dict[str, Any]] = []
    loc_summary: dict[int, dict[str, int]] = defaultdict(
        lambda: {"skus": 0, "on_hand": 0, "sellable": 0, "oos": 0, "low": 0}
    )
    bal_by_prod: dict[int, list[dict[str, Any]]] = defaultdict(list)

    for b in bal_rows:
        pid = int(b.product_id)
        lid = int(b.location_id)
        if pid not in prod_by_id or lid not in locs_by_id:
            continue
        p = prod_by_id[pid]
        loc_obj = locs_by_id[lid]
        on_hand = int(b.on_hand_quantity or 0)
        reserved = int(b.reserved_quantity or 0)
        sellable = max(0, on_hand - reserved)
        reorder_lvl = int(b.reorder_level) if b.reorder_level is not None else int(p.reorder_point or 10)
        total_on_hand += on_hand
        total_reserved += reserved
        total_sellable += sellable
        if b.verified_cost_pool_amount is not None:
            total_verified_value += Decimal(str(b.verified_cost_pool_amount))

        ls = loc_summary[lid]
        ls["skus"] += 1
        ls["on_hand"] += on_hand
        ls["sellable"] += sellable
        if sellable == 0:
            ls["oos"] += 1
            if loc_obj.location_type == "STORE":
                oos_items.append(
                    {
                        "ten_mat_hang": sanitize_context_label(p.product_name),
                        "co_so": sanitize_context_label(loc_obj.location_name),
                        "ton_kha_dung": 0,
                        "muc_dat_lai": reorder_lvl,
                    }
                )
        elif sellable <= max(reorder_lvl, 5):
            ls["low"] += 1
            if loc_obj.location_type == "STORE":
                low_items.append(
                    {
                        "ten_mat_hang": sanitize_context_label(p.product_name),
                        "co_so": sanitize_context_label(loc_obj.location_name),
                        "ton_kha_dung": sellable,
                        "muc_dat_lai": reorder_lvl,
                    }
                )

        bal_by_prod[pid].append(
            {
                "co_so": sanitize_context_label(loc_obj.location_name),
                "ton_thuc_te": on_hand,
                "kha_dung": sellable,
                "gia_von_gan_nhat": float(b.latest_verified_unit_cost) if b.latest_verified_unit_cost is not None else None,
            }
        )

    # Smart product lookup matching tokens in the user's question
    matched_products_out: list[dict[str, Any]] = []
    if tokens:
        scored_prods: list[tuple[int, Any]] = []
        for p in prod_rows:
            hay = fold(
                f"{p.product_name} {p.category_name} {p.brand_name or ''} {p.product_code or ''} {p.search_text_normalized or ''}"
            )
            hits = sum(1 for tok in tokens if tok in hay)
            if hits > 0:
                name_fold = fold(p.product_name)
                name_hits = sum(1 for tok in tokens if tok in name_fold)
                scored_prods.append((hits * 10 + name_hits * 5, p))
        scored_prods.sort(key=lambda x: (-x[0], x[1].product_name))
        for _sc, p in scored_prods[:8]:
            pid = int(p.id)
            p_bals = bal_by_prod.get(pid, [])
            p_on_hand = sum(x["ton_thuc_te"] for x in p_bals)
            p_sell = sum(x["kha_dung"] for x in p_bals)
            pname = sanitize_context_label(p.product_name)
            cname = sanitize_context_label(p.category_name)
            sell_price = int(round(float(p.selling_price))) if p.selling_price is not None else None
            entry: dict[str, Any] = {
                "ten_mat_hang": pname,
                "danh_muc": cname,
                "don_vi": p.unit or "đơn vị",
                "gia_ban": _fmt_vnd(sell_price) if sell_price is not None else "Chưa niêm yết",
                "tong_ton_thuc_te": p_on_hand,
                "tong_kha_dung": p_sell,
                "theo_co_so": [
                    {"co_so": x["co_so"], "ton": x["ton_thuc_te"], "kha_dung": x["kha_dung"]}
                    for x in sorted(p_bals, key=lambda item: -item["kha_dung"])[:6]
                ],
            }
            if can_cost:
                unit_c = next((x["gia_von_gan_nhat"] for x in p_bals if x["gia_von_gan_nhat"] is not None), None)
                if unit_c is None and p.cost_price is not None:
                    unit_c = float(p.cost_price)
                if unit_c is not None:
                    entry["gia_von_tham_khao"] = _fmt_vnd(unit_c)
            matched_products_out.append(entry)

    # Process near-expiry & expired lots
    expired_count = 0
    expired_units = 0
    near_expiry_out: list[dict[str, Any]] = []
    for lr in lot_rows:
        pid = int(lr.product_id)
        lid = int(lr.location_id)
        if pid not in prod_by_id or lid not in locs_by_id or lr.expiry_date is None:
            continue
        rem_q = int(lr.remaining_quantity or 0)
        days_left = (lr.expiry_date - today_vn).days
        if days_left < 0 or lr.status == "EXPIRED_BLOCKED":
            expired_count += 1
            expired_units += rem_q
        elif len(near_expiry_out) < 8:
            near_expiry_out.append(
                {
                    "ten_mat_hang": sanitize_context_label(prod_by_id[pid].product_name),
                    "co_so": sanitize_context_label(locs_by_id[lid].location_name),
                    "so_luong_lo": rem_q,
                    "han_su_dung": lr.expiry_date.strftime("%d/%m/%Y"),
                    "con_ngay": days_left,
                }
            )

    period_lbl = f"Hiện tại ({today_vn.strftime('%d/%m/%Y')})"
    deep_link = "/products" + (f"?location_id={eff_loc_public_id}" if eff_loc_public_id else "")
    c_main = _add_fact(
        bundle,
        fact_id="live_inv:total_sellable",
        source_tool=tool_id,
        source_tool_label_vi=tool_label,
        label_vi="Tổng tồn kho khả dụng bán",
        value=total_sellable,
        formatted_value=_fmt_int(total_sellable, "đơn vị"),
        kind="count",
        period_label=period_lbl,
        scope_label_vi=scope_label,
        deep_link_href=deep_link,
    )
    _add_support(bundle, fact_id="live_inv:active_prods", cite_id=c_main, label_vi="Số mặt hàng đang bán", value=len(prod_rows), kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_inv:on_hand", cite_id=c_main, label_vi="Tổng tồn thực tế", value=total_on_hand, kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_inv:reserved", cite_id=c_main, label_vi="Đang giữ cho đơn hàng", value=total_reserved, kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_inv:oos_count", cite_id=c_main, label_vi="Lượt hết hàng tại cơ sở", value=len(oos_items), kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_inv:low_count", cite_id=c_main, label_vi="Lượt sắp hết hàng tại cơ sở", value=len(low_items), kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_inv:expired_lots", cite_id=c_main, label_vi="Số lô hết hạn", value=expired_count, kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_inv:expired_units", cite_id=c_main, label_vi="Số đơn vị hết hạn", value=expired_units, kind="count", source_tool=tool_id)

    summary_dict: dict[str, Any] = {
        "so_mat_hang_kinh_doanh": len(prod_rows),
        "tong_ton_thuc_te": total_on_hand,
        "dang_giu_don": total_reserved,
        "tong_kha_dung_ban": total_sellable,
        "so_luot_het_hang_tai_co_so": len(oos_items),
        "so_luot_sap_het_hang_tai_co_so": len(low_items),
        "so_lo_da_het_han": expired_count,
        "so_don_vi_het_han": expired_units,
    }
    if can_cost:
        val_int = int(round(float(total_verified_value)))
        _add_support(bundle, fact_id="live_inv:verified_val", cite_id=c_main, label_vi="Giá trị tồn kho đã xác thực giá vốn", value=val_int, kind="currency", source_tool=tool_id)
        summary_dict["gia_tri_ton_kho_xac_thuc"] = _fmt_vnd(val_int)

    per_loc_out: list[dict[str, Any]] = []
    for lid, ls in sorted(loc_summary.items(), key=lambda kv: -kv[1]["on_hand"])[:10]:
        lname = sanitize_context_label(locs_by_id[lid].location_name)
        bundle.ledger.add_entity_label(lname)
        _add_support(bundle, fact_id=f"live_inv:loc:{lid}:on_hand", cite_id=c_main, label_vi=lname, value=ls["on_hand"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_inv:loc:{lid}:sellable", cite_id=c_main, label_vi=lname, value=ls["sellable"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_inv:loc:{lid}:oos", cite_id=c_main, label_vi=lname, value=ls["oos"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_inv:loc:{lid}:low", cite_id=c_main, label_vi=lname, value=ls["low"], kind="count", source_tool=tool_id)
        per_loc_out.append(
            {
                "co_so": lname,
                "so_mat_hang": ls["skus"],
                "ton_thuc_te": ls["on_hand"],
                "kha_dung": ls["sellable"],
                "het_hang": ls["oos"],
                "sap_het": ls["low"],
            }
        )

    for idx, mp in enumerate(matched_products_out, start=1):
        bundle.ledger.add_entity_label(mp["ten_mat_hang"])
        bundle.ledger.add_entity_label(mp["danh_muc"])
        _add_support(bundle, fact_id=f"live_inv:match:{idx}:on_hand", cite_id=c_main, label_vi=mp["ten_mat_hang"], value=mp["tong_ton_thuc_te"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_inv:match:{idx}:sell", cite_id=c_main, label_vi=mp["ten_mat_hang"], value=mp["tong_kha_dung"], kind="count", source_tool=tool_id)
        if mp["gia_ban"] != "Chưa niêm yết":
            raw_p = int(re.sub(r"[^\d]", "", mp["gia_ban"]) or "0")
            _add_support(bundle, fact_id=f"live_inv:match:{idx}:price", cite_id=c_main, label_vi=mp["ten_mat_hang"], value=raw_p, kind="currency", source_tool=tool_id)
        if "gia_von_tham_khao" in mp:
            raw_c = int(re.sub(r"[^\d]", "", mp["gia_von_tham_khao"]) or "0")
            _add_support(bundle, fact_id=f"live_inv:match:{idx}:cost", cite_id=c_main, label_vi=mp["ten_mat_hang"], value=raw_c, kind="currency", source_tool=tool_id)
        for j, br in enumerate(mp["theo_co_so"], start=1):
            _add_support(bundle, fact_id=f"live_inv:match:{idx}:b{j}:ton", cite_id=c_main, label_vi=br["co_so"], value=br["ton"], kind="count", source_tool=tool_id)
            _add_support(bundle, fact_id=f"live_inv:match:{idx}:b{j}:kd", cite_id=c_main, label_vi=br["co_so"], value=br["kha_dung"], kind="count", source_tool=tool_id)

    oos_top = oos_items[:8]
    low_top = sorted(low_items, key=lambda x: x["ton_kha_dung"])[:8]
    for idx, item in enumerate(oos_top + low_top, start=1):
        bundle.ledger.add_entity_label(item["ten_mat_hang"])
        bundle.ledger.add_entity_label(item["co_so"])
        _add_support(bundle, fact_id=f"live_inv:alert:{idx}:kd", cite_id=c_main, label_vi=item["ten_mat_hang"], value=item["ton_kha_dung"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_inv:alert:{idx}:rop", cite_id=c_main, label_vi=item["ten_mat_hang"], value=item["muc_dat_lai"], kind="count", source_tool=tool_id)

    for idx, lot in enumerate(near_expiry_out, start=1):
        bundle.ledger.add_entity_label(lot["ten_mat_hang"])
        bundle.ledger.add_entity_label(lot["co_so"])
        _add_support(bundle, fact_id=f"live_inv:lot:{idx}:qty", cite_id=c_main, label_vi=lot["ten_mat_hang"], value=lot["so_luong_lo"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_inv:lot:{idx}:days", cite_id=c_main, label_vi=lot["ten_mat_hang"], value=lot["con_ngay"], kind="count", source_tool=tool_id)

    bundle.facts_payloads.append(
        {
            "tool": tool_id,
            "thoi_diem": period_lbl,
            "pham_vi": scope_label,
            "tong_quan_ton_kho": summary_dict,
            "ket_qua_tim_mat_hang_theo_cau_hoi": matched_products_out,
            "ton_kho_theo_co_so": per_loc_out,
            "mat_hang_het_hang_tai_co_so": oos_top,
            "mat_hang_sap_het_hang": low_top,
            "lo_hang_sap_het_han_30_ngay": near_expiry_out,
        }
    )
    return AssistantToolCallAudit(
        call_index=call_idx,
        tool_id=tool_id,
        tool_label_vi=tool_label,
        status="SUCCEEDED",
        arguments_summary_vi=f"{scope_label} · {len(prod_rows)} mặt hàng ({len(matched_products_out)} khớp từ khóa)",
        snapshot_id=bundle.pinned_snapshot_id,
        facts_emitted_count=len(bundle.ledger.facts) - before_facts,
    )


# ---------------------------------------------------------------------------
# 3. PURCHASING, OPERATING CASHFLOW & SUPPLIER PAYABLES
# ---------------------------------------------------------------------------
def run_purchasing_and_cashflow_overview(
    bundle: Any,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
    source_namespace: str,
    call_idx: int,
    start_date: date | None,
    end_date: date | None,
    eff_loc_public_id: str | None,
) -> AssistantToolCallAudit:
    tool_id = "query_purchasing_and_cashflow_overview"
    tool_label = "Tra cứu dòng tiền thu chi, nhập hàng & công nợ nhà cung cấp"
    today_vn = vietnam_today()
    s_day = start_date or (today_vn - timedelta(days=29))
    e_day = end_date or today_vn
    if s_day > e_day:
        s_day, e_day = e_day, s_day
    period_label = _fmt_period(s_day, e_day)
    before_facts = len(bundle.ledger.facts)

    with session_scope(settings) as session:
        allowed_loc_ids, locs_by_id, scope_label = _resolve_allowed_loc_db_ids(
            session,
            source_namespace=source_namespace,
            scope=scope,
            eff_loc_public_id=eff_loc_public_id,
        )
        preset = "today" if (s_day == today_vn and e_day == today_vn) else None
        cf = get_purchasing_cashflow_summary(
            session,
            settings=settings,
            current_user=current_user,
            start_date=None if preset else s_day,
            end_date=None if preset else e_day,
            preset=preset,
            location_id=eff_loc_public_id,
        )

        # Active suppliers
        sup_rows = list(
            session.scalars(
                select(Supplier).where(
                    Supplier.source_namespace == source_namespace,
                    Supplier.status == "ACTIVE",
                )
            )
        )
        sup_by_id = {int(s.id): s for s in sup_rows}

        # Purchase orders in scope
        po_where: list[Any] = [PurchaseOrder.source_namespace == source_namespace]
        if allowed_loc_ids is not None:
            po_where.append(PurchaseOrder.destination_location_id.in_(allowed_loc_ids))
        po_status_rows = session.execute(
            select(PurchaseOrder.status, func.count(PurchaseOrder.id), func.coalesce(func.sum(PurchaseOrder.total_ordered_amount), 0))
            .where(*po_where)
            .group_by(PurchaseOrder.status)
        ).all()

        # Posted receipts & remaining payables by supplier
        grn_where: list[Any] = [GoodsReceipt.source_namespace == source_namespace]
        if allowed_loc_ids is not None:
            grn_where.append(GoodsReceipt.destination_location_id.in_(allowed_loc_ids))
        grn_rows = list(session.scalars(select(GoodsReceipt).where(*grn_where)))

    start_utc, end_excl_utc = _vn_day_bounds_utc(s_day, e_day)
    sup_agg: dict[int, dict[str, Any]] = defaultdict(
        lambda: {"receipts": 0, "total_cost": Decimal("0"), "paid": Decimal("0"), "payable": Decimal("0")}
    )
    receipts_in_period = 0
    receipts_in_period_cost = Decimal("0")
    for grn in grn_rows:
        rem = compute_receipt_remaining_payable(grn)
        st = sup_agg[int(grn.supplier_id)]
        st["receipts"] += 1
        st["total_cost"] += Decimal(str(grn.total_actual_cost_amount or 0))
        st["paid"] += Decimal(str(grn.paid_amount_vnd or 0))
        st["payable"] += rem
        recv_at = grn.received_at
        if recv_at is not None:
            recv_utc = recv_at.replace(tzinfo=timezone.utc) if recv_at.tzinfo is None else recv_at.astimezone(timezone.utc)
            if start_utc <= recv_utc < end_excl_utc:
                receipts_in_period += 1
                receipts_in_period_cost += Decimal(str(grn.total_actual_cost_amount or 0))

    if bundle.pinned_snapshot_id is None:
        bundle.pinned_snapshot_id = f"live_cashflow_{e_day.isoformat()}"

    cash_in = int(round(float(Decimal(cf.sales_cash_in_vnd))))
    cash_out = int(round(float(Decimal(cf.purchase_cash_out_vnd))))
    net_cf = int(round(float(Decimal(cf.net_operating_cashflow_vnd))))
    unpaid_total = int(round(float(Decimal(cf.outstanding_payable_vnd))))
    purchase_goods_val = int(round(float(Decimal(cf.purchase_goods_value_vnd))))
    inv_capital_val = int(round(float(Decimal(cf.inventory_capital_value_vnd))))
    deep_link = "/purchasing" + (f"?location_id={eff_loc_public_id}" if eff_loc_public_id else "")

    c_net = _add_fact(
        bundle,
        fact_id="live_cf:net",
        source_tool=tool_id,
        source_tool_label_vi=tool_label,
        label_vi=f"Dòng tiền vận hành thuần ({period_label})",
        value=net_cf,
        formatted_value=_fmt_vnd(net_cf),
        kind="currency",
        period_label=period_label,
        scope_label_vi=scope_label,
        deep_link_href=deep_link,
    )
    _add_fact(
        bundle,
        fact_id="live_cf:cash_in",
        source_tool=tool_id,
        source_tool_label_vi=tool_label,
        label_vi=f"Tiền thu bán hàng ({period_label})",
        value=cash_in,
        formatted_value=_fmt_vnd(cash_in),
        kind="currency",
        period_label=period_label,
        scope_label_vi=scope_label,
        deep_link_href=deep_link,
    )
    _add_fact(
        bundle,
        fact_id="live_cf:cash_out",
        source_tool=tool_id,
        source_tool_label_vi=tool_label,
        label_vi=f"Tiền chi nhập hàng ({period_label})",
        value=cash_out,
        formatted_value=_fmt_vnd(cash_out),
        kind="currency",
        period_label=period_label,
        scope_label_vi=scope_label,
        deep_link_href=deep_link,
    )
    _add_support(bundle, fact_id="live_cf:unpaid_total", cite_id=c_net, label_vi="Công nợ phải trả nhà cung cấp", value=unpaid_total, kind="currency", source_tool=tool_id)
    _add_support(bundle, fact_id="live_cf:unpaid_count", cite_id=c_net, label_vi="Số phiếu nhập còn nợ", value=int(cf.unpaid_receipts_count), kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_cf:disb_count", cite_id=c_net, label_vi="Số phiếu chi trong kỳ", value=int(cf.disbursements_count), kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_cf:purch_val", cite_id=c_net, label_vi="Giá trị hàng nhập trong kỳ", value=purchase_goods_val, kind="currency", source_tool=tool_id)
    _add_support(bundle, fact_id="live_cf:inv_cap", cite_id=c_net, label_vi="Vốn tồn kho xác thực", value=inv_capital_val, kind="currency", source_tool=tool_id)
    _add_support(bundle, fact_id="live_cf:sup_count", cite_id=c_net, label_vi="Số nhà cung cấp đang hoạt động", value=len(sup_rows), kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_cf:grn_period_cnt", cite_id=c_net, label_vi="Phiếu nhập trong kỳ", value=receipts_in_period, kind="count", source_tool=tool_id)
    _add_support(bundle, fact_id="live_cf:grn_period_val", cite_id=c_net, label_vi="Giá trị nhập trong kỳ", value=int(round(float(receipts_in_period_cost))), kind="currency", source_tool=tool_id)

    by_loc_out: list[dict[str, Any]] = []
    for idx, lb in enumerate(cf.by_location[:10], start=1):
        lname = sanitize_context_label(lb.location_name)
        bundle.ledger.add_entity_label(lname)
        li_in = int(round(float(Decimal(lb.sales_cash_in_vnd))))
        li_out = int(round(float(Decimal(lb.purchase_cash_out_vnd))))
        li_net = int(round(float(Decimal(lb.net_operating_cashflow_vnd))))
        li_pay = int(round(float(Decimal(lb.outstanding_payable_vnd))))
        _add_support(bundle, fact_id=f"live_cf:loc:{idx}:in", cite_id=c_net, label_vi=lname, value=li_in, kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_cf:loc:{idx}:out", cite_id=c_net, label_vi=lname, value=li_out, kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_cf:loc:{idx}:net", cite_id=c_net, label_vi=lname, value=li_net, kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_cf:loc:{idx}:pay", cite_id=c_net, label_vi=lname, value=li_pay, kind="currency", source_tool=tool_id)
        by_loc_out.append(
            {
                "co_so": lname,
                "tien_thu": _fmt_vnd(li_in),
                "tien_chi_nhap_hang": _fmt_vnd(li_out),
                "dong_tien_thuan": _fmt_vnd(li_net),
                "cong_no_phai_tra": _fmt_vnd(li_pay),
            }
        )

    po_summary: dict[str, int] = {}
    for st_code, cnt, amt in po_status_rows:
        lbl = _PO_STATUS_VI.get(str(st_code), str(st_code))
        po_summary[lbl] = int(cnt or 0)
        _add_support(bundle, fact_id=f"live_cf:po:{st_code}:cnt", cite_id=c_net, label_vi=lbl, value=int(cnt or 0), kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_cf:po:{st_code}:amt", cite_id=c_net, label_vi=lbl, value=int(round(float(amt or 0))), kind="currency", source_tool=tool_id)

    top_sups_out: list[dict[str, Any]] = []
    for idx, (sid, sdata) in enumerate(
        sorted(sup_agg.items(), key=lambda kv: (-kv[1]["payable"], -kv[1]["total_cost"]))[:6], start=1
    ):
        sup_obj = sup_by_id.get(sid)
        sname = sanitize_context_label(sup_obj.supplier_name) if sup_obj else f"Nhà cung cấp #{sid}"
        bundle.ledger.add_entity_label(sname)
        tot_i = int(round(float(sdata["total_cost"])))
        paid_i = int(round(float(sdata["paid"])))
        pay_i = int(round(float(sdata["payable"])))
        lt_days = int(sup_obj.default_lead_time_days) if sup_obj else 0
        _add_support(bundle, fact_id=f"live_cf:sup:{idx}:tot", cite_id=c_net, label_vi=sname, value=tot_i, kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_cf:sup:{idx}:paid", cite_id=c_net, label_vi=sname, value=paid_i, kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_cf:sup:{idx}:pay", cite_id=c_net, label_vi=sname, value=pay_i, kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_cf:sup:{idx}:cnt", cite_id=c_net, label_vi=sname, value=sdata["receipts"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_cf:sup:{idx}:lt", cite_id=c_net, label_vi=sname, value=lt_days, kind="count", source_tool=tool_id)
        top_sups_out.append(
            {
                "nha_cung_cap": sname,
                "so_phieu_nhap": sdata["receipts"],
                "tong_gia_tri_nhap": _fmt_vnd(tot_i),
                "da_thanh_toan": _fmt_vnd(paid_i),
                "con_no_phai_tra": _fmt_vnd(pay_i),
                "thoi_gian_giao_mac_dinh_ngay": lt_days,
            }
        )

    bundle.facts_payloads.append(
        {
            "tool": tool_id,
            "ky_so_lieu": period_label,
            "pham_vi": scope_label,
            "dong_tien_van_hanh": {
                "tien_thu_ban_hang": _fmt_vnd(cash_in),
                "tien_chi_nhap_hang": _fmt_vnd(cash_out),
                "dong_tien_thuan": _fmt_vnd(net_cf),
                "so_phieu_chi_trong_ky": int(cf.disbursements_count),
                "gia_tri_hang_nhap_trong_ky": _fmt_vnd(purchase_goods_val),
                "von_ton_kho_xac_thuc": _fmt_vnd(inv_capital_val),
                "trang_thai_dong_tien": "Dương" if net_cf >= 0 else "Âm",
            },
            "cong_no_va_nhap_hang": {
                "so_nha_cung_cap_hoat_dong": len(sup_rows),
                "so_phieu_nhap_trong_ky": receipts_in_period,
                "gia_tri_nhap_trong_ky": _fmt_vnd(receipts_in_period_cost),
                "so_phieu_nhap_con_no": int(cf.unpaid_receipts_count),
                "tong_cong_no_phai_tra": _fmt_vnd(unpaid_total),
                "don_mua_hang_theo_trang_thai": po_summary,
            },
            "dong_tien_theo_co_so": by_loc_out,
            "nha_cung_cap_noi_bat": top_sups_out,
        }
    )
    return AssistantToolCallAudit(
        call_index=call_idx,
        tool_id=tool_id,
        tool_label_vi=tool_label,
        status="SUCCEEDED",
        arguments_summary_vi=f"{period_label} · {scope_label}",
        snapshot_id=bundle.pinned_snapshot_id,
        facts_emitted_count=len(bundle.ledger.facts) - before_facts,
    )


# ---------------------------------------------------------------------------
# 4. ONLINE STOREFRONT ORDERS, DELIVERY PIPELINE, REVIEWS, VOUCHERS & CSKH
# ---------------------------------------------------------------------------
def run_online_orders_reviews_and_cskh(
    bundle: Any,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
    source_namespace: str,
    call_idx: int,
    start_date: date | None,
    end_date: date | None,
    eff_loc_public_id: str | None,
) -> AssistantToolCallAudit:
    tool_id = "query_online_orders_reviews_and_cskh"
    tool_label = "Tra cứu đơn trực tuyến, giao hàng, đánh giá & CSKH"
    today_vn = vietnam_today()
    s_day = start_date or (today_vn - timedelta(days=29))
    e_day = end_date or today_vn
    if s_day > e_day:
        s_day, e_day = e_day, s_day
    period_label = _fmt_period(s_day, e_day)
    start_utc, end_excl_utc = _vn_day_bounds_utc(s_day, e_day)
    before_facts = len(bundle.ledger.facts)
    can_manage_all_cskh = bool(current_user.is_admin or "cskh:manage_all" in current_user.permissions)

    with session_scope(settings) as session:
        allowed_loc_ids, locs_by_id, scope_label = _resolve_allowed_loc_db_ids(
            session,
            source_namespace=source_namespace,
            scope=scope,
            eff_loc_public_id=eff_loc_public_id,
        )

        # 1. Online orders in period
        ord_period_where: list[Any] = [
            CommerceOrder.source_namespace == source_namespace,
            CommerceOrder.created_at >= start_utc,
            CommerceOrder.created_at < end_excl_utc,
        ]
        if allowed_loc_ids is not None:
            ord_period_where.append(CommerceOrder.fulfilling_location_id.in_(allowed_loc_ids))
        period_orders = session.execute(
            select(
                CommerceOrder.fulfilling_location_id,
                CommerceOrder.fulfillment_mode,
                CommerceOrder.order_status,
                CommerceOrder.payment_status,
                CommerceOrder.fulfillment_status,
                CommerceOrder.paid_amount_vnd,
                CommerceOrder.refunded_amount_vnd,
            ).where(*ord_period_where)
        ).all()

        # 2. Currently open online fulfillment pipeline (all dates!)
        open_where: list[Any] = [
            CommerceOrder.source_namespace == source_namespace,
            CommerceOrder.order_status.not_in(("COMPLETED", "CANCELLED", "EXPIRED", "OUT_OF_STOCK")),
        ]
        if allowed_loc_ids is not None:
            open_where.append(CommerceOrder.fulfilling_location_id.in_(allowed_loc_ids))
        open_orders = session.execute(
            select(
                CommerceOrder.fulfilling_location_id,
                CommerceOrder.order_status,
                CommerceOrder.fulfillment_status,
            ).where(*open_where)
        ).all()

        # 3. Open returns & pending refunds
        ret_where: list[Any] = [
            CommerceReturnRequest.source_namespace == source_namespace,
            CommerceReturnRequest.status.in_(("REQUESTED", "APPROVED_AWAITING_RETURN", "QC_COMPLETED")),
        ]
        if allowed_loc_ids is not None:
            ret_where.append(CommerceReturnRequest.location_id.in_(allowed_loc_ids))
        open_returns_count = int(
            session.scalar(select(func.count(CommerceReturnRequest.id)).where(*ret_where)) or 0
        )

        ref_where: list[Any] = [
            CommerceRefund.source_namespace == source_namespace,
            CommerceRefund.status.in_(
                ("APPROVED_PENDING_PROVIDER", "APPROVED_PENDING_MANUAL_PAYOUT", "PROVIDER_PROCESSING", "PROVIDER_UNKNOWN")
            ),
        ]
        if allowed_loc_ids is not None:
            ref_where.append(CommerceOrder.fulfilling_location_id.in_(allowed_loc_ids))
        pending_ref_row = session.execute(
            select(
                func.count(CommerceRefund.id),
                func.coalesce(func.sum(CommerceRefund.amount_vnd), 0),
            )
            .join(CommerceOrder, CommerceOrder.id == CommerceRefund.order_id)
            .where(*ref_where)
        ).one()
        pending_refunds_count = int(pending_ref_row[0] or 0)
        pending_refunds_vnd = int(round(float(pending_ref_row[1] or 0)))

        # 4. Post-delivery service reviews & product reviews (anonymized aggregates)
        srv_where: list[Any] = [CommerceOrderServiceReview.source_namespace == source_namespace]
        if allowed_loc_ids is not None:
            srv_where.append(CommerceOrderServiceReview.location_id.in_(allowed_loc_ids))
        srv_rows = session.execute(
            select(
                CommerceOrderServiceReview.overall_service_rating,
                CommerceOrderServiceReview.packaging_rating,
                CommerceOrderServiceReview.delivery_speed_rating,
                CommerceOrderServiceReview.store_reply_text,
            ).where(*srv_where)
        ).all()

        prev_where: list[Any] = [
            CommerceReview.source_namespace == source_namespace,
            CommerceReview.moderation_status == "PUBLISHED",
        ]
        if allowed_loc_ids is not None:
            prev_where.append(CommerceOrder.fulfilling_location_id.in_(allowed_loc_ids))
        prod_rev_rows = session.execute(
            select(CommerceReview.rating, CommerceReview.store_reply_text)
            .join(CommerceOrder, CommerceOrder.id == CommerceReview.order_id)
            .where(*prev_where)
        ).all()

        # 5. CSKH tickets (strictly anonymized counts only; unassigned queue only for cskh:manage_all/admin)
        cskh_where: list[Any] = [CskhConversation.source_namespace == source_namespace]
        if allowed_loc_ids is not None:
            if can_manage_all_cskh and eff_loc_public_id is None:
                cskh_where.append(
                    (CskhConversation.location_id.in_(allowed_loc_ids)) | (CskhConversation.location_id.is_(None))
                )
            else:
                cskh_where.append(CskhConversation.location_id.in_(allowed_loc_ids))
        cskh_rows = session.execute(
            select(
                CskhConversation.ticket_status,
                CskhConversation.priority,
                CskhConversation.staff_unread_count,
            ).where(*cskh_where)
        ).all()

        # 6. Active marketing campaigns / storefront vouchers
        active_camps = list(
            session.scalars(
                select(MarketingCampaign)
                .where(
                    MarketingCampaign.source_namespace == source_namespace,
                    MarketingCampaign.status == "ACTIVE",
                )
                .order_by(MarketingCampaign.priority_rank.asc())
                .limit(6)
            )
        )

    if bundle.pinned_snapshot_id is None:
        bundle.pinned_snapshot_id = f"live_online_{e_day.isoformat()}"

    paid_online_rev = 0
    delivery_cnt = 0
    pickup_cnt = 0
    completed_period_cnt = 0
    cancelled_period_cnt = 0
    branch_online: dict[str, dict[str, int]] = defaultdict(lambda: {"orders": 0, "revenue": 0, "pending": 0})
    for o in period_orders:
        net_paid = max(0, int(round(float(o.paid_amount_vnd or 0))) - int(round(float(o.refunded_amount_vnd or 0))))
        if o.payment_status in ("PAID", "PARTIALLY_REFUNDED"):
            paid_online_rev += net_paid
        if o.fulfillment_mode == "DELIVERY":
            delivery_cnt += 1
        else:
            pickup_cnt += 1
        if o.order_status == "COMPLETED" or o.fulfillment_status in ("DELIVERED", "PICKED_UP"):
            completed_period_cnt += 1
        elif o.order_status in ("CANCELLED", "EXPIRED"):
            cancelled_period_cnt += 1
        loc_obj = locs_by_id.get(int(o.fulfilling_location_id))
        bname = sanitize_context_label(loc_obj.location_name) if loc_obj else "Khác"
        branch_online[bname]["orders"] += 1
        if o.payment_status in ("PAID", "PARTIALLY_REFUNDED"):
            branch_online[bname]["revenue"] += net_paid

    awaiting_pay = 0
    preparing = 0
    packed = 0
    shipping = 0
    ready_pickup = 0
    for oo in open_orders:
        if oo.order_status in ("AWAITING_PAYMENT", "PAYMENT_PENDING"):
            awaiting_pay += 1
        elif oo.fulfillment_status in ("AWAITING_CONFIRMATION", "PREPARING", "WAITING_STOCK_TRANSFER", "WAITING_PREORDER_SUPPLY"):
            preparing += 1
        elif oo.fulfillment_status == "PACKED_READY_TO_SHIP":
            packed += 1
        elif oo.fulfillment_status == "HANDED_TO_CARRIER":
            shipping += 1
        elif oo.fulfillment_status == "READY_FOR_PICKUP":
            ready_pickup += 1
        loc_obj = locs_by_id.get(int(oo.fulfilling_location_id))
        if loc_obj:
            branch_online[sanitize_context_label(loc_obj.location_name)]["pending"] += 1

    srv_total = len(srv_rows)
    srv_avg = round(sum(int(r.overall_service_rating) for r in srv_rows) / srv_total, 2) if srv_total else None
    srv_pack_avg = round(sum(int(r.packaging_rating) for r in srv_rows) / srv_total, 2) if srv_total else None
    srv_ship_avg = round(sum(int(r.delivery_speed_rating) for r in srv_rows) / srv_total, 2) if srv_total else None
    srv_five = sum(1 for r in srv_rows if int(r.overall_service_rating) == 5)
    srv_low = sum(1 for r in srv_rows if int(r.overall_service_rating) <= 3)
    srv_unreplied = sum(1 for r in srv_rows if not (r.store_reply_text or "").strip())

    pr_total = len(prod_rev_rows)
    pr_avg = round(sum(int(r.rating) for r in prod_rev_rows) / pr_total, 2) if pr_total else None
    pr_unreplied = sum(1 for r in prod_rev_rows if not (r.store_reply_text or "").strip())

    cskh_open = sum(1 for c in cskh_rows if c.ticket_status == "OPEN")
    cskh_in_prog = sum(1 for c in cskh_rows if c.ticket_status == "IN_PROGRESS")
    cskh_wait = sum(1 for c in cskh_rows if c.ticket_status == "WAITING_CUSTOMER")
    cskh_resolved = sum(1 for c in cskh_rows if c.ticket_status == "RESOLVED")
    cskh_urgent = sum(1 for c in cskh_rows if c.ticket_status != "RESOLVED" and c.priority in ("URGENT", "HIGH"))
    cskh_unread = sum(int(c.staff_unread_count or 0) for c in cskh_rows)

    deep_link = "/website-admin"
    c_ord = _add_fact(
        bundle,
        fact_id="live_online:orders_period",
        source_tool=tool_id,
        source_tool_label_vi=tool_label,
        label_vi=f"Đơn hàng trực tuyến ({period_label})",
        value=len(period_orders),
        formatted_value=_fmt_int(len(period_orders), "đơn"),
        kind="count",
        period_label=period_label,
        scope_label_vi=scope_label,
        deep_link_href=deep_link,
    )
    _add_fact(
        bundle,
        fact_id="live_online:paid_rev",
        source_tool=tool_id,
        source_tool_label_vi=tool_label,
        label_vi=f"Doanh thu đơn trực tuyến đã thu ({period_label})",
        value=paid_online_rev,
        formatted_value=_fmt_vnd(paid_online_rev),
        kind="currency",
        period_label=period_label,
        scope_label_vi=scope_label,
        deep_link_href=deep_link,
    )
    for k_id, k_lbl, k_val, k_kind in (
        ("delivery", "Đơn giao tận nơi", delivery_cnt, "count"),
        ("pickup", "Đơn nhận tại quầy", pickup_cnt, "count"),
        ("completed", "Đơn hoàn tất", completed_period_cnt, "count"),
        ("cancelled", "Đơn đã hủy", cancelled_period_cnt, "count"),
        ("open_total", "Tổng đơn đang xử lý", len(open_orders), "count"),
        ("await_pay", "Đơn chờ thanh toán", awaiting_pay, "count"),
        ("preparing", "Đơn chờ xác nhận/đóng gói", preparing, "count"),
        ("packed", "Đơn đã đóng gói chờ bàn giao", packed, "count"),
        ("shipping", "Đơn đang giao", shipping, "count"),
        ("ready_pickup", "Đơn sẵn sàng nhận tại quầy", ready_pickup, "count"),
        ("open_ret", "Yêu cầu hoàn trả đang mở", open_returns_count, "count"),
        ("pend_ref_cnt", "Yêu cầu hoàn tiền chờ xử lý", pending_refunds_count, "count"),
        ("pend_ref_vnd", "Tiền hoàn đang chờ xử lý", pending_refunds_vnd, "currency"),
        ("srv_tot", "Lượt đánh giá dịch vụ", srv_total, "count"),
        ("srv_avg", "Điểm sao dịch vụ trung bình", srv_avg, "count"),
        ("srv_pack", "Điểm đóng gói trung bình", srv_pack_avg, "count"),
        ("srv_ship", "Điểm tốc độ giao trung bình", srv_ship_avg, "count"),
        ("srv_five", "Đánh giá dịch vụ 5 sao", srv_five, "count"),
        ("srv_low", "Đánh giá dịch vụ thấp", srv_low, "count"),
        ("srv_unrep", "Đánh giá dịch vụ chưa phản hồi", srv_unreplied, "count"),
        ("pr_tot", "Lượt đánh giá sản phẩm", pr_total, "count"),
        ("pr_avg", "Điểm sao sản phẩm trung bình", pr_avg, "count"),
        ("pr_unrep", "Đánh giá sản phẩm chưa phản hồi", pr_unreplied, "count"),
        ("cskh_open", "Phiếu CSKH mới mở", cskh_open, "count"),
        ("cskh_inprog", "Phiếu CSKH đang xử lý", cskh_in_prog, "count"),
        ("cskh_wait", "Phiếu CSKH chờ khách", cskh_wait, "count"),
        ("cskh_res", "Phiếu CSKH đã giải quyết", cskh_resolved, "count"),
        ("cskh_urg", "Phiếu CSKH ưu tiên cao/khẩn", cskh_urgent, "count"),
        ("cskh_unr", "Tin nhắn CSKH chưa đọc", cskh_unread, "count"),
        ("camp_cnt", "Chương trình ưu đãi đang chạy", len(active_camps), "count"),
    ):
        _add_support(bundle, fact_id=f"live_online:{k_id}", cite_id=c_ord, label_vi=k_lbl, value=k_val, kind=k_kind, source_tool=tool_id)

    br_out: list[dict[str, Any]] = []
    for idx, (bname, bdata) in enumerate(
        sorted(branch_online.items(), key=lambda kv: (-kv[1]["orders"], -kv[1]["pending"]))[:8], start=1
    ):
        bundle.ledger.add_entity_label(bname)
        _add_support(bundle, fact_id=f"live_online:br:{idx}:ord", cite_id=c_ord, label_vi=bname, value=bdata["orders"], kind="count", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_online:br:{idx}:rev", cite_id=c_ord, label_vi=bname, value=bdata["revenue"], kind="currency", source_tool=tool_id)
        _add_support(bundle, fact_id=f"live_online:br:{idx}:pend", cite_id=c_ord, label_vi=bname, value=bdata["pending"], kind="count", source_tool=tool_id)
        br_out.append(
            {
                "co_so": bname,
                "so_don_trong_ky": bdata["orders"],
                "doanh_thu_da_thu": _fmt_vnd(bdata["revenue"]),
                "don_dang_xu_ly": bdata["pending"],
            }
        )

    camps_out: list[dict[str, Any]] = []
    for idx, camp in enumerate(active_camps, start=1):
        cname = sanitize_context_label(camp.campaign_name)
        bundle.ledger.add_entity_label(cname)
        red = int(camp.redeemed_orders_count or 0)
        _add_support(bundle, fact_id=f"live_online:camp:{idx}:red", cite_id=c_ord, label_vi=cname, value=red, kind="count", source_tool=tool_id)
        camps_out.append(
            {
                "ten_chuong_trinh": cname,
                "so_luot_da_dung": red,
                "den_ngay": camp.end_date.strftime("%d/%m/%Y") if camp.end_date else None,
            }
        )

    bundle.facts_payloads.append(
        {
            "tool": tool_id,
            "ky_so_lieu": period_label,
            "pham_vi": scope_label,
            "don_hang_truc_tuyen_trong_ky": {
                "tong_so_don": len(period_orders),
                "doanh_thu_da_thu_rong": _fmt_vnd(paid_online_rev),
                "don_giao_tan_noi": delivery_cnt,
                "don_nhan_tai_quay": pickup_cnt,
                "don_hoan_tat": completed_period_cnt,
                "don_da_huy_het_han": cancelled_period_cnt,
            },
            "tien_do_xu_ly_don_hien_tai": {
                "tong_don_dang_mo": len(open_orders),
                "cho_thanh_toan": awaiting_pay,
                "cho_xac_nhan_va_dong_goi": preparing,
                "da_dong_goi_cho_ban_giao": packed,
                "dang_giao_hang": shipping,
                "san_sang_nhan_tai_quay": ready_pickup,
                "yeu_cau_hoan_tra_dang_mo": open_returns_count,
                "yeu_cau_hoan_tien_cho_xu_ly": pending_refunds_count,
                "so_tien_cho_hoan": _fmt_vnd(pending_refunds_vnd),
            },
            "danh_gia_khach_hang": {
                "tong_luot_danh_gia_dich_vu": srv_total,
                "diem_sao_dich_vu_trung_binh": srv_avg,
                "diem_dong_goi_trung_binh": srv_pack_avg,
                "diem_toc_do_giao_trung_binh": srv_ship_avg,
                "so_luot_5_sao": srv_five,
                "so_luot_danh_gia_thap_tu_3_sao_tro_xuong": srv_low,
                "so_luot_dich_vu_chua_phan_hoi": srv_unreplied,
                "tong_luot_danh_gia_san_pham": pr_total,
                "diem_sao_san_pham_trung_binh": pr_avg,
                "so_luot_san_pham_chua_phan_hoi": pr_unreplied,
            },
            "ho_tro_khach_hang_cskh": {
                "phieu_moi_mo": cskh_open,
                "phieu_dang_xu_ly": cskh_in_prog,
                "phieu_cho_khach": cskh_wait,
                "phieu_da_giai_quyet": cskh_resolved,
                "phieu_uu_tien_cao_khan": cskh_urgent,
                "tin_nhan_chua_doc": cskh_unread,
            },
            "theo_co_so": br_out,
            "uu_dai_dang_mo": camps_out,
        }
    )
    return AssistantToolCallAudit(
        call_index=call_idx,
        tool_id=tool_id,
        tool_label_vi=tool_label,
        status="SUCCEEDED",
        arguments_summary_vi=f"{period_label} · {scope_label}",
        snapshot_id=bundle.pinned_snapshot_id,
        facts_emitted_count=len(bundle.ledger.facts) - before_facts,
    )
