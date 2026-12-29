"""Unified Product Catalog multi-sheet XlsxWriter builder.

Shared single source of truth across:
- GET /api/v1/products/export.xlsx
- GET /api/v1/reports/export.xlsx?report_type=product_catalog
- POST /api/v1/reports/exports (background worker & scheduled exports)
- Website Admin catalog export

Workbook structure:
1. "Tổng quan" — report identity, branch scope, active filters, KPI cards, category summary, TOC links.
2. "Danh mục sản phẩm" — full filtered catalog sorted by Nhóm hàng -> Danh mục -> Mã sản phẩm (SP0001...),
   with embedded verified thumbnails, Vietnamese labels, active promo pricing, branch-scoped stock,
   RBAC-gated cost/margin formulas, AutoFilter, Freeze Panes, and A4 Landscape print setup.
3..N. Real category group sheets (when >= 2 distinct groups exist in scope, up to 20 sheets) with
      clear non-duplication notice and back-link to Tổng quan.
Last. "Thông tin báo cáo" — scope, data timestamps, image coverage honesty, metric definitions,
      rounding rules, and data limitations.
"""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import io
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import Settings
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.models import CommerceProductProfile
from app.modules.commerce.pricing_engine import (
    load_active_sale_campaigns,
    resolve_product_pricing,
)
from app.modules.commerce.search_utils import extract_pack_spec_from_name
from app.modules.organization.models import OrgLocation
from app.modules.products.models import InventoryItem, Product, ProductCategory
from app.modules.products.profitability import (
    MarginBandFilter,
    compute_product_profitability,
    user_can_view_cost,
)
from app.modules.products.repository import (
    _build_category_meta_map,
    _build_product_filter_conditions,
    _load_authoritative_stock_map,
    _resolve_product_location_context,
    _resolve_stock_qty,
    compute_attention_reasons,
)
from app.modules.products.schemas import ProductStatus
from app.modules.analytics.xlsx_media import (
    DEFAULT_IMAGE_COL_WIDTH,
    DEFAULT_IMAGE_ROW_HEIGHT_PT,
    PreparedExcelMediaContext,
    prepare_excel_media_context,
    write_product_image_cell,
)
from app.modules.analytics.xlsx_styles import (
    VN_TZ,
    BrandWorkbookFormats,
    apply_standard_print_setup,
    build_brand_formats,
    create_workbook,
    estimate_wrapped_row_height,
    format_datetime_vn,
    map_product_status_vi,
    pct_points_to_excel_ratio,
    safe_excel_text,
    sanitize_sheet_name,
    write_internal_sheet_link,
)

MAX_CATEGORY_SHEETS = 20


@dataclass
class CatalogExportRow:
    product_db_id: int
    product_code: str
    external_product_id: str
    product_name: str
    group_name: str
    category_name: str
    unit: str | None
    pack_spec: str | None
    list_price_vnd: Decimal | None
    current_price_vnd: Decimal | None
    promo_label: str | None
    on_hand_quantity: int
    reorder_point: int | None
    cost_price_vnd: Decimal | None
    unit_profit_vnd: Decimal | None
    gross_margin_ratio: float | None
    status_code: str
    status_label_vi: str
    is_published_online: bool = False


@dataclass
class CatalogExportBundle:
    report_title: str
    source_namespace: str
    data_classification: str
    currency: str
    generated_at_vn: datetime
    latest_updated_at: datetime | None
    branch_scope_label: str
    filter_summary_items: list[tuple[str, str]]
    can_view_cost: bool
    has_active_promotions: bool
    snapshot_token: str
    rows: list[CatalogExportRow] = field(default_factory=list)
    media_ctx: PreparedExcelMediaContext = field(default_factory=PreparedExcelMediaContext)


def _product_code_sort_key(code: str) -> tuple[int, str]:
    c = (code or "").strip().upper()
    if c.startswith("SP") and c[2:].isdigit():
        return (0, f"{int(c[2:]):012d}")
    return (1, c)


def _round_vnd_dec(val: Decimal | None) -> Decimal | None:
    if val is None:
        return None
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def gather_product_catalog_export_bundle(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
    q: str | None = None,
    category: str | None = None,
    status_filter: ProductStatus | None = None,
    attention_only: bool = False,
    margin_band: MarginBandFilter = "ALL",
    location_id: str | None = None,
    published_only: bool = False,
    current_user: AuthUserPublic | None = None,
    include_images: bool = True,
) -> CatalogExportBundle:
    """Gather full filtered product catalog respecting RBAC, branch scope, active pricing, and media."""
    can_view_cost = user_can_view_cost(current_user)
    loc_ctx = _resolve_product_location_context(
        session,
        source_namespace=source_namespace,
        current_user=current_user,
        location_id=location_id,
    )
    effective_margin_band: MarginBandFilter = margin_band if can_view_cost else "ALL"

    # Resolve branch scope display name
    branch_scope_label = "Toàn chuỗi được phép"
    selected_loc_db_id: int | None = None
    if loc_ctx.location_filter_active and loc_ctx.location_db_ids:
        locs = list(
            session.scalars(
                select(OrgLocation)
                .where(OrgLocation.id.in_(loc_ctx.location_db_ids))
                .order_by(OrgLocation.location_name.asc())
            )
        )
        if len(locs) == 1:
            branch_scope_label = f"{locs[0].location_name} ({locs[0].location_code})"
            selected_loc_db_id = int(locs[0].id)
        elif len(locs) > 1:
            branch_scope_label = ", ".join(l.location_name for l in locs[:4]) + (
                f" (+{len(locs) - 4} chi nhánh)" if len(locs) > 4 else ""
            )

    conditions = _build_product_filter_conditions(
        session,
        source_namespace=source_namespace,
        q=q,
        category=category,
        status_filter=status_filter,
        attention_only=False,
    )

    stmt = (
        select(Product)
        .join(ProductCategory, ProductCategory.id == Product.category_id)
        .outerjoin(InventoryItem, InventoryItem.product_id == Product.id)
        .options(joinedload(Product.category), joinedload(Product.inventory))
        .where(*conditions)
    )
    if published_only:
        stmt = stmt.join(
            CommerceProductProfile,
            (CommerceProductProfile.product_id == Product.id)
            & (CommerceProductProfile.source_namespace == source_namespace)
            & (CommerceProductProfile.is_published_online.is_(True)),
        )

    all_products = list(session.execute(stmt).scalars().unique().all())

    auth_stock_map, _ = (
        _load_authoritative_stock_map(
            session,
            source_namespace=source_namespace,
            product_ids=[p.id for p in all_products],
            loc_ctx=loc_ctx,
        )
        if all_products
        else (None, False)
    )

    filtered_products: list[tuple[Product, int]] = []
    for prod in all_products:
        if auth_stock_map is not None:
            st = auth_stock_map.get(prod.id)
            qty = st.on_hand_quantity if st is not None else 0
            avail_qty = st.available_quantity if st is not None else 0
        else:
            qty = _resolve_stock_qty(prod)
            avail_qty = qty
        if effective_margin_band != "ALL":
            prof = compute_product_profitability(prod.selling_price, prod.cost_price)
            if prof.margin_band != effective_margin_band:
                continue
        if attention_only:
            reasons = compute_attention_reasons(prod, avail_qty, can_view_cost=can_view_cost)
            if not reasons:
                continue
        filtered_products.append((prod, qty))

    _, category_meta, _ = _build_category_meta_map(session, source_namespace=source_namespace)

    # Load published flags (non-blocking)
    published_ids: set[int] = set()
    if filtered_products:
        pids = [p.id for p, _ in filtered_products]
        try:
            published_ids = {
                int(pid)
                for pid in session.scalars(
                    select(CommerceProductProfile.product_id).where(
                        CommerceProductProfile.source_namespace == source_namespace,
                        CommerceProductProfile.product_id.in_(pids),
                        CommerceProductProfile.is_published_online.is_(True),
                    )
                )
            }
        except Exception:
            published_ids = set()

    # Load active non-order-threshold catalog sale campaigns via shared Pricing Engine
    active_campaigns = []
    try:
        active_campaigns = [
            lc
            for lc in load_active_sale_campaigns(
                session,
                source_namespace=source_namespace,
                location_db_id=selected_loc_db_id,
            )
            if int(lc.campaign.min_order_subtotal_vnd or 0) <= 0
        ]
    except Exception:
        active_campaigns = []

    export_rows: list[CatalogExportRow] = []
    latest_updated_at: datetime | None = None
    has_active_promotions = False
    classification = "DEMO_SYNTHETIC_DATA"

    for prod, qty in filtered_products:
        if prod.data_classification:
            classification = prod.data_classification
        if prod.updated_at is not None and (
            latest_updated_at is None or prod.updated_at > latest_updated_at
        ):
            latest_updated_at = prod.updated_at

        cat_name = prod.category.name if prod.category is not None else "Chưa phân loại"
        parent_name = category_meta[prod.category_id][0] if prod.category_id in category_meta else None
        group_name = parent_name or cat_name
        pack_spec = prod.pack_spec or extract_pack_spec_from_name(prod.product_name, prod.unit)

        list_price = _round_vnd_dec(prod.selling_price)
        current_price = list_price
        promo_label: str | None = None
        if list_price is not None and list_price > 0 and active_campaigns:
            pricing = resolve_product_pricing(
                product_id=int(prod.id),
                category_name=cat_name,
                original_price_vnd=list_price,
                active_campaigns=active_campaigns,
            )
            if pricing.is_discounted:
                current_price = Decimal(pricing.sale_price_vnd)
                has_active_promotions = True
                if pricing.promo_discount_pct:
                    promo_label = f"Giảm {pricing.promo_discount_pct}% ({pricing.applied_campaign_code or 'KM'})"
                elif pricing.discount_amount_vnd > 0:
                    promo_label = f"Giảm {pricing.discount_amount_vnd:,} ₫".replace(",", ".")

        cost_val = _round_vnd_dec(prod.cost_price) if can_view_cost else None
        unit_profit: Decimal | None = None
        margin_ratio: float | None = None
        if can_view_cost and current_price is not None and cost_val is not None:
            prof = compute_product_profitability(current_price, cost_val)
            unit_profit = _round_vnd_dec(prof.unit_profit)
            margin_ratio = pct_points_to_excel_ratio(prof.gross_margin_pct)

        export_rows.append(
            CatalogExportRow(
                product_db_id=int(prod.id),
                product_code=str(prod.product_code),
                external_product_id=str(prod.external_product_id),
                product_name=str(prod.product_name),
                group_name=str(group_name),
                category_name=str(cat_name),
                unit=prod.unit,
                pack_spec=pack_spec,
                list_price_vnd=list_price,
                current_price_vnd=current_price,
                promo_label=promo_label,
                on_hand_quantity=int(qty),
                reorder_point=int(prod.reorder_point) if prod.reorder_point is not None else None,
                cost_price_vnd=cost_val,
                unit_profit_vnd=unit_profit,
                gross_margin_ratio=margin_ratio,
                status_code=str(prod.status),
                status_label_vi=map_product_status_vi(prod.status),
                is_published_online=int(prod.id) in published_ids,
            )
        )

    # Stable sort: Nhóm hàng -> Danh mục -> Mã sản phẩm (SP0001..SP10000)
    export_rows.sort(
        key=lambda r: (
            r.group_name.casefold(),
            r.category_name.casefold(),
            _product_code_sort_key(r.product_code),
            r.product_db_id,
        )
    )

    media_ctx = (
        prepare_excel_media_context(
            session,
            settings=settings,
            source_namespace=source_namespace,
            product_db_ids=[r.product_db_id for r in export_rows],
        )
        if include_images and export_rows
        else PreparedExcelMediaContext(total_products_checked=len(export_rows))
    )

    filter_items: list[tuple[str, str]] = [
        ("Chi nhánh / Phạm vi tồn kho", branch_scope_label),
        ("Nhóm hàng / Danh mục", category.strip() if category and category.strip() else "Tất cả nhóm hàng"),
        ("Trạng thái kinh doanh", map_product_status_vi(status_filter) if status_filter else "Tất cả trạng thái"),
        ("Từ khóa tìm kiếm", q.strip() if q and q.strip() else "Không lọc từ khóa"),
        ("Kênh xuất bản trực tuyến", "Chỉ sản phẩm đang bán trên trang bán hàng" if published_only else "Toàn bộ danh mục"),
        ("Lọc sản phẩm cần xem xét", "Có" if attention_only else "Không"),
        ("Quyền xem giá vốn & biên lãi", "Được phép xem" if can_view_cost else "Ẩn theo phân quyền"),
    ]
    if can_view_cost and effective_margin_band != "ALL":
        filter_items.append(("Dải biên lợi nhuận", effective_margin_band))

    snap_payload = "|".join(
        [
            "product_catalog",
            source_namespace,
            str(len(export_rows)),
            str(sum(r.on_hand_quantity for r in export_rows)),
            latest_updated_at.isoformat() if latest_updated_at else "none",
            f"cost={int(can_view_cost)}",
            f"pub={int(published_only)}",
            branch_scope_label,
            str(category or ""),
            str(status_filter or ""),
            str(q or ""),
        ]
    )
    snapshot_token = hashlib.sha256(snap_payload.encode("utf-8")).hexdigest()[:32]

    return CatalogExportBundle(
        report_title="Danh mục sản phẩm & Bảng giá kinh doanh",
        source_namespace=source_namespace,
        data_classification=classification,
        currency="VND",
        generated_at_vn=datetime.now(timezone.utc).astimezone(VN_TZ),
        latest_updated_at=latest_updated_at,
        branch_scope_label=branch_scope_label,
        filter_summary_items=filter_items,
        can_view_cost=can_view_cost,
        has_active_promotions=has_active_promotions,
        snapshot_token=snapshot_token,
        rows=export_rows,
        media_ctx=media_ctx,
    )


def _write_catalog_table_sheet(
    ws: Any,
    *,
    sheet_title_banner: str,
    subtitle: str,
    rows: list[CatalogExportRow],
    bundle: CatalogExportBundle,
    fmts: BrandWorkbookFormats,
    is_group_slice: bool = False,
) -> None:
    """Render either the master 'Danh mục sản phẩm' sheet or a dedicated category group sheet."""
    show_promo = bundle.has_active_promotions
    show_cost = bundle.can_view_cost

    # Define columns dynamically while keeping semantic positions clean and predictable
    # Base columns:
    # 0: STT, 1: Ảnh, 2: Mã sản phẩm, 3: Tên sản phẩm, 4: Nhóm hàng, 5: Danh mục,
    # 6: Đơn vị bán, 7: Quy cách, 8: Giá niêm yết (VND), 9: Giá bán hiện tại (VND),
    # [opt 10: Khuyến mãi], Tồn kho, Ngưỡng bổ sung hàng, [opt Giá vốn, Lãi gộp/SP, Biên lãi gộp], Trạng thái
    columns: list[tuple[str, float, str]] = [
        ("STT", 6.5, "center"),
        ("Ảnh", DEFAULT_IMAGE_COL_WIDTH, "center"),
        ("Mã sản phẩm", 14.5, "center"),
        ("Tên sản phẩm", 44.0, "left"),
        ("Nhóm hàng", 23.0, "left"),
        ("Danh mục", 23.0, "left"),
        ("Đơn vị bán", 12.5, "center"),
        ("Quy cách", 20.0, "left"),
        ("Giá niêm yết (VND)", 20.5, "right"),
        ("Giá bán hiện tại (VND)", 21.5, "right"),
    ]
    promo_col_idx: int | None = None
    if show_promo:
        promo_col_idx = len(columns)
        columns.append(("Khuyến mãi áp dụng", 24.0, "center"))

    stock_col_idx = len(columns)
    columns.append(("Tồn kho", 14.5, "right"))
    reorder_col_idx = len(columns)
    columns.append(("Ngưỡng bổ sung hàng", 20.0, "right"))

    cost_col_idx: int | None = None
    profit_col_idx: int | None = None
    margin_col_idx: int | None = None
    if show_cost:
        cost_col_idx = len(columns)
        columns.append(("Giá vốn (VND)", 19.0, "right"))
        profit_col_idx = len(columns)
        columns.append(("Lãi gộp / SP (VND)", 20.5, "right"))
        margin_col_idx = len(columns)
        columns.append(("Biên lãi gộp", 16.5, "right"))

    status_col_idx = len(columns)
    columns.append(("Trạng thái", 19.5, "center"))
    last_col = len(columns) - 1

    # Banner rows
    ws.merge_range(0, 0, 0, last_col, safe_excel_text(sheet_title_banner), fmts.banner_title)
    ws.set_row(0, 30)
    ws.merge_range(1, 0, 1, last_col, safe_excel_text(subtitle), fmts.banner_sub)
    ws.set_row(1, 20)

    if is_group_slice:
        ws.merge_range(2, 0, 2, 1, "", fmts.back_link)
        write_internal_sheet_link(ws, 2, 0, "Tổng quan", "← Tổng quan", fmts.back_link)
        ws.merge_range(
            2,
            2,
            2,
            last_col,
            safe_excel_text(
                "Trang lát cắt theo nhóm hàng từ 'Danh mục sản phẩm' — dùng để theo dõi và in riêng từng nhóm, không cộng trùng khi tổng hợp toàn danh mục."
            ),
            fmts.sub_banner,
        )
        ws.set_row(2, 23)
        hdr_row = 4
    else:
        hdr_row = 3

    ws.set_row(hdr_row, 34)
    for c_idx, (h_label, width, align) in enumerate(columns):
        ws.set_column(c_idx, c_idx, width)
        th_fmt = (
            fmts.th_left
            if align == "left"
            else (fmts.th_right if align == "right" else fmts.th_center)
        )
        ws.write_string(hdr_row, c_idx, safe_excel_text(h_label), th_fmt)

    data_start = hdr_row + 1
    if not rows:
        ws.merge_range(
            data_start,
            0,
            data_start,
            last_col,
            safe_excel_text("Không có sản phẩm nào phù hợp với phạm vi và bộ lọc hiện tại."),
            fmts.notice_warn,
        )
        ws.set_row(data_start, 28)
        ws.freeze_panes(data_start, 4)
        apply_standard_print_setup(ws, report_title=sheet_title_banner, header_row=hdr_row, fit_tall=1)
        return

    from xlsxwriter.utility import xl_col_to_name

    cur_price_letter = xl_col_to_name(9)
    cost_letter = xl_col_to_name(cost_col_idx) if cost_col_idx is not None else ""
    profit_letter = xl_col_to_name(profit_col_idx) if profit_col_idx is not None else ""
    stock_letter = xl_col_to_name(stock_col_idx)

    for idx, item in enumerate(rows):
        r = data_start + idx
        z = idx % 2
        excel_r = r + 1

        thumb_entry = bundle.media_ctx.get_for_product(
            product_db_id=item.product_db_id,
            external_product_id=item.external_product_id,
            product_code=item.product_code,
        )
        row_h = estimate_wrapped_row_height(
            [
                (item.product_name, 42.0),
                (item.group_name, 22.0),
                (item.category_name, 22.0),
                (item.pack_spec, 19.0),
                (item.promo_label, 20.0) if show_promo else (None, 20.0),
            ],
            has_image=(thumb_entry is not None),
            min_height=28.0,
            image_min_height=DEFAULT_IMAGE_ROW_HEIGHT_PT,
        )
        ws.set_row(r, row_h)

        ws.write_number(r, 0, idx + 1, fmts.center[z])
        write_product_image_cell(
            ws,
            r,
            1,
            thumb_entry=thumb_entry,
            img_cell_fmt=fmts.img_cell[z],
            missing_img_fmt=fmts.missing_img[z],
        )
        # Strict text write for SP0001...
        ws.write_string(r, 2, safe_excel_text(item.product_code), fmts.code[z])
        ws.write_string(r, 3, safe_excel_text(item.product_name), fmts.txt[z])
        ws.write_string(r, 4, safe_excel_text(item.group_name), fmts.txt[z])
        ws.write_string(r, 5, safe_excel_text(item.category_name), fmts.txt[z])
        ws.write_string(r, 6, safe_excel_text(item.unit or "—"), fmts.center[z])
        ws.write_string(r, 7, safe_excel_text(item.pack_spec or "—"), fmts.txt[z])

        if item.list_price_vnd is not None:
            ws.write_number(r, 8, float(item.list_price_vnd), fmts.vnd[z])
        else:
            ws.write_blank(r, 8, None, fmts.vnd[z])

        if item.current_price_vnd is not None:
            ws.write_number(r, 9, float(item.current_price_vnd), fmts.vnd[z])
        else:
            ws.write_blank(r, 9, None, fmts.vnd[z])

        if promo_col_idx is not None:
            if item.promo_label:
                ws.write_string(r, promo_col_idx, safe_excel_text(item.promo_label), fmts.status_warning)
            else:
                ws.write_blank(r, promo_col_idx, None, fmts.center[z])

        ws.write_number(r, stock_col_idx, item.on_hand_quantity, fmts.int_num[z])
        if item.reorder_point is not None:
            ws.write_number(r, reorder_col_idx, item.reorder_point, fmts.int_num[z])
        else:
            ws.write_blank(r, reorder_col_idx, None, fmts.int_num[z])

        if show_cost and cost_col_idx is not None and profit_col_idx is not None and margin_col_idx is not None:
            if item.cost_price_vnd is not None:
                ws.write_number(r, cost_col_idx, float(item.cost_price_vnd), fmts.vnd[z])
            else:
                ws.write_blank(r, cost_col_idx, None, fmts.vnd[z])

            if item.current_price_vnd is not None and item.cost_price_vnd is not None and item.unit_profit_vnd is not None:
                profit_cached = (
                    int(item.unit_profit_vnd)
                    if item.unit_profit_vnd == item.unit_profit_vnd.to_integral_value()
                    else float(item.unit_profit_vnd)
                )
                ws.write_formula(
                    r,
                    profit_col_idx,
                    f"={cur_price_letter}{excel_r}-{cost_letter}{excel_r}",
                    fmts.vnd[z],
                    profit_cached,
                )
                if item.current_price_vnd > 0 and item.gross_margin_ratio is not None:
                    ws.write_formula(
                        r,
                        margin_col_idx,
                        f'=IFERROR({profit_letter}{excel_r}/{cur_price_letter}{excel_r},"")',
                        fmts.pct[z],
                        float(item.gross_margin_ratio),
                    )
                else:
                    ws.write_blank(r, margin_col_idx, None, fmts.pct[z])
            else:
                ws.write_blank(r, profit_col_idx, None, fmts.vnd[z])
                ws.write_blank(r, margin_col_idx, None, fmts.pct[z])

        st_fmt = fmts.status_success if item.status_code == "ACTIVE" else fmts.status_danger
        ws.write_string(r, status_col_idx, safe_excel_text(item.status_label_vi), st_fmt)

    data_end = data_start + len(rows) - 1
    tot_row = data_end + 1
    ws.set_row(tot_row, 25)
    s_ex = data_start + 1
    e_ex = data_end + 1

    ws.write_string(tot_row, 0, "", fmts.tot_center)
    ws.write_string(tot_row, 1, "", fmts.tot_center)
    ws.write_string(tot_row, 2, "TỔNG", fmts.tot_center)
    ws.write_string(tot_row, 3, f"Tổng {len(rows):,} sản phẩm".replace(",", "."), fmts.tot_lbl)
    for c in range(4, stock_col_idx):
        ws.write_string(tot_row, c, "", fmts.tot_lbl)
    ws.write_formula(
        tot_row,
        stock_col_idx,
        f"=SUM({stock_letter}{s_ex}:{stock_letter}{e_ex})",
        fmts.tot_int,
        sum(x.on_hand_quantity for x in rows),
    )
    for c in range(stock_col_idx + 1, status_col_idx + 1):
        ws.write_string(tot_row, c, "", fmts.tot_lbl)

    # AutoFilter strictly over header + data rows (excludes totals row, zero merged cells in table!)
    ws.autofilter(hdr_row, 0, data_end, last_col)
    # Conditional formatting for out-of-stock and negative/thin margin
    ws.conditional_format(
        data_start,
        stock_col_idx,
        data_end,
        stock_col_idx,
        {"type": "cell", "criteria": "<=", "value": 0, "format": fmts.cf_neg},
    )
    if show_cost and profit_col_idx is not None and margin_col_idx is not None:
        ws.conditional_format(
            data_start,
            profit_col_idx,
            data_end,
            profit_col_idx,
            {"type": "cell", "criteria": "<", "value": 0, "format": fmts.cf_neg},
        )
        ws.conditional_format(
            data_start,
            margin_col_idx,
            data_end,
            margin_col_idx,
            {"type": "cell", "criteria": "<", "value": 0, "format": fmts.cf_neg},
        )
        ws.conditional_format(
            data_start,
            margin_col_idx,
            data_end,
            margin_col_idx,
            {"type": "cell", "criteria": "between", "minimum": 0, "maximum": 0.1, "format": fmts.cf_warn},
        )

    ws.freeze_panes(data_start, 4)
    apply_standard_print_setup(ws, report_title=sheet_title_banner, header_row=hdr_row, fit_tall=0)


def render_product_catalog_xlsx_bytes(bundle: CatalogExportBundle) -> bytes:
    """Render the complete multi-sheet Product Catalog workbook via XlsxWriter."""
    buf = io.BytesIO()
    wb = create_workbook(
        buf,
        title=bundle.report_title,
        subject="Danh mục sản phẩm bán lẻ chuẩn hóa",
        snapshot_token=bundle.snapshot_token,
        data_classification=bundle.data_classification,
    )
    fmts = build_brand_formats(wb)
    used_sheet_names: set[str] = set()

    overview_name = sanitize_sheet_name("Tổng quan", used_sheet_names)
    catalog_name = sanitize_sheet_name("Danh mục sản phẩm", used_sheet_names)

    ws_overview = wb.add_worksheet(overview_name)
    ws_overview.hide_gridlines(2)
    ws_catalog = wb.add_worksheet(catalog_name)

    generated_text = format_datetime_vn(bundle.generated_at_vn)
    toc_entries: list[tuple[str, str, int | None]] = [
        (
            catalog_name,
            f"Toàn bộ {len(bundle.rows):,} sản phẩm trong phạm vi lọc, sắp xếp theo nhóm hàng, danh mục và mã SP".replace(",", "."),
            len(bundle.rows),
        )
    ]

    # 1. Master Catalog Sheet
    _write_catalog_table_sheet(
        ws_catalog,
        sheet_title_banner="DANH MỤC SẢN PHẨM ĐẦY ĐỦ",
        subtitle=f"Bán Lẻ Thông Minh  |  Chi nhánh: {bundle.branch_scope_label}  |  Xuất lúc: {generated_text}",
        rows=bundle.rows,
        bundle=bundle,
        fmts=fmts,
        is_group_slice=False,
    )

    # 2. Group rows by real database group_name (preserving sorted order, never inventing groups)
    grouped: OrderedDict[str, list[CatalogExportRow]] = OrderedDict()
    for row in bundle.rows:
        grouped.setdefault(row.group_name, []).append(row)

    group_sheet_links: dict[str, str] = {}
    if len(grouped) >= 2:
        # Sort groups to select up to MAX_CATEGORY_SHEETS (sorted alphabetically for predictable tabs)
        group_items = list(grouped.items())
        if len(group_items) <= MAX_CATEGORY_SHEETS:
            dedicated_groups = group_items
        else:
            top_by_count = sorted(group_items, key=lambda kv: (-len(kv[1]), kv[0].casefold()))
            dedicated_names = {k for k, _ in top_by_count[: MAX_CATEGORY_SHEETS - 1]}
            dedicated_groups = [(k, v) for k, v in group_items if k in dedicated_names]
            other_rows = [r for k, v in group_items if k not in dedicated_names for r in v]
            if other_rows:
                dedicated_groups.append(("Nhóm hàng khác", other_rows))

        for g_name, g_rows in dedicated_groups:
            sh_name = sanitize_sheet_name(g_name, used_sheet_names, fallback="Nhóm hàng")
            ws_grp = wb.add_worksheet(sh_name)
            _write_catalog_table_sheet(
                ws_grp,
                sheet_title_banner=f"NHÓM HÀNG: {g_name.upper()}",
                subtitle=f"{len(g_rows):,} sản phẩm  |  Chi nhánh: {bundle.branch_scope_label}  |  Xuất lúc: {generated_text}".replace(",", "."),
                rows=g_rows,
                bundle=bundle,
                fmts=fmts,
                is_group_slice=True,
            )
            group_sheet_links[g_name] = sh_name
            toc_entries.append(
                (
                    sh_name,
                    f"Lát cắt nhóm hàng {g_name} ({len(g_rows):,} sản phẩm — không cộng trùng với trang Danh mục sản phẩm)".replace(",", "."),
                    len(g_rows),
                )
            )

    # 3. Last Sheet: Thông tin báo cáo
    info_name = sanitize_sheet_name("Thông tin báo cáo", used_sheet_names)
    ws_info = wb.add_worksheet(info_name)
    toc_entries.append((info_name, "Phạm vi dữ liệu, độ phủ ảnh, định nghĩa chỉ số, quy tắc làm tròn và giới hạn dữ liệu", None))

    ws_info.merge_range(0, 0, 0, 2, safe_excel_text("THÔNG TIN BÁO CÁO & QUY TẮC ĐỐI CHIẾU"), fmts.banner_title)
    ws_info.set_row(0, 30)
    ws_info.merge_range(
        1,
        0,
        1,
        2,
        safe_excel_text(f"Bán Lẻ Thông Minh  |  Xuất lúc {generated_text}"),
        fmts.banner_sub,
    )
    ws_info.set_row(1, 20)

    mc = bundle.media_ctx
    missing_total = mc.missing_media_count + mc.excluded_shared_pack_variant_count + mc.corrupt_or_unreadable_count
    img_summary_text = (
        f"{mc.valid_embedded_count:,} / {len(bundle.rows):,} sản phẩm có ảnh đúng mã và quy cách đóng gói. "
        f"Thiếu hoặc chưa có ảnh riêng đúng quy cách: {missing_total:,} sản phẩm "
        f"(trong đó {mc.excluded_shared_pack_variant_count:,} biến thể đóng gói/combo/thùng chưa có ảnh riêng nên không dùng ảnh đơn vị lẻ thay thế, "
        f"{mc.missing_media_count:,} sản phẩm chưa gắn media, {mc.corrupt_or_unreadable_count:,} ảnh không đọc được)."
    ).replace(",", ".")

    info_sections: list[tuple[str, list[tuple[str, str]]]] = [
        ("1. Phạm vi & bộ lọc đang áp dụng", bundle.filter_summary_items),
        (
            "2. Thời điểm số liệu & nhận diện báo cáo",
            [
                ("Tên báo cáo", bundle.report_title),
                ("Hệ thống", "Bán Lẻ Thông Minh"),
                ("Ngày giờ xuất tệp", generated_text),
                ("Thời điểm cập nhật danh mục gần nhất", format_datetime_vn(bundle.latest_updated_at)),
                ("Đơn vị tiền tệ", bundle.currency),
                ("Mã đối chiếu phiên dữ liệu", bundle.snapshot_token),
            ],
        ),
        (
            "3. Quy tắc mã sản phẩm, chỉ số & làm tròn",
            [
                ("Mã sản phẩm chuẩn hóa (SP0001…)", "Cấp bền vững từ bộ đếm cơ sở dữ liệu theo từng doanh nghiệp, thống nhất trên mọi chi nhánh và tệp xuất; không quay vòng khi vượt SP9999 (tiếp tục SP10000…), không tái sử dụng mã đã ngừng kinh doanh/xóa."),
                ("Giá niêm yết & Giá bán hiện tại", "Giá niêm yết là giá bán cơ sở hiện hành của sản phẩm tại thời điểm xuất. Giá bán hiện tại áp dụng đúng chương trình khuyến mãi đang hiệu lực từ hệ thống giá, không áp giảm hai lần. Làm tròn số nguyên VND theo quy tắc ROUND_HALF_UP."),
                ("Tồn kho", f"Số lượng tồn khả dụng đúng theo phạm vi '{bundle.branch_scope_label}', tổng hợp trên mỗi mặt hàng một lần duy nhất (không cộng trùng theo ảnh hay biến thể)."),
                *(
                    [
                        (
                            "Giá vốn, Lãi gộp / SP & Biên lãi gộp",
                            "Chỉ hiển thị cho tài khoản có quyền xem giá vốn (finance:view_cost). Lãi gộp / SP = Giá bán hiện tại - Giá vốn. Biên lãi gộp = Lãi gộp / Giá bán hiện tại, định dạng phần trăm chuẩn (0,0%). Sản phẩm thiếu giá vốn để trống, không thay bằng 0.",
                        )
                    ]
                    if bundle.can_view_cost
                    else []
                ),
                ("Tránh cộng trùng giữa các trang", "Các trang theo nhóm hàng chỉ là lát cắt tách riêng từ trang 'Danh mục sản phẩm' để tiện tra cứu và in ấn theo từng ngành hàng. Khi đối chiếu tổng toàn danh mục, luôn căn cứ vào trang 'Danh mục sản phẩm' hoặc bảng tổng hợp tại 'Tổng quan'."),
            ],
        ),
        (
            "4. Độ phủ ảnh sản phẩm & giới hạn dữ liệu",
            [
                ("Tình trạng ảnh sản phẩm nhúng ngoại tuyến", img_summary_text),
                ("Khả năng mở ngoại tuyến", "Toàn bộ ảnh hợp lệ được nén thành thumbnail PNG và nhúng trực tiếp trong tệp .xlsx; không chèn URL riêng tư hay công thức IMAGE() phụ thuộc Internet."),
                ("An toàn công thức", "Văn bản đầu vào có ký tự khởi đầu công thức (=, +, -, @) được trung hòa thành chuỗi văn bản an toàn, không ảnh hưởng tới số âm hợp lệ."),
            ],
        ),
    ]

    cur_r = 3
    for sec_title, items in info_sections:
        ws_info.merge_range(cur_r, 0, cur_r, 2, safe_excel_text(sec_title), fmts.section)
        ws_info.set_row(cur_r, 24)
        cur_r += 1
        for i, (k_txt, v_txt) in enumerate(items):
            z = i % 2
            ws_info.set_row(
                cur_r,
                estimate_wrapped_row_height([(k_txt, 36.0), (v_txt, 84.0)], min_height=22.0),
            )
            ws_info.write_string(cur_r, 0, safe_excel_text(k_txt), fmts.meta_key[z])
            ws_info.merge_range(cur_r, 1, cur_r, 2, safe_excel_text(v_txt), fmts.meta_val[z])
            cur_r += 1
        cur_r += 1

    ws_info.set_column(0, 0, 38)
    ws_info.set_column(1, 2, 46)
    ws_info.freeze_panes(3, 0)
    apply_standard_print_setup(ws_info, report_title="Thông tin báo cáo danh mục sản phẩm", fit_tall=0)

    # 4. Cover Sheet: Tổng quan
    col_widths_ov = [6, 28, 14, 14, 15, 16, 24, 36]
    for ci, cw in enumerate(col_widths_ov):
        ws_overview.set_column(ci, ci, cw)

    ws_overview.merge_range(0, 0, 0, 7, safe_excel_text("BÁN LẺ THÔNG MINH · TỔNG QUAN DANH MỤC SẢN PHẨM"), fmts.banner_title)
    ws_overview.set_row(0, 32)
    ws_overview.merge_range(
        1,
        0,
        1,
        7,
        safe_excel_text(f"Chi nhánh: {bundle.branch_scope_label}  |  Xuất lúc: {generated_text}"),
        fmts.banner_sub,
    )
    ws_overview.set_row(1, 21)

    # Section 1: KPI Cards (4 clean cards across columns 0..7, 2 cols each)
    ws_overview.merge_range(3, 0, 3, 7, safe_excel_text("1. TỔNG QUAN PHẠM VI XUẤT"), fmts.section)
    ws_overview.set_row(3, 23)

    total_skus = len(bundle.rows)
    active_skus = sum(1 for r in bundle.rows if r.status_code == "ACTIVE")
    inactive_skus = total_skus - active_skus
    total_stock_units = sum(r.on_hand_quantity for r in bundle.rows)
    out_of_stock_skus = sum(1 for r in bundle.rows if r.on_hand_quantity <= 0)
    total_retail_val = sum(
        int(r.current_price_vnd) * r.on_hand_quantity
        for r in bundle.rows
        if r.current_price_vnd is not None
    )
    img_pct_ratio = (mc.valid_embedded_count / total_skus) if total_skus > 0 else 0.0

    cards = [
        {
            "hero": True,
            "lbl": "TỔNG SỐ MẶT HÀNG",
            "val": total_skus,
            "kind": "int",
            "sub": f"{active_skus:,} đang kinh doanh · {inactive_skus:,} ngừng KD".replace(",", "."),
        },
        {
            "hero": False,
            "lbl": "TỔNG TỒN KHO PHẠM VI",
            "val": total_stock_units,
            "kind": "int",
            "sub": f"{out_of_stock_skus:,} mặt hàng đang hết".replace(",", "."),
        },
        {
            "hero": False,
            "lbl": "GIÁ TRỊ TỒN THEO GIÁ BÁN (VND)",
            "val": total_retail_val,
            "kind": "vnd",
            "sub": f"Theo {len(grouped)} nhóm hàng thực tế",
        },
        {
            "hero": False,
            "lbl": "ĐỘ PHỦ ẢNH ĐÚNG QUY CÁCH",
            "val": img_pct_ratio if total_skus > 0 else None,
            "kind": "pct",
            "sub": f"{mc.valid_embedded_count:,}/{total_skus:,} có ảnh · {missing_total:,} chưa có ảnh riêng".replace(",", "."),
        },
    ]

    ws_overview.set_row(5, 20)
    ws_overview.set_row(6, 28)
    ws_overview.set_row(7, 24)
    for idx, c in enumerate(cards):
        c0 = idx * 2
        c1 = c0 + 1
        is_hero = bool(c["hero"])
        ws_overview.merge_range(5, c0, 5, c1, safe_excel_text(c["lbl"]), fmts.kpi_lbl_hero if is_hero else fmts.kpi_lbl)
        if c["val"] is None:
            ws_overview.merge_range(6, c0, 6, c1, "—", fmts.kpi_val_txt)
        elif c["kind"] == "pct":
            ws_overview.merge_range(6, c0, 6, c1, float(c["val"]), fmts.kpi_val_pct)
        else:
            ws_overview.merge_range(6, c0, 6, c1, int(c["val"]), fmts.kpi_val_hero if is_hero else fmts.kpi_val_vnd)
        ws_overview.merge_range(7, c0, 7, c1, safe_excel_text(c["sub"]), fmts.kpi_sub_hero if is_hero else fmts.kpi_sub)

    # Section 2: Active Filters Strip
    row_cursor = 9
    ws_overview.merge_range(row_cursor, 0, row_cursor, 7, safe_excel_text("2. BỘ LỌC & PHẠM VI ĐANG ÁP DỤNG"), fmts.section)
    ws_overview.set_row(row_cursor, 23)
    row_cursor += 1
    for i, (fk, fv) in enumerate(bundle.filter_summary_items):
        z = i % 2
        ws_overview.set_row(row_cursor, 20)
        ws_overview.merge_range(row_cursor, 0, row_cursor, 2, safe_excel_text(fk), fmts.meta_key[z])
        ws_overview.merge_range(row_cursor, 3, row_cursor, 7, safe_excel_text(fv), fmts.meta_val[z])
        row_cursor += 1

    row_cursor += 1
    # Section 3: Statistics by Real Category Group
    ws_overview.merge_range(row_cursor, 0, row_cursor, 7, safe_excel_text("3. THỐNG KÊ THEO NHÓM HÀNG (ĐỐI CHIẾU 100% VỚI DANH MỤC SẢN PHẨM)"), fmts.section)
    ws_overview.set_row(row_cursor, 23)
    row_cursor += 1

    grp_headers = [
        ("STT", "center"),
        ("Nhóm hàng", "left"),
        ("Số mặt hàng", "right"),
        ("Đang kinh doanh", "right"),
        ("Có ảnh hợp lệ", "right"),
        ("Tổng tồn kho", "right"),
        ("Giá trị tồn theo giá bán (VND)", "right"),
        ("Trang chi tiết", "left"),
    ]
    ws_overview.set_row(row_cursor, 26)
    for ci, (hl, align) in enumerate(grp_headers):
        th_f = fmts.th_left if align == "left" else (fmts.th_right if align == "right" else fmts.th_center)
        ws_overview.write_string(row_cursor, ci, safe_excel_text(hl), th_f)
    row_cursor += 1

    grp_start_row = row_cursor
    if grouped:
        for gi, (g_name, g_rows) in enumerate(grouped.items()):
            z = gi % 2
            ws_overview.set_row(row_cursor, 22)
            g_active = sum(1 for r in g_rows if r.status_code == "ACTIVE")
            g_img = sum(
                1
                for r in g_rows
                if bundle.media_ctx.get_for_product(product_db_id=r.product_db_id) is not None
            )
            g_stock = sum(r.on_hand_quantity for r in g_rows)
            g_val = sum(
                int(r.current_price_vnd) * r.on_hand_quantity
                for r in g_rows
                if r.current_price_vnd is not None
            )
            ws_overview.write_number(row_cursor, 0, gi + 1, fmts.center[z])
            ws_overview.write_string(row_cursor, 1, safe_excel_text(g_name), fmts.txt_bold[z])
            ws_overview.write_number(row_cursor, 2, len(g_rows), fmts.int_num[z])
            ws_overview.write_number(row_cursor, 3, g_active, fmts.int_num[z])
            ws_overview.write_number(row_cursor, 4, g_img, fmts.int_num[z])
            ws_overview.write_number(row_cursor, 5, g_stock, fmts.int_num[z])
            ws_overview.write_number(row_cursor, 6, g_val, fmts.vnd[z])
            target_sh = group_sheet_links.get(g_name) or catalog_name
            write_internal_sheet_link(ws_overview, row_cursor, 7, target_sh, f"Mở '{target_sh}'", fmts.link)
            row_cursor += 1

        grp_end_row = row_cursor - 1
        s_ex = grp_start_row + 1
        e_ex = grp_end_row + 1
        ws_overview.set_row(row_cursor, 24)
        ws_overview.write_string(row_cursor, 0, "", fmts.tot_center)
        ws_overview.write_string(row_cursor, 1, "Tổng cộng toàn phạm vi", fmts.tot_lbl)
        ws_overview.write_formula(row_cursor, 2, f"=SUM(C{s_ex}:C{e_ex})", fmts.tot_int, total_skus)
        ws_overview.write_formula(row_cursor, 3, f"=SUM(D{s_ex}:D{e_ex})", fmts.tot_int, active_skus)
        ws_overview.write_formula(row_cursor, 4, f"=SUM(E{s_ex}:E{e_ex})", fmts.tot_int, mc.valid_embedded_count)
        ws_overview.write_formula(row_cursor, 5, f"=SUM(F{s_ex}:F{e_ex})", fmts.tot_int, total_stock_units)
        ws_overview.write_formula(row_cursor, 6, f"=SUM(G{s_ex}:G{e_ex})", fmts.tot_vnd, total_retail_val)
        ws_overview.write_string(row_cursor, 7, "Khớp 100% trang Danh mục", fmts.tot_lbl)
        row_cursor += 2
    else:
        ws_overview.merge_range(row_cursor, 0, row_cursor, 7, "Không có sản phẩm trong phạm vi lọc.", fmts.notice_warn)
        ws_overview.set_row(row_cursor, 24)
        row_cursor += 2

    # Section 4: Table of Contents (TOC) with clickable hyperlinks
    ws_overview.merge_range(row_cursor, 0, row_cursor, 7, safe_excel_text("4. MỤC LỤC CÁC TRANG TÍNH TRONG TỆP"), fmts.section)
    ws_overview.set_row(row_cursor, 23)
    row_cursor += 1
    ws_overview.merge_range(
        row_cursor,
        0,
        row_cursor,
        7,
        safe_excel_text(
            "Lưu ý quan trọng: Các trang nhóm hàng hiển thị lại tập con của 'Danh mục sản phẩm' để tiện lọc và in theo ngành hàng — không cộng gộp số liệu giữa trang tổng và các trang nhóm."
        ),
        fmts.notice_teal,
    )
    ws_overview.set_row(row_cursor, 24)
    row_cursor += 1

    for idx, (sh_name, desc, cnt) in enumerate(toc_entries):
        z = idx % 2
        ws_overview.set_row(row_cursor, 22)
        ws_overview.write_number(row_cursor, 0, idx + 1, fmts.center[z])
        write_internal_sheet_link(ws_overview, row_cursor, 1, sh_name, sh_name, fmts.link)
        ws_overview.merge_range(row_cursor, 2, row_cursor, 6, safe_excel_text(desc), fmts.txt[z])
        if cnt is not None:
            ws_overview.write_number(row_cursor, 7, cnt, fmts.int_num[z])
        else:
            ws_overview.write_string(row_cursor, 7, "Tài liệu", fmts.center[z])
        row_cursor += 1

    ws_overview.print_area(0, 0, row_cursor, 7)
    apply_standard_print_setup(ws_overview, report_title=bundle.report_title, fit_tall=0)

    wb.close()
    return buf.getvalue()
