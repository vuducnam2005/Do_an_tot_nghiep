"""Unified XlsxWriter builder for all business reports, inventory exports, and advisor exports.

Replaces the bare-bones raw SpreadsheetML generator for all report exports so every workbook
shares Retail Signal branding, Vietnamese headers, accurate Excel types (VND numbers, real dates,
true percentage ratios 0.0% instead of x100 errors), standardized SP0001... codes, verified
offline product thumbnails, AutoFilter, Freeze Panes, and A4 Landscape print setup.
"""

from __future__ import annotations

from collections import OrderedDict
from datetime import date, datetime, timezone
import io
from typing import Any, Sequence

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.modules.analytics.reports_schemas import (
    ReportBranchProfitabilityRow,
    ReportDailyRevenueRow,
    ReportFilterState,
    ReportForecastRow,
    ReportInventoryRow,
    ReportMultiBranchRow,
    ReportPeriodRevenueRow,
    ReportPreviewResponse,
    ReportProductPerformanceRow,
    ReportStorePerformanceRow,
    ReportVarianceComparisonRow,
)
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
    format_date_vi,
    format_datetime_vn,
    map_margin_band_vi,
    map_product_status_vi,
    pct_points_to_excel_ratio,
    safe_excel_text,
    sanitize_sheet_name,
    write_internal_sheet_link,
)
from app.modules.analytics.xlsx_writer import WorkbookSheetSpec, XlsxCellValue
from app.modules.auth.schemas import AuthUserPublic

MAX_INVENTORY_CATEGORY_SHEETS = 20
MAX_INVENTORY_ROWS_FOR_CATEGORY_TABS = 2500


def _to_excel_dt(d: date) -> datetime:
    return datetime(d.year, d.month, d.day)


def _write_info_sheet(
    ws: Any,
    *,
    fmts: BrandWorkbookFormats,
    report_title: str,
    generated_text: str,
    full_report: ReportPreviewResponse,
    extra_sections: Sequence[tuple[str, Sequence[tuple[str, str]]]] = (),
) -> None:
    ws.merge_range(0, 0, 0, 2, safe_excel_text("THÔNG TIN BÁO CÁO & ĐỐI CHIẾU"), fmts.banner_title)
    ws.set_row(0, 30)
    ws.merge_range(
        1,
        0,
        1,
        2,
        safe_excel_text(f"Bán Lẻ Thông Minh  |  {report_title}  |  Xuất lúc {generated_text}"),
        fmts.banner_sub,
    )
    ws.set_row(1, 20)

    f = full_report.applied_filters
    period_str = (
        f"{format_date_vi(f.start_date)} – {format_date_vi(f.end_date)}"
        if (f.start_date or f.end_date)
        else "Toàn bộ kỳ dữ liệu khả dụng"
    )
    sections: list[tuple[str, Sequence[tuple[str, str]]]] = [
        (
            "1. Phạm vi & thông tin phiên dữ liệu",
            [
                ("Tên báo cáo", full_report.report_title),
                ("Hệ thống", "Bán Lẻ Thông Minh"),
                ("Kỳ lọc dữ liệu", period_str),
                ("Nhóm hàng / Danh mục", f.category or "Tất cả nhóm hàng"),
                ("Chi nhánh / Địa điểm", f.location or f.location_id or "Toàn phạm vi được phép"),
                ("Kênh bán hàng", f.channel or "Tất cả kênh bán"),
                ("Từ khóa / Mã sản phẩm lọc", f.q or f.product_id or "Không lọc"),
                ("Tổng số dòng kết xuất", f"{full_report.summary.total_rows:,}".replace(",", ".")),
                ("Thời điểm xuất tệp", generated_text),
                ("Thời điểm cập nhật nguồn dữ liệu", format_datetime_vn(full_report.updated_at)),
                ("Đơn vị tiền tệ", full_report.currency),
                ("Mã đối chiếu phiên dữ liệu", full_report.snapshot_token),
            ],
        ),
        (
            "2. Quy tắc số liệu, định dạng & làm tròn",
            [
                ("Định dạng tiền tệ & số lượng", "Các cột tiền (VND) và số lượng lưu đúng kiểu số nguyên để tính toán trực tiếp trên Excel; không lưu dạng chuỗi chữ."),
                ("Định dạng tỷ lệ phần trăm (%)", "Lưu dạng tỷ lệ chuẩn (ví dụ 0,2364 hiển thị 23,6%), tránh lỗi nhân 100 lần thành 2.364%."),
                ("Dữ liệu thiếu & số âm", "Các giá trị thiếu (ví dụ thiếu giá vốn hoặc kỳ trước bằng 0) để trống, không thay bằng số 0; số âm giữ nguyên dấu và ý nghĩa nghiệp vụ."),
                ("An toàn công thức", "Văn bản không tin cậy bắt đầu bằng '=', '+', '-', '@' được trung hòa thành văn bản an toàn, không ảnh hưởng tới các ô số hợp lệ."),
            ],
        ),
        *list(extra_sections),
    ]

    cur_r = 3
    for sec_title, rows_list in sections:
        ws.merge_range(cur_r, 0, cur_r, 2, safe_excel_text(sec_title), fmts.section)
        ws.set_row(cur_r, 24)
        cur_r += 1
        for i, (k, v) in enumerate(rows_list):
            z = i % 2
            ws.set_row(cur_r, estimate_wrapped_row_height([(k, 36.0), (v, 84.0)], min_height=22.0))
            ws.write_string(cur_r, 0, safe_excel_text(k), fmts.meta_key[z])
            ws.merge_range(cur_r, 1, cur_r, 2, safe_excel_text(v), fmts.meta_val[z])
            cur_r += 1
        cur_r += 1

    ws.set_column(0, 0, 38)
    ws.set_column(1, 2, 46)
    ws.freeze_panes(3, 0)
    apply_standard_print_setup(ws, report_title=f"Thông tin - {report_title}", fit_tall=0)


def _media_info_section(media_ctx: PreparedExcelMediaContext, total_unique_products: int) -> tuple[str, list[tuple[str, str]]]:
    missing = (
        media_ctx.missing_media_count
        + media_ctx.excluded_shared_pack_variant_count
        + media_ctx.corrupt_or_unreadable_count
    )
    summary = (
        f"{media_ctx.valid_embedded_count:,} / {total_unique_products:,} sản phẩm có ảnh đúng mã và quy cách được đặt sẵn trong tệp. "
        f"Chưa có ảnh riêng đúng quy cách: {missing:,} sản phẩm "
        f"({media_ctx.excluded_shared_pack_variant_count:,} biến thể đóng gói không dùng ảnh đơn vị lẻ thay thế, "
        f"{media_ctx.missing_media_count:,} chưa có ảnh, {media_ctx.corrupt_or_unreadable_count:,} tệp lỗi)."
    ).replace(",", ".")
    return (
        "3. Độ phủ ảnh sản phẩm",
        [
            ("Tình trạng ảnh sản phẩm", summary),
            ("Hiển thị ngoại tuyến", "Ảnh nằm sẵn trong tệp, xem được khi không có mạng và ẩn/hiện cùng dòng khi lọc."),
        ],
    )


def _render_inventory_report_xlsx(
    full_report: ReportPreviewResponse,
    *,
    media_ctx: PreparedExcelMediaContext,
    code_lookup: dict[str, str],
) -> bytes:
    """Render current_inventory report with Tổng quan, Tồn kho chi tiết (+ images), optional group sheets, and Thông tin báo cáo."""
    buf = io.BytesIO()
    wb = create_workbook(
        buf,
        title=full_report.report_title,
        subject="Báo cáo tồn kho hiện tại",
        snapshot_token=full_report.snapshot_token,
        data_classification=full_report.data_classification,
    )
    fmts = build_brand_formats(wb)
    used_names: set[str] = set()
    generated_text = format_datetime_vn(datetime.now(timezone.utc))

    inv_rows = [r for r in full_report.rows if isinstance(r, ReportInventoryRow)]

    ov_name = sanitize_sheet_name("Tổng quan", used_names)
    detail_name = sanitize_sheet_name("Tồn kho chi tiết", used_names)
    ws_ov = wb.add_worksheet(ov_name)
    ws_ov.hide_gridlines(2)
    ws_det = wb.add_worksheet(detail_name)

    def _display_code(r: ReportInventoryRow) -> str:
        return r.product_code or code_lookup.get(r.product_id) or r.product_id

    def _write_inv_table(
        ws: Any,
        *,
        banner_title: str,
        subtitle: str,
        rows_slice: list[ReportInventoryRow],
        is_group_slice: bool = False,
    ) -> None:
        cols: list[tuple[str, float, str]] = [
            ("STT", 6.5, "center"),
            ("Ảnh", DEFAULT_IMAGE_COL_WIDTH, "center"),
            ("Mã sản phẩm", 14.0, "center"),
            ("Tên sản phẩm", 40.0, "left"),
            ("Nhóm hàng", 22.0, "left"),
            ("Chi nhánh / Kho", 24.0, "left"),
            ("Đơn vị bán", 12.0, "center"),
            ("Ngày chốt tồn", 14.0, "center"),
            ("Số lượng tồn", 14.0, "right"),
            ("Ngưỡng bổ sung hàng", 16.0, "right"),
            ("Trạng thái tồn kho", 19.0, "center"),
            ("Trạng thái kinh doanh", 18.0, "center"),
        ]
        last_c = len(cols) - 1
        ws.merge_range(0, 0, 0, last_c, safe_excel_text(banner_title), fmts.banner_title)
        ws.set_row(0, 30)
        ws.merge_range(1, 0, 1, last_c, safe_excel_text(subtitle), fmts.banner_sub)
        ws.set_row(1, 20)

        if is_group_slice:
            write_internal_sheet_link(ws, 2, 0, ov_name, "← Tổng quan", fmts.back_link)
            ws.merge_range(
                2,
                1,
                2,
                last_c,
                safe_excel_text("Trang lát cắt theo nhóm hàng từ 'Tồn kho chi tiết' — không cộng trùng khi tổng hợp toàn hệ thống."),
                fmts.sub_banner,
            )
            ws.set_row(2, 22)
            hdr_r = 4
        else:
            hdr_r = 3

        ws.set_row(hdr_r, 30)
        for ci, (hl, cw, al) in enumerate(cols):
            ws.set_column(ci, ci, cw)
            th_f = fmts.th_left if al == "left" else (fmts.th_right if al == "right" else fmts.th_center)
            ws.write_string(hdr_r, ci, safe_excel_text(hl), th_f)

        d_start = hdr_r + 1
        if not rows_slice:
            ws.merge_range(d_start, 0, d_start, last_c, "Không có dữ liệu tồn kho phù hợp bộ lọc hiện tại.", fmts.notice_warn)
            ws.set_row(d_start, 26)
            ws.freeze_panes(d_start, 4)
            apply_standard_print_setup(ws, report_title=banner_title, header_row=hdr_r, fit_tall=1)
            return

        for idx, item in enumerate(rows_slice):
            r = d_start + idx
            z = idx % 2
            pcode = _display_code(item)
            thumb = media_ctx.get_for_product(external_product_id=item.product_id, product_code=pcode)
            ws.set_row(
                r,
                estimate_wrapped_row_height(
                    [(item.product_name, 40.0), (item.category, 22.0), (item.location, 24.0)],
                    has_image=(thumb is not None),
                    min_height=28.0,
                    image_min_height=DEFAULT_IMAGE_ROW_HEIGHT_PT,
                ),
            )
            ws.write_number(r, 0, idx + 1, fmts.center[z])
            write_product_image_cell(
                ws,
                r,
                1,
                thumb_entry=thumb,
                img_cell_fmt=fmts.img_cell[z],
                missing_img_fmt=fmts.missing_img[z],
            )
            ws.write_string(r, 2, safe_excel_text(pcode), fmts.code[z])
            ws.write_string(r, 3, safe_excel_text(item.product_name), fmts.txt[z])
            ws.write_string(r, 4, safe_excel_text(item.category), fmts.txt[z])
            ws.write_string(r, 5, safe_excel_text(item.location), fmts.txt[z])
            ws.write_string(r, 6, safe_excel_text(item.unit or "—"), fmts.center[z])
            if item.snapshot_date is not None:
                ws.write_datetime(r, 7, _to_excel_dt(item.snapshot_date), fmts.date[z])
            else:
                ws.write_blank(r, 7, None, fmts.date[z])
            ws.write_number(r, 8, int(item.quantity_on_hand), fmts.int_num[z])
            if item.reorder_level is not None:
                ws.write_number(r, 9, int(item.reorder_level), fmts.int_num[z])
            else:
                ws.write_blank(r, 9, None, fmts.int_num[z])

            st_stock_fmt = (
                fmts.status_danger
                if item.stock_status == "OUT_OF_STOCK"
                else (
                    fmts.status_warning
                    if item.stock_status in ("LOW_STOCK", "THRESHOLD_NOT_SET")
                    else fmts.status_success
                )
            )
            ws.write_string(r, 10, safe_excel_text(item.stock_status_label), st_stock_fmt)
            prod_st_fmt = fmts.status_success if item.product_status == "ACTIVE" else fmts.status_danger
            ws.write_string(r, 11, safe_excel_text(map_product_status_vi(item.product_status)), prod_st_fmt)

        d_end = d_start + len(rows_slice) - 1
        tot_r = d_end + 1
        ws.set_row(tot_r, 25)
        ws.write_string(tot_r, 0, "", fmts.tot_center)
        ws.write_string(tot_r, 1, "", fmts.tot_center)
        ws.write_string(tot_r, 2, "TỔNG", fmts.tot_center)
        ws.write_string(tot_r, 3, f"Tổng {len(rows_slice):,} dòng tồn kho".replace(",", "."), fmts.tot_lbl)
        for ci in range(4, 8):
            ws.write_string(tot_r, ci, "", fmts.tot_lbl)
        ws.write_formula(
            tot_r,
            8,
            f"=SUM(I{d_start + 1}:I{d_end + 1})",
            fmts.tot_int,
            sum(int(x.quantity_on_hand) for x in rows_slice),
        )
        for ci in range(9, last_c + 1):
            ws.write_string(tot_r, ci, "", fmts.tot_lbl)

        ws.autofilter(hdr_r, 0, d_end, last_c)
        ws.conditional_format(d_start, 8, d_end, 8, {"type": "cell", "criteria": "<=", "value": 0, "format": fmts.cf_neg})
        ws.freeze_panes(d_start, 4)
        apply_standard_print_setup(ws, report_title=banner_title, header_row=hdr_r, fit_tall=0)

    # Sort inventory rows stably by Nhóm hàng -> Mã SP -> Chi nhánh
    inv_rows_sorted = sorted(
        inv_rows,
        key=lambda x: (
            x.category.casefold(),
            len(_display_code(x)),
            _display_code(x),
            x.location.casefold(),
        ),
    )

    _write_inv_table(
        ws_det,
        banner_title="BÁO CÁO TỒN KHO CHI TIẾT THEO CHI NHÁNH & KHO",
        subtitle=f"Bán Lẻ Thông Minh  |  Tổng {len(inv_rows_sorted):,} dòng tồn  |  Xuất lúc: {generated_text}".replace(",", "."),
        rows_slice=inv_rows_sorted,
        is_group_slice=False,
    )

    grouped: OrderedDict[str, list[ReportInventoryRow]] = OrderedDict()
    for row in inv_rows_sorted:
        grouped.setdefault(row.category, []).append(row)

    toc_links: list[tuple[str, str, int | None]] = [
        (detail_name, f"Toàn bộ {len(inv_rows_sorted):,} dòng tồn kho trong phạm vi lọc".replace(",", "."), len(inv_rows_sorted))
    ]
    group_sheet_links: dict[str, str] = {}
    if len(grouped) >= 2 and len(inv_rows_sorted) <= MAX_INVENTORY_ROWS_FOR_CATEGORY_TABS:
        group_items = list(grouped.items())[:MAX_INVENTORY_CATEGORY_SHEETS]
        for g_name, g_rows in group_items:
            sh_name = sanitize_sheet_name(g_name, used_names, fallback="Nhóm hàng")
            ws_g = wb.add_worksheet(sh_name)
            _write_inv_table(
                ws_g,
                banner_title=f"TỒN KHO NHÓM HÀNG: {g_name.upper()}",
                subtitle=f"{len(g_rows):,} dòng tồn kho  |  Xuất lúc: {generated_text}".replace(",", "."),
                rows_slice=g_rows,
                is_group_slice=True,
            )
            group_sheet_links[g_name] = sh_name
            toc_links.append((sh_name, f"Lát cắt tồn kho nhóm {g_name} (không cộng trùng với trang chi tiết)", len(g_rows)))

    info_name = sanitize_sheet_name("Thông tin báo cáo", used_names)
    ws_info = wb.add_worksheet(info_name)
    unique_pids = {r.product_id for r in inv_rows_sorted}
    _write_info_sheet(
        ws_info,
        fmts=fmts,
        report_title=full_report.report_title,
        generated_text=generated_text,
        full_report=full_report,
        extra_sections=[_media_info_section(media_ctx, len(unique_pids))],
    )
    toc_links.append((info_name, "Phạm vi, độ phủ ảnh, định nghĩa chỉ số tồn kho và giới hạn dữ liệu", None))

    # Populate Tổng quan
    for ci, cw in enumerate([6, 26, 14, 15, 14, 14, 22]):
        ws_ov.set_column(ci, ci, cw)
    ws_ov.merge_range(0, 0, 0, 6, safe_excel_text("BÁN LẺ THÔNG MINH · TỔNG QUAN TỒN KHO HIỆN TẠI"), fmts.banner_title)
    ws_ov.set_row(0, 32)
    ws_ov.merge_range(
        1,
        0,
        1,
        6,
        safe_excel_text(f"Phạm vi: {full_report.applied_filters.location or 'Toàn phạm vi được phép'}  |  Xuất lúc: {generated_text}"),
        fmts.banner_sub,
    )
    ws_ov.set_row(1, 20)

    ws_ov.merge_range(3, 0, 3, 6, safe_excel_text("1. CHỈ SỐ TỒN KHO CHÍNH"), fmts.section)
    ws_ov.set_row(3, 23)
    s = full_report.summary
    ws_ov.set_row(5, 20)
    ws_ov.set_row(6, 28)
    ws_ov.set_row(7, 23)
    kpis = [
        (0, 1, True, "TỔNG SỐ LƯỢNG TỒN", int(s.total_quantity_on_hand or 0), f"{len(unique_pids):,} mặt hàng · {len(inv_rows_sorted):,} dòng kho".replace(",", ".")),
        (2, 3, False, "HẾT HÀNG / SẮP HẾT", int((s.out_of_stock_rows or 0) + (s.low_stock_rows or 0)), f"{s.out_of_stock_rows or 0} hết hàng · {s.low_stock_rows or 0} sắp hết"),
        (4, 6, False, "ĐỘ PHỦ ẢNH ĐÚNG QUY CÁCH", f"{media_ctx.valid_embedded_count}/{len(unique_pids)} mặt hàng", "Chỉ dùng ảnh khớp đúng quy cách"),
    ]
    for c0, c1, hero, lbl, val, sub in kpis:
        ws_ov.merge_range(5, c0, 5, c1, safe_excel_text(lbl), fmts.kpi_lbl_hero if hero else fmts.kpi_lbl)
        if isinstance(val, int):
            ws_ov.merge_range(6, c0, 6, c1, val, fmts.kpi_val_hero if hero else fmts.kpi_val_int)
        else:
            ws_ov.merge_range(6, c0, 6, c1, safe_excel_text(val), fmts.kpi_val_txt)
        ws_ov.merge_range(7, c0, 7, c1, safe_excel_text(sub), fmts.kpi_sub_hero if hero else fmts.kpi_sub)

    cur_r = 9
    ws_ov.merge_range(cur_r, 0, cur_r, 6, safe_excel_text("2. THỐNG KÊ TỒN KHO THEO NHÓM HÀNG"), fmts.section)
    ws_ov.set_row(cur_r, 23)
    cur_r += 1
    ws_ov.set_row(cur_r, 26)
    for ci, (hl, al) in enumerate([
        ("STT", "center"),
        ("Nhóm hàng", "left"),
        ("Số dòng kho", "right"),
        ("Tổng SL tồn", "right"),
        ("Hết hàng", "right"),
        ("Sắp hết", "right"),
        ("Trang chi tiết", "left"),
    ]):
        th_f = fmts.th_left if al == "left" else (fmts.th_right if al == "right" else fmts.th_center)
        ws_ov.write_string(cur_r, ci, safe_excel_text(hl), th_f)
    cur_r += 1

    g_start = cur_r
    for gi, (g_name, g_rows) in enumerate(grouped.items()):
        z = gi % 2
        ws_ov.set_row(cur_r, 22)
        ws_ov.write_number(cur_r, 0, gi + 1, fmts.center[z])
        ws_ov.write_string(cur_r, 1, safe_excel_text(g_name), fmts.txt_bold[z])
        ws_ov.write_number(cur_r, 2, len(g_rows), fmts.int_num[z])
        ws_ov.write_number(cur_r, 3, sum(int(x.quantity_on_hand) for x in g_rows), fmts.int_num[z])
        ws_ov.write_number(cur_r, 4, sum(1 for x in g_rows if x.stock_status == "OUT_OF_STOCK"), fmts.int_num[z])
        ws_ov.write_number(cur_r, 5, sum(1 for x in g_rows if x.stock_status == "LOW_STOCK"), fmts.int_num[z])
        tgt = group_sheet_links.get(g_name) or detail_name
        write_internal_sheet_link(ws_ov, cur_r, 6, tgt, f"Mở '{tgt}'", fmts.link)
        cur_r += 1

    if grouped:
        g_end = cur_r - 1
        ws_ov.set_row(cur_r, 24)
        ws_ov.write_string(cur_r, 0, "", fmts.tot_center)
        ws_ov.write_string(cur_r, 1, "Tổng cộng toàn phạm vi", fmts.tot_lbl)
        ws_ov.write_formula(cur_r, 2, f"=SUM(C{g_start + 1}:C{g_end + 1})", fmts.tot_int, len(inv_rows_sorted))
        ws_ov.write_formula(cur_r, 3, f"=SUM(D{g_start + 1}:D{g_end + 1})", fmts.tot_int, sum(int(x.quantity_on_hand) for x in inv_rows_sorted))
        ws_ov.write_formula(cur_r, 4, f"=SUM(E{g_start + 1}:E{g_end + 1})", fmts.tot_int, sum(1 for x in inv_rows_sorted if x.stock_status == "OUT_OF_STOCK"))
        ws_ov.write_formula(cur_r, 5, f"=SUM(F{g_start + 1}:F{g_end + 1})", fmts.tot_int, sum(1 for x in inv_rows_sorted if x.stock_status == "LOW_STOCK"))
        ws_ov.write_string(cur_r, 6, "Khớp 100% trang chi tiết", fmts.tot_lbl)
        cur_r += 2

    ws_ov.merge_range(cur_r, 0, cur_r, 6, safe_excel_text("3. MỤC LỤC TRANG TÍNH"), fmts.section)
    ws_ov.set_row(cur_r, 23)
    cur_r += 1
    for i, (sh_n, desc, cnt) in enumerate(toc_links):
        z = i % 2
        ws_ov.set_row(cur_r, 22)
        ws_ov.write_number(cur_r, 0, i + 1, fmts.center[z])
        write_internal_sheet_link(ws_ov, cur_r, 1, sh_n, sh_n, fmts.link)
        ws_ov.merge_range(cur_r, 2, cur_r, 5, safe_excel_text(desc), fmts.txt[z])
        if cnt is not None:
            ws_ov.write_number(cur_r, 6, cnt, fmts.int_num[z])
        else:
            ws_ov.write_string(cur_r, 6, "Tài liệu", fmts.center[z])
        cur_r += 1

    ws_ov.print_area(0, 0, cur_r, 6)
    apply_standard_print_setup(ws_ov, report_title=full_report.report_title, fit_tall=0)
    wb.close()
    return buf.getvalue()


def _render_product_performance_xlsx(
    full_report: ReportPreviewResponse,
    *,
    media_ctx: PreparedExcelMediaContext,
    code_lookup: dict[str, str],
) -> bytes:
    buf = io.BytesIO()
    wb = create_workbook(
        buf,
        title=full_report.report_title,
        subject="Báo cáo hiệu quả sản phẩm",
        snapshot_token=full_report.snapshot_token,
        data_classification=full_report.data_classification,
    )
    fmts = build_brand_formats(wb)
    used_names: set[str] = set()
    generated_text = format_datetime_vn(datetime.now(timezone.utc))

    prod_rows = [r for r in full_report.rows if isinstance(r, ReportProductPerformanceRow)]
    sh_data = sanitize_sheet_name("Hiệu quả sản phẩm", used_names)
    sh_info = sanitize_sheet_name("Thông tin báo cáo", used_names)
    ws = wb.add_worksheet(sh_data)
    ws_info = wb.add_worksheet(sh_info)

    cols = [
        ("Hạng", 7.0, "center"),
        ("Ảnh", DEFAULT_IMAGE_COL_WIDTH, "center"),
        ("Mã sản phẩm", 14.0, "center"),
        ("Tên sản phẩm", 42.0, "left"),
        ("Nhóm hàng", 22.0, "left"),
        ("Số lượng bán", 14.5, "right"),
        ("Doanh thu (VND)", 19.0, "right"),
        ("Tỷ trọng doanh thu", 16.5, "right"),
        ("Số đơn có sản phẩm", 16.5, "right"),
    ]
    last_c = len(cols) - 1
    ws.merge_range(0, 0, 0, last_c, safe_excel_text("BÁO CÁO HIỆU QUẢ KINH DOANH THEO SẢN PHẨM"), fmts.banner_title)
    ws.set_row(0, 30)
    ws.merge_range(
        1,
        0,
        1,
        last_c,
        safe_excel_text(
            f"Bán Lẻ Thông Minh  |  {len(prod_rows):,} sản phẩm  |  Xuất lúc: {generated_text}  |  Lưu ý: Không cộng dồn cột Số đơn có sản phẩm."
        ).replace(",", "."),
        fmts.banner_sub,
    )
    ws.set_row(1, 20)

    hdr_r = 3
    ws.set_row(hdr_r, 30)
    for ci, (hl, cw, al) in enumerate(cols):
        ws.set_column(ci, ci, cw)
        th_f = fmts.th_left if al == "left" else (fmts.th_right if al == "right" else fmts.th_center)
        ws.write_string(hdr_r, ci, safe_excel_text(hl), th_f)

    d_start = hdr_r + 1
    total_rev = sum(int(x.revenue) for x in prod_rows)
    if prod_rows:
        d_end = d_start + len(prod_rows) - 1
        tot_r = d_end + 1
        for i, item in enumerate(prod_rows):
            r = d_start + i
            z = i % 2
            pcode = item.product_code or code_lookup.get(item.product_id) or item.product_id
            thumb = media_ctx.get_for_product(external_product_id=item.product_id, product_code=pcode)
            ws.set_row(
                r,
                estimate_wrapped_row_height(
                    [(item.product_name, 42.0), (item.category, 22.0)],
                    has_image=(thumb is not None),
                    min_height=28.0,
                    image_min_height=DEFAULT_IMAGE_ROW_HEIGHT_PT,
                ),
            )
            ws.write_number(r, 0, int(item.rank), fmts.center[z])
            write_product_image_cell(ws, r, 1, thumb_entry=thumb, img_cell_fmt=fmts.img_cell[z], missing_img_fmt=fmts.missing_img[z])
            ws.write_string(r, 2, safe_excel_text(pcode), fmts.code[z])
            ws.write_string(r, 3, safe_excel_text(item.product_name), fmts.txt[z])
            ws.write_string(r, 4, safe_excel_text(item.category), fmts.txt[z])
            ws.write_number(r, 5, int(item.units_sold), fmts.int_num[z])
            ws.write_number(r, 6, int(item.revenue), fmts.vnd[z])
            share_r = round(item.revenue / total_rev, 6) if total_rev > 0 else 0.0
            ws.write_formula(r, 7, f"=IFERROR(G{r + 1}/$G${tot_r + 1},0)", fmts.pct[z], share_r)
            ws.write_number(r, 8, int(item.distinct_orders), fmts.int_num[z])

        ws.set_row(tot_r, 25)
        ws.write_string(tot_r, 0, "", fmts.tot_center)
        ws.write_string(tot_r, 1, "", fmts.tot_center)
        ws.write_string(tot_r, 2, "TỔNG", fmts.tot_center)
        ws.write_string(tot_r, 3, f"Tổng {len(prod_rows):,} mặt hàng phát sinh doanh thu".replace(",", "."), fmts.tot_lbl)
        ws.write_string(tot_r, 4, "", fmts.tot_lbl)
        ws.write_formula(tot_r, 5, f"=SUM(F{d_start + 1}:F{d_end + 1})", fmts.tot_int, sum(int(x.units_sold) for x in prod_rows))
        ws.write_formula(tot_r, 6, f"=SUM(G{d_start + 1}:G{d_end + 1})", fmts.tot_vnd, total_rev)
        ws.write_formula(tot_r, 7, f"=SUM(H{d_start + 1}:H{d_end + 1})", fmts.tot_pct, 1.0 if total_rev > 0 else 0.0)
        ws.write_string(tot_r, 8, "Không cộng dồn", fmts.tot_center)
        ws.autofilter(hdr_r, 0, d_end, last_c)
        # Native horizontal bar chart for Top 12 products by revenue
        top_n = min(len(prod_rows), 12)
        if top_n >= 1:
            sh_chart = sanitize_sheet_name("Biểu đồ Top sản phẩm", used_names)
            ws_ch = wb.add_worksheet(sh_chart)
            ws_ch.hide_gridlines(2)
            ws_ch.merge_range(0, 0, 0, 9, safe_excel_text("BIỂU ĐỒ SẢN PHẨM CÓ DOANH THU CAO NHẤT"), fmts.banner_title)
            ws_ch.set_row(0, 30)
            ws_ch.merge_range(
                1,
                0,
                1,
                9,
                safe_excel_text(f"Bán Lẻ Thông Minh  |  Top {top_n} / {len(prod_rows):,} sản phẩm  |  Xuất lúc: {generated_text}").replace(",", "."),
                fmts.banner_sub,
            )
            ws_ch.set_row(1, 20)
            chart = wb.add_chart({"type": "bar"})
            chart.add_series(
                {
                    "name": "Doanh thu (VND)",
                    "categories": [sh_data, d_start, 3, d_start + top_n - 1, 3],
                    "values": [sh_data, d_start, 6, d_start + top_n - 1, 6],
                    "fill": {"color": "#2457D6"},
                    "border": {"none": True},
                }
            )
            chart.set_title({"name": f"Top {top_n} sản phẩm theo doanh thu (VND)", "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": "#102A43"}})
            chart.set_legend({"none": True})
            chart.set_x_axis({"num_format": "#,##0", "major_gridlines": {"visible": True, "line": {"color": "#DCE5EF", "dash_type": "dash"}}})
            chart.set_y_axis({"reverse": True})
            chart.set_size({"width": 820, "height": max(340, top_n * 30 + 80)})
            ws_ch.insert_chart("A4", chart)
            apply_standard_print_setup(ws_ch, report_title=f"Biểu đồ - {full_report.report_title}", fit_tall=1)
    else:
        ws.merge_range(d_start, 0, d_start, last_c, "Không có sản phẩm phát sinh doanh thu trong kỳ lọc.", fmts.notice_warn)
        ws.set_row(d_start, 26)

    ws.freeze_panes(d_start, 4)
    apply_standard_print_setup(ws, report_title=full_report.report_title, header_row=hdr_r, fit_tall=0)

    _write_info_sheet(
        ws_info,
        fmts=fmts,
        report_title=full_report.report_title,
        generated_text=generated_text,
        full_report=full_report,
        extra_sections=[_media_info_section(media_ctx, len({r.product_id for r in prod_rows}))],
    )
    wb.close()
    return buf.getvalue()


def _render_branch_profitability_xlsx(
    full_report: ReportPreviewResponse,
    *,
    media_ctx: PreparedExcelMediaContext,
    code_lookup: dict[str, str],
) -> bytes:
    buf = io.BytesIO()
    wb = create_workbook(
        buf,
        title=full_report.report_title,
        subject="Báo cáo lợi nhuận theo sản phẩm và chi nhánh",
        snapshot_token=full_report.snapshot_token,
        data_classification=full_report.data_classification,
    )
    fmts = build_brand_formats(wb)
    used_names: set[str] = set()
    generated_text = format_datetime_vn(datetime.now(timezone.utc))

    bp_rows = [r for r in full_report.rows if isinstance(r, ReportBranchProfitabilityRow)]
    sh_data = sanitize_sheet_name("Lợi nhuận theo chi nhánh", used_names)
    sh_info = sanitize_sheet_name("Thông tin báo cáo", used_names)
    ws = wb.add_worksheet(sh_data)
    ws_info = wb.add_worksheet(sh_info)

    cols = [
        ("Hạng", 7.0, "center"),
        ("Ảnh", DEFAULT_IMAGE_COL_WIDTH, "center"),
        ("Chi nhánh", 23.0, "left"),
        ("Mã sản phẩm", 14.0, "center"),
        ("Tên sản phẩm", 38.0, "left"),
        ("Nhóm hàng", 20.0, "left"),
        ("Số lượng bán", 13.5, "right"),
        ("Giá bán TB (VND)", 16.5, "right"),
        ("Giá vốn TB (VND)", 16.5, "right"),
        ("Doanh thu (VND)", 18.0, "right"),
        ("Tổng giá vốn (VND)", 18.0, "right"),
        ("Lợi nhuận gộp (VND)", 18.5, "right"),
        ("Biên lãi gộp", 14.0, "right"),
        ("Phân loại biên", 18.0, "center"),
        ("Nguồn tính giá vốn", 24.0, "left"),
    ]
    last_c = len(cols) - 1
    ws.merge_range(0, 0, 0, last_c, safe_excel_text("BÁO CÁO LỢI NHUẬN GỘP THEO SẢN PHẨM & CHI NHÁNH"), fmts.banner_title)
    ws.set_row(0, 30)
    ws.merge_range(
        1,
        0,
        1,
        last_c,
        safe_excel_text(f"Bán Lẻ Thông Minh  |  {len(bp_rows):,} dòng chi nhánh × sản phẩm  |  Xuất lúc: {generated_text}").replace(",", "."),
        fmts.banner_sub,
    )
    ws.set_row(1, 20)

    hdr_r = 3
    ws.set_row(hdr_r, 30)
    for ci, (hl, cw, al) in enumerate(cols):
        ws.set_column(ci, ci, cw)
        th_f = fmts.th_left if al == "left" else (fmts.th_right if al == "right" else fmts.th_center)
        ws.write_string(hdr_r, ci, safe_excel_text(hl), th_f)

    d_start = hdr_r + 1
    if bp_rows:
        d_end = d_start + len(bp_rows) - 1
        tot_r = d_end + 1
        for i, item in enumerate(bp_rows):
            r = d_start + i
            z = i % 2
            pcode = item.product_code or code_lookup.get(item.product_id) or item.product_id
            thumb = media_ctx.get_for_product(external_product_id=item.product_id, product_code=pcode)
            ws.set_row(
                r,
                estimate_wrapped_row_height(
                    [(item.product_name, 38.0), (item.location_name, 23.0), (item.cost_basis_source, 24.0)],
                    has_image=(thumb is not None),
                    min_height=28.0,
                    image_min_height=DEFAULT_IMAGE_ROW_HEIGHT_PT,
                ),
            )
            ws.write_number(r, 0, int(item.rank), fmts.center[z])
            write_product_image_cell(ws, r, 1, thumb_entry=thumb, img_cell_fmt=fmts.img_cell[z], missing_img_fmt=fmts.missing_img[z])
            ws.write_string(r, 2, safe_excel_text(item.location_name), fmts.txt[z])
            ws.write_string(r, 3, safe_excel_text(pcode), fmts.code[z])
            ws.write_string(r, 4, safe_excel_text(item.product_name), fmts.txt[z])
            ws.write_string(r, 5, safe_excel_text(item.category), fmts.txt[z])
            ws.write_number(r, 6, int(item.quantity_sold), fmts.int_num[z])
            if item.avg_selling_price is not None:
                ws.write_number(r, 7, int(item.avg_selling_price), fmts.vnd[z])
            else:
                ws.write_blank(r, 7, None, fmts.vnd[z])
            if item.avg_cost_price is not None:
                ws.write_number(r, 8, int(item.avg_cost_price), fmts.vnd[z])
            else:
                ws.write_blank(r, 8, None, fmts.vnd[z])
            ws.write_number(r, 9, int(item.revenue), fmts.vnd[z])
            if item.cogs is not None:
                ws.write_number(r, 10, int(item.cogs), fmts.vnd[z])
            else:
                ws.write_blank(r, 10, None, fmts.vnd[z])
            if item.gross_profit is not None:
                ws.write_number(r, 11, int(item.gross_profit), fmts.vnd[z])
            else:
                ws.write_blank(r, 11, None, fmts.vnd[z])
            m_ratio = pct_points_to_excel_ratio(item.gross_margin_pct)
            if m_ratio is not None:
                ws.write_number(r, 12, m_ratio, fmts.pct[z])
            else:
                ws.write_blank(r, 12, None, fmts.pct[z])
            band_fmt = (
                fmts.status_danger
                if item.margin_band == "LOSS"
                else (
                    fmts.status_warning
                    if item.margin_band in ("LOW_MARGIN", "MISSING_COST")
                    else fmts.status_success
                )
            )
            ws.write_string(r, 13, safe_excel_text(map_margin_band_vi(item.margin_band)), band_fmt)
            ws.write_string(r, 14, safe_excel_text(item.cost_basis_source), fmts.txt[z])

        ws.set_row(tot_r, 25)
        ws.write_string(tot_r, 0, "", fmts.tot_center)
        ws.write_string(tot_r, 1, "", fmts.tot_center)
        ws.write_string(tot_r, 2, "TỔNG", fmts.tot_lbl)
        ws.write_string(tot_r, 3, "", fmts.tot_center)
        ws.write_string(tot_r, 4, f"Tổng {len(bp_rows):,} dòng".replace(",", "."), fmts.tot_lbl)
        ws.write_string(tot_r, 5, "", fmts.tot_lbl)
        ws.write_formula(tot_r, 6, f"=SUM(G{d_start + 1}:G{d_end + 1})", fmts.tot_int, sum(int(x.quantity_sold) for x in bp_rows))
        ws.write_blank(tot_r, 7, None, fmts.tot_vnd)
        ws.write_blank(tot_r, 8, None, fmts.tot_vnd)
        ws.write_formula(tot_r, 9, f"=SUM(J{d_start + 1}:J{d_end + 1})", fmts.tot_vnd, sum(int(x.revenue) for x in bp_rows))
        cogs_items = [int(x.cogs) for x in bp_rows if x.cogs is not None]
        gp_items = [int(x.gross_profit) for x in bp_rows if x.gross_profit is not None]
        if cogs_items and gp_items:
            ws.write_formula(tot_r, 10, f"=SUM(K{d_start + 1}:K{d_end + 1})", fmts.tot_vnd, sum(cogs_items))
            ws.write_formula(tot_r, 11, f"=SUM(L{d_start + 1}:L{d_end + 1})", fmts.tot_vnd, sum(gp_items))
            tot_m_ratio = pct_points_to_excel_ratio(full_report.summary.gross_margin_pct)
            if tot_m_ratio is not None:
                ws.write_number(tot_r, 12, tot_m_ratio, fmts.tot_pct)
            else:
                ws.write_blank(tot_r, 12, None, fmts.tot_pct)
        else:
            ws.write_blank(tot_r, 10, None, fmts.tot_vnd)
            ws.write_blank(tot_r, 11, None, fmts.tot_vnd)
            ws.write_blank(tot_r, 12, None, fmts.tot_pct)
        ws.write_string(tot_r, 13, "", fmts.tot_lbl)
        ws.write_string(tot_r, 14, "", fmts.tot_lbl)

        ws.autofilter(hdr_r, 0, d_end, last_c)
        ws.conditional_format(d_start, 11, d_end, 11, {"type": "cell", "criteria": "<", "value": 0, "format": fmts.cf_neg})
        ws.conditional_format(d_start, 12, d_end, 12, {"type": "cell", "criteria": "<", "value": 0, "format": fmts.cf_neg})
        ws.conditional_format(d_start, 12, d_end, 12, {"type": "cell", "criteria": "between", "minimum": 0, "maximum": 0.1, "format": fmts.cf_warn})
        # Native clustered bar chart for Top 12 product-branch rows (Revenue vs Gross Profit)
        top_n = min(len(bp_rows), 12)
        if top_n >= 1:
            sh_chart = sanitize_sheet_name("Biểu đồ lợi nhuận", used_names)
            ws_ch = wb.add_worksheet(sh_chart)
            ws_ch.hide_gridlines(2)
            ws_ch.merge_range(0, 0, 0, 9, safe_excel_text("BIỂU ĐỒ DOANH THU & LỢI NHUẬN GỘP CÁC SẢN PHẨM DẪN ĐẦU"), fmts.banner_title)
            ws_ch.set_row(0, 30)
            ws_ch.merge_range(
                1,
                0,
                1,
                9,
                safe_excel_text(f"Bán Lẻ Thông Minh  |  Top {top_n} / {len(bp_rows):,} dòng chi nhánh × sản phẩm  |  Xuất lúc: {generated_text}").replace(",", "."),
                fmts.banner_sub,
            )
            ws_ch.set_row(1, 20)
            chart = wb.add_chart({"type": "bar"})
            chart.add_series(
                {
                    "name": "Doanh thu (VND)",
                    "categories": [sh_data, d_start, 4, d_start + top_n - 1, 4],
                    "values": [sh_data, d_start, 9, d_start + top_n - 1, 9],
                    "fill": {"color": "#2457D6"},
                }
            )
            chart.add_series(
                {
                    "name": "Lợi nhuận gộp (VND)",
                    "categories": [sh_data, d_start, 4, d_start + top_n - 1, 4],
                    "values": [sh_data, d_start, 11, d_start + top_n - 1, 11],
                    "fill": {"color": "#0F766E"},
                }
            )
            chart.set_title({"name": f"Top {top_n} dòng sản phẩm — Doanh thu & Lợi nhuận gộp (VND)", "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": "#102A43"}})
            chart.set_legend({"position": "bottom"})
            chart.set_x_axis({"num_format": "#,##0", "major_gridlines": {"visible": True, "line": {"color": "#DCE5EF", "dash_type": "dash"}}})
            chart.set_y_axis({"reverse": True})
            chart.set_size({"width": 840, "height": max(360, top_n * 32 + 90)})
            ws_ch.insert_chart("A4", chart)
            apply_standard_print_setup(ws_ch, report_title=f"Biểu đồ - {full_report.report_title}", fit_tall=1)
    else:
        ws.merge_range(d_start, 0, d_start, last_c, "Không có dữ liệu lợi nhuận phù hợp bộ lọc.", fmts.notice_warn)
        ws.set_row(d_start, 26)

    ws.freeze_panes(d_start, 5)
    apply_standard_print_setup(ws, report_title=full_report.report_title, header_row=hdr_r, fit_tall=0)

    _write_info_sheet(
        ws_info,
        fmts=fmts,
        report_title=full_report.report_title,
        generated_text=generated_text,
        full_report=full_report,
        extra_sections=[_media_info_section(media_ctx, len({r.product_id for r in bp_rows}))],
    )
    wb.close()
    return buf.getvalue()


def render_multi_branch_xlsx_with_xlsxwriter(
    sheets: Sequence[WorkbookSheetSpec],
    *,
    report_title: str,
    snapshot_token: str,
    data_classification: str,
) -> bytes:
    """Render the 3-sheet multi-branch consolidated workbook via XlsxWriter preserving exact tab names."""
    buf = io.BytesIO()
    wb = create_workbook(
        buf,
        title=report_title,
        subject="Báo cáo tổng hợp đa chi nhánh",
        snapshot_token=snapshot_token,
        data_classification=data_classification,
    )
    fmts = build_brand_formats(wb)
    used_names: set[str] = set()
    generated_text = format_datetime_vn(datetime.now(timezone.utc))

    ws_by_name: dict[str, tuple[Any, WorkbookSheetSpec, int, list[str]]] = {}
    for spec in sheets:
        sh_name = sanitize_sheet_name(spec.title, used_names)
        ws = wb.add_worksheet(sh_name)
        headers = list(spec.headers)
        last_c = max(len(headers) - 1, 1)

        banner_c = max(last_c, 7)  # the two-column summary would cut its own title
        ws.merge_range(0, 0, 0, banner_c, safe_excel_text(f"{report_title.upper()} — {sh_name}"), fmts.banner_title)
        ws.set_row(0, 28)
        ws.merge_range(1, 0, 1, banner_c, safe_excel_text(f"Bán Lẻ Thông Minh  |  Xuất lúc: {generated_text}"), fmts.banner_sub)
        ws.set_row(1, 20)

        hdr_r = 3
        ws.set_row(hdr_r, 28)
        col_widths: list[float] = []
        pct_cols: set[int] = set()
        delta_cols: set[int] = set()
        code_cols: set[int] = set()
        date_cols: set[int] = set()
        profit_cols: set[int] = set()
        for ci, h in enumerate(headers):
            hl = str(h)
            h_low = hl.casefold()
            is_pct = "(%)" in hl or "biên" in h_low or "tỷ trọng" in h_low or "tăng trưởng" in h_low or "độ phủ" in h_low
            is_delta = "chênh lệch" in h_low or "tăng trưởng" in h_low
            is_profit = "lợi nhuận gộp" in h_low or "biên lợi nhuận" in h_low
            is_code = "mã" in h_low
            is_date = h_low in ("ngày", "từ ngày", "đến ngày")
            if is_pct:
                pct_cols.add(ci)
            if is_delta:
                delta_cols.add(ci)
            if is_profit:
                profit_cols.add(ci)
            if is_code:
                code_cols.add(ci)
            if is_date:
                date_cols.add(ci)
            is_num_hdr = (not is_date) and any(k in h_low for k in ("vnd", "số ", "sản lượng", "hạng", "giá", "doanh thu", "lợi nhuận", "(%)"))
            th_f = fmts.th_right if is_num_hdr else (fmts.th_center if (is_code or is_date) else fmts.th_left)
            ws.write_string(hdr_r, ci, safe_excel_text(hl), th_f)
            w = 44.0 if "chỉ tiêu" in h_low else 40.0 if h_low == "giá trị" else 34.0 if "tên chi nhánh" in h_low else (14.5 if is_date else (22.0 if "trạng thái" in h_low else max(15.0, min(26.0, len(hl) + 4.0))))
            col_widths.append(w)

        d_start = hdr_r + 1
        for i, row_vals in enumerate(spec.rows):
            r = d_start + i
            z = i % 2
            texts_for_h: list[tuple[str | None, float]] = []
            for ci in range(len(headers)):
                val = row_vals[ci] if ci < len(row_vals) else None
                is_summary_pct_row = (
                    sh_name == "Tổng hợp chuỗi"
                    and ci == 1
                    and len(row_vals) >= 1
                    and "(%)" in str(row_vals[0] or "")
                )
                if val is None or val == "":
                    ws.write_blank(r, ci, None, fmts.txt[z])
                elif ci in date_cols and isinstance(val, str):
                    try:
                        parsed_d = date.fromisoformat(val[:10])
                        ws.write_datetime(r, ci, _to_excel_dt(parsed_d), fmts.date[z])
                    except ValueError:
                        ws.write_string(r, ci, safe_excel_text(val), fmts.center[z])
                elif isinstance(val, bool):
                    ws.write_string(r, ci, "Có" if val else "Không", fmts.center[z])
                elif isinstance(val, (int, float)) and (ci in pct_cols or is_summary_pct_row):
                    ratio = pct_points_to_excel_ratio(val)
                    if ratio is not None:
                        ws.write_number(r, ci, ratio, fmts.spct[z] if ci in delta_cols else fmts.pct[z])
                    else:
                        ws.write_blank(r, ci, None, fmts.pct[z])
                elif isinstance(val, int):
                    is_money = "vnd" in f"{headers[ci]} {row_vals[0] if sh_name == 'Tổng hợp chuỗi' else ''}".casefold()
                    number = fmts.delta if ci in delta_cols else fmts.vnd if is_money else fmts.int_num
                    ws.write_number(r, ci, val, number[z])
                elif isinstance(val, float):
                    ws.write_number(r, ci, val, fmts.dec2[z])
                elif isinstance(val, date) and not isinstance(val, datetime):
                    ws.write_datetime(r, ci, _to_excel_dt(val), fmts.date[z])
                else:
                    s_val = safe_excel_text(val)
                    if ci in code_cols:
                        ws.write_string(r, ci, s_val, fmts.code[z])
                    else:
                        ws.write_string(r, ci, s_val, fmts.txt[z])
                    texts_for_h.append((s_val, col_widths[ci]))
            ws.set_row(r, estimate_wrapped_row_height(texts_for_h, min_height=22.0))

        for ci, cw in enumerate(col_widths):
            ws.set_column(ci, ci, cw)
        if spec.rows and sh_name != "Tổng hợp chuỗi":
            d_end = d_start + len(spec.rows) - 1
            ws.autofilter(hdr_r, 0, d_end, last_c)
            for ci in sorted(delta_cols | profit_cols):
                ws.conditional_format(d_start, ci, d_end, ci, {"type": "cell", "criteria": "<", "value": 0, "format": fmts.cf_neg})
                ws.conditional_format(d_start, ci, d_end, ci, {"type": "cell", "criteria": ">", "value": 0, "format": fmts.cf_pos})
        ws.freeze_panes(d_start, 1)
        apply_standard_print_setup(ws, report_title=f"{report_title} - {sh_name}", header_row=hdr_r, fit_tall=0)
        ws_by_name[sh_name] = (ws, spec, d_start, headers)

    # Attach native Excel charts referencing actual data cells on multi-branch workbook
    if "Tổng hợp chuỗi" in ws_by_name and "Chi tiết chi nhánh" in ws_by_name:
        ws_sum, _, _, _ = ws_by_name["Tổng hợp chuỗi"]
        _, br_spec, br_start, br_headers = ws_by_name["Chi tiết chi nhánh"]
        if br_spec.rows:
            br_n = min(len(br_spec.rows), 15)
            rev_col = next((i for i, h in enumerate(br_headers) if "doanh thu (vnd)" in h.casefold()), None)
            gp_col = next((i for i, h in enumerate(br_headers) if "lợi nhuận gộp (vnd)" in h.casefold()), None)
            name_col = next((i for i, h in enumerate(br_headers) if "tên chi nhánh" in h.casefold()), 2)
            if rev_col is not None:
                ch_br = wb.add_chart({"type": "column"})
                ch_br.add_series(
                    {
                        "name": "Doanh thu (VND)",
                        "categories": ["Chi tiết chi nhánh", br_start, name_col, br_start + br_n - 1, name_col],
                        "values": ["Chi tiết chi nhánh", br_start, rev_col, br_start + br_n - 1, rev_col],
                        "fill": {"color": "#2457D6"},
                    }
                )
                if gp_col is not None:
                    ch_br.add_series(
                        {
                            "name": "Lợi nhuận gộp (VND)",
                            "categories": ["Chi tiết chi nhánh", br_start, name_col, br_start + br_n - 1, name_col],
                            "values": ["Chi tiết chi nhánh", br_start, gp_col, br_start + br_n - 1, gp_col],
                            "fill": {"color": "#0F766E"},
                        }
                    )
                ch_br.set_title({"name": "So sánh Doanh thu theo chi nhánh (VND)", "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": "#102A43"}})
                ch_br.set_legend({"position": "bottom"})
                ch_br.set_y_axis({"num_format": "#,##0", "major_gridlines": {"visible": True, "line": {"color": "#DCE5EF", "dash_type": "dash"}}})
                ch_br.set_size({"width": 640, "height": 340})
                ws_sum.insert_chart("D4", ch_br)

    if "Xu hướng theo kỳ" in ws_by_name:
        ws_tr, tr_spec, tr_start, tr_headers = ws_by_name["Xu hướng theo kỳ"]
        if len(tr_spec.rows) >= 2:
            tr_n = min(len(tr_spec.rows), 90)
            rev_col = next((i for i, h in enumerate(tr_headers) if "doanh thu" in h.casefold()), 1)
            gp_col = next((i for i, h in enumerate(tr_headers) if "lợi nhuận gộp" in h.casefold()), None)
            ch_tr = wb.add_chart({"type": "line"})
            ch_tr.add_series(
                {
                    "name": "Doanh thu (VND)",
                    "categories": ["Xu hướng theo kỳ", tr_start, 0, tr_start + tr_n - 1, 0],
                    "values": ["Xu hướng theo kỳ", tr_start, rev_col, tr_start + tr_n - 1, rev_col],
                    "line": {"color": "#2457D6", "width": 2.25},
                }
            )
            if gp_col is not None:
                ch_tr.add_series(
                    {
                        "name": "Lợi nhuận gộp (VND)",
                        "categories": ["Xu hướng theo kỳ", tr_start, 0, tr_start + tr_n - 1, 0],
                        "values": ["Xu hướng theo kỳ", tr_start, gp_col, tr_start + tr_n - 1, gp_col],
                        "line": {"color": "#0F766E", "width": 2.0},
                    }
                )
            ch_tr.set_title({"name": "Xu hướng doanh thu theo ngày (VND)", "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": "#102A43"}})
            ch_tr.set_legend({"position": "bottom"})
            ch_tr.set_y_axis({"num_format": "#,##0", "major_gridlines": {"visible": True, "line": {"color": "#DCE5EF", "dash_type": "dash"}}})
            ch_tr.set_size({"width": 700, "height": 340})
            anchor_col = "H4" if len(tr_headers) >= 6 else "F4"
            ws_tr.insert_chart(anchor_col, ch_tr)

    wb.close()
    return buf.getvalue()


def _attach_compact_report_chart_sheet(
    wb: Any,
    *,
    fmts: BrandWorkbookFormats,
    used_names: set[str],
    full_report: ReportPreviewResponse,
    data_sheet_name: str,
    hdr_r: int,
    row_count: int,
    generated_text: str,
) -> None:
    """Attach a dedicated 'Tổng quan & Biểu đồ' sheet with KPI summary & native Excel chart."""
    rt = full_report.report_type
    if rt not in ("daily_revenue", "period_revenue", "store_performance", "variance_comparison", "revenue_forecast_7d"):
        return

    sh_ov = sanitize_sheet_name("Tổng quan & Biểu đồ", used_names)
    ws_ov = wb.add_worksheet(sh_ov)
    ws_ov.hide_gridlines(2)
    ws_ov.merge_range(0, 0, 0, 8, safe_excel_text(f"BÁN LẺ THÔNG MINH · {full_report.report_title.upper()}"), fmts.banner_title)
    ws_ov.set_row(0, 30)
    f = full_report.applied_filters
    period_str = (
        f"{format_date_vi(f.start_date)} – {format_date_vi(f.end_date)}"
        if (f.start_date or f.end_date)
        else "Toàn bộ kỳ dữ liệu khả dụng"
    )
    ws_ov.merge_range(
        1,
        0,
        1,
        8,
        safe_excel_text(f"Phạm vi kỳ: {period_str}  |  {row_count:,} dòng dữ liệu  |  Xuất lúc: {generated_text}").replace(",", "."),
        fmts.banner_sub,
    )
    ws_ov.set_row(1, 20)

    s = full_report.summary
    kpi_rows: list[tuple[str, Any, str, str]] = []
    if s.total_revenue is not None:
        kpi_rows.append(("Tổng doanh thu trong kỳ (VND)", int(s.total_revenue), "vnd", "Khớp phạm vi lọc đã chọn"))
    if s.returned_revenue is not None and s.net_revenue is not None:
        kpi_rows.append(("Giá trị hàng trả lại (VND)", int(s.returned_revenue), "vnd", "Tính theo ngày nhận trả, đúng giá lúc bán"))
        kpi_rows.append(("Doanh thu thuần (VND)", int(s.net_revenue), "vnd", "Doanh thu trừ hàng trả lại"))
    if s.total_distinct_orders is not None:
        kpi_rows.append(("Số đơn hàng duy nhất", int(s.total_distinct_orders), "int", "Đếm theo mã đơn duy nhất, không trùng dòng"))
    if s.average_order_value is not None:
        kpi_rows.append(("Giá trị trung bình mỗi đơn (VND)", int(s.average_order_value), "vnd", "Tổng doanh thu / Số đơn hàng duy nhất"))
    if s.delta_revenue_vnd is not None:
        kpi_rows.append(("Chênh lệch so với kỳ đối chiếu (VND)", int(s.delta_revenue_vnd), "delta", "Kỳ hiện tại trừ kỳ đối chiếu"))
    if s.pct_change is not None:
        kpi_rows.append(("Tỷ lệ thay đổi so kỳ đối chiếu", pct_points_to_excel_ratio(s.pct_change), "spct", "Để trống khi kỳ đối chiếu bằng 0"))
    if s.total_forecast_revenue is not None:
        kpi_rows.append(("Tổng doanh thu dự báo 7 ngày (VND)", int(s.total_forecast_revenue), "vnd", "Tổng doanh thu toàn hệ thống trong 7 ngày tới"))

    cur_r = 3
    if kpi_rows:
        ws_ov.merge_range(cur_r, 0, cur_r, 8, safe_excel_text("1. CHỈ SỐ TỔNG HỢP CHÍNH"), fmts.section)
        ws_ov.set_row(cur_r, 23)
        cur_r += 1
        for i, (lbl, val, kind, note) in enumerate(kpi_rows):
            z = i % 2
            ws_ov.set_row(cur_r, 22)
            ws_ov.merge_range(cur_r, 0, cur_r, 2, safe_excel_text(lbl), fmts.meta_key[z])
            if val is None:
                ws_ov.merge_range(cur_r, 3, cur_r, 4, "Chưa đủ dữ liệu", fmts.center[z])
            elif kind == "vnd":
                ws_ov.merge_range(cur_r, 3, cur_r, 4, int(val), fmts.vnd[z])
            elif kind == "delta":
                ws_ov.merge_range(cur_r, 3, cur_r, 4, int(val), fmts.delta[z])
            elif kind == "spct":
                ws_ov.merge_range(cur_r, 3, cur_r, 4, float(val), fmts.spct[z])
            else:
                ws_ov.merge_range(cur_r, 3, cur_r, 4, int(val), fmts.int_num[z])
            ws_ov.merge_range(cur_r, 5, cur_r, 8, safe_excel_text(note), fmts.meta_val[z])
            cur_r += 1
        cur_r += 1

    for ci in range(9):
        ws_ov.set_column(ci, ci, 15.0)

    if row_count > 0:
        d_start = hdr_r + 1
        chart: Any = None
        if rt == "daily_revenue":
            pts = min(row_count, 90)
            chart = wb.add_chart({"type": "line"})
            chart.add_series(
                {
                    "name": "Doanh thu (VND)",
                    "categories": [data_sheet_name, d_start, 0, d_start + pts - 1, 0],
                    "values": [data_sheet_name, d_start, 1, d_start + pts - 1, 1],
                    "line": {"color": "#2457D6", "width": 2.25},
                }
            )
            chart.set_title({"name": "Xu hướng doanh thu theo ngày (VND)", "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": "#102A43"}})
        elif rt == "period_revenue":
            pts = min(row_count, 36)
            chart = wb.add_chart({"type": "column"})
            chart.add_series(
                {
                    "name": "Kỳ hiện tại (VND)",
                    "categories": [data_sheet_name, d_start, 0, d_start + pts - 1, 0],
                    "values": [data_sheet_name, d_start, 4, d_start + pts - 1, 4],
                    "fill": {"color": "#2457D6"},
                }
            )
            if f.compare_mode != "none":
                chart.add_series(
                    {
                        "name": "Kỳ đối chiếu (VND)",
                        "categories": [data_sheet_name, d_start, 0, d_start + pts - 1, 0],
                        "values": [data_sheet_name, d_start, 8, d_start + pts - 1, 8],
                        "fill": {"color": "#94A3B8"},
                    }
                )
            chart.set_title({"name": "So sánh doanh thu theo kỳ (VND)", "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": "#102A43"}})
        elif rt == "store_performance":
            pts = min(row_count, 15)
            chart = wb.add_chart({"type": "bar"})
            chart.add_series(
                {
                    "name": "Doanh thu (VND)",
                    "categories": [data_sheet_name, d_start, 0, d_start + pts - 1, 0],
                    "values": [data_sheet_name, d_start, 3, d_start + pts - 1, 3],
                    "fill": {"color": "#2457D6"},
                }
            )
            chart.set_title({"name": "Đóng góp doanh thu theo chi nhánh / kênh (VND)", "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": "#102A43"}})
            chart.set_y_axis({"reverse": True})
        elif rt == "variance_comparison":
            pts = min(row_count, 15)
            chart = wb.add_chart({"type": "bar"})
            chart.add_series(
                {
                    "name": "Chênh lệch doanh thu (VND)",
                    "categories": [data_sheet_name, d_start, 1, d_start + pts - 1, 1],
                    "values": [data_sheet_name, d_start, 4, d_start + pts - 1, 4],
                    "fill": {"color": "#0F766E"},
                }
            )
            chart.set_title({"name": "Phân rã chênh lệch doanh thu giữa hai kỳ (VND)", "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": "#102A43"}})
            chart.set_y_axis({"reverse": True})
        elif rt == "revenue_forecast_7d":
            pts = min(row_count, 14)
            chart = wb.add_chart({"type": "line"})
            chart.add_series(
                {
                    "name": "Dự kiến (VND)",
                    "categories": [data_sheet_name, d_start, 1, d_start + pts - 1, 1],
                    "values": [data_sheet_name, d_start, 2, d_start + pts - 1, 2],
                    "line": {"color": "#2457D6", "width": 2.4},
                    "marker": {"type": "circle", "size": 5, "fill": {"color": "#2457D6"}},
                }
            )
            chart.add_series(
                {
                    "name": "Cận dưới tham khảo (VND)",
                    "categories": [data_sheet_name, d_start, 1, d_start + pts - 1, 1],
                    "values": [data_sheet_name, d_start, 3, d_start + pts - 1, 3],
                    "line": {"color": "#0F766E", "width": 1.4, "dash_type": "dash"},
                }
            )
            chart.add_series(
                {
                    "name": "Cận trên tham khảo (VND)",
                    "categories": [data_sheet_name, d_start, 1, d_start + pts - 1, 1],
                    "values": [data_sheet_name, d_start, 4, d_start + pts - 1, 4],
                    "line": {"color": "#F59E0B", "width": 1.4, "dash_type": "dash"},
                }
            )
            chart.set_title({"name": "Dự báo doanh thu 7 ngày tới (VND)", "name_font": {"name": "Calibri", "size": 12, "bold": True, "color": "#102A43"}})

        if chart is not None:
            chart.set_legend({"position": "bottom"})
            if rt not in ("store_performance", "variance_comparison"):
                chart.set_y_axis({"num_format": "#,##0", "major_gridlines": {"visible": True, "line": {"color": "#DCE5EF", "dash_type": "dash"}}})
            else:
                chart.set_x_axis({"num_format": "#,##0", "major_gridlines": {"visible": True, "line": {"color": "#DCE5EF", "dash_type": "dash"}}})
            chart.set_size({"width": 820, "height": 360})
            ws_ov.insert_chart(cur_r, 0, chart)

    apply_standard_print_setup(ws_ov, report_title=f"Tổng quan - {full_report.report_title}", fit_tall=1)


def _render_compact_table_report_xlsx(
    full_report: ReportPreviewResponse,
    *,
    headers: Sequence[str],
    typed_rows: Sequence[Sequence[XlsxCellValue]],
    code_lookup: dict[str, str],
) -> bytes:
    """Render styled XlsxWriter workbook for tabular analytical reports.

    Places styled Navy header at Row 1 on Sheet 1 (preserving clean machine-readable
    round-trip parsing with zero formula cells), plus dedicated 'Tổng quan & Biểu đồ'
    (native Excel chart + KPI summary) and 'Thông tin báo cáo' sheets.
    """
    buf = io.BytesIO()
    wb = create_workbook(
        buf,
        title=full_report.report_title,
        subject=full_report.report_title,
        snapshot_token=full_report.snapshot_token,
        data_classification=full_report.data_classification,
    )
    fmts = build_brand_formats(wb)
    used_names: set[str] = set()
    generated_text = format_datetime_vn(datetime.now(timezone.utc))

    sh_data = sanitize_sheet_name(full_report.report_title, used_names, fallback="Báo cáo")
    ws = wb.add_worksheet(sh_data)

    last_c = max(len(headers) - 1, 1)
    hdr_r = 0
    ws.set_row(hdr_r, 30)
    col_widths: list[float] = []
    pct_cols: set[int] = set()
    delta_cols: set[int] = set()
    date_cols: set[int] = set()
    code_cols: set[int] = set()

    for ci, h in enumerate(headers):
        hl = str(h)
        h_low = hl.casefold()
        is_pct = "(%)" in hl or "tỷ trọng" in h_low or "biến động" in h_low or "tỷ lệ" in h_low or "độ tin cậy" in h_low
        is_delta = "chênh lệch" in h_low or "biến động" in h_low
        is_date = h_low in ("ngày", "từ ngày", "đến ngày", "ngày dự báo", "ngày chốt")
        is_code = "mã " in h_low
        if is_pct:
            pct_cols.add(ci)
        if is_delta:
            delta_cols.add(ci)
        if is_date:
            date_cols.add(ci)
        if is_code:
            code_cols.add(ci)
        is_num = is_pct or any(k in h_low for k in ("vnd", "số ", "doanh thu", "giá", "chênh lệch", "cận ", "ngày thứ"))
        th_f = fmts.th_right if (is_num and not is_date) else (fmts.th_center if (is_date or is_code) else fmts.th_left)
        ws.write_string(hdr_r, ci, safe_excel_text(hl), th_f)
        if any(k in h_low for k in ("nguyên tắc", "chi tiết", "hạng mục", "đơn vị / kênh", "tập dữ liệu")):
            w = 34.0
        elif "trạng thái" in h_low or "độ phủ" in h_low or "nhóm" in h_low or "kỳ thời gian" in h_low:
            w = 24.0
        elif is_date:
            w = 14.5
        elif is_code:
            w = 16.0
        else:
            w = max(15.0, min(24.0, len(hl) + 4.0))
        col_widths.append(w)

    d_start = hdr_r + 1
    if typed_rows:
        for i, row_vals in enumerate(typed_rows):
            r = d_start + i
            z = i % 2
            texts_for_h: list[tuple[str | None, float]] = []
            for ci in range(len(headers)):
                val = row_vals[ci] if ci < len(row_vals) else None
                if val is None or val == "":
                    ws.write_blank(r, ci, None, fmts.txt[z])
                    continue
                if ci in date_cols and isinstance(val, str):
                    try:
                        parsed_d = date.fromisoformat(val[:10])
                        ws.write_datetime(r, ci, _to_excel_dt(parsed_d), fmts.date[z])
                        continue
                    except ValueError:
                        pass
                if isinstance(val, date) and not isinstance(val, datetime):
                    ws.write_datetime(r, ci, _to_excel_dt(val), fmts.date[z])
                elif ci in pct_cols and isinstance(val, (int, float)):
                    ratio = pct_points_to_excel_ratio(val)
                    if ratio is not None:
                        ws.write_number(r, ci, ratio, fmts.spct[z] if ci in delta_cols else fmts.pct[z])
                    else:
                        ws.write_blank(r, ci, None, fmts.pct[z])
                elif ci in pct_cols and isinstance(val, str) and val.endswith("%"):
                    try:
                        ratio = pct_points_to_excel_ratio(float(val[:-1].replace(",", ".")))
                        if ratio is not None:
                            ws.write_number(r, ci, ratio, fmts.pct[z])
                            continue
                    except ValueError:
                        pass
                    ws.write_string(r, ci, safe_excel_text(val), fmts.center[z])
                elif isinstance(val, int):
                    is_money = "vnd" in str(headers[ci]).casefold()
                    number = fmts.delta if ci in delta_cols else fmts.vnd if is_money else fmts.int_num
                    ws.write_number(r, ci, val, number[z])
                elif isinstance(val, float):
                    ws.write_number(r, ci, val, fmts.dec2[z])
                else:
                    raw_s = str(val)
                    if ci in code_cols and raw_s in code_lookup:
                        raw_s = code_lookup[raw_s]
                    s_val = safe_excel_text(raw_s)
                    ws.write_string(r, ci, s_val, fmts.code[z] if ci in code_cols else fmts.txt[z])
                    texts_for_h.append((s_val, col_widths[ci]))
            ws.set_row(r, estimate_wrapped_row_height(texts_for_h, min_height=22.0))

        d_end = d_start + len(typed_rows) - 1
        ws.autofilter(hdr_r, 0, d_end, last_c)
        for ci in sorted(delta_cols):
            ws.conditional_format(d_start, ci, d_end, ci, {"type": "cell", "criteria": "<", "value": 0, "format": fmts.cf_neg})
            ws.conditional_format(d_start, ci, d_end, ci, {"type": "cell", "criteria": ">", "value": 0, "format": fmts.cf_pos})

    for ci, cw in enumerate(col_widths):
        ws.set_column(ci, ci, cw)
    ws.freeze_panes(d_start, 1)
    apply_standard_print_setup(ws, report_title=full_report.report_title, header_row=hdr_r, fit_tall=0)

    _attach_compact_report_chart_sheet(
        wb,
        fmts=fmts,
        used_names=used_names,
        full_report=full_report,
        data_sheet_name=sh_data,
        hdr_r=hdr_r,
        row_count=len(typed_rows),
        generated_text=generated_text,
    )

    sh_info = sanitize_sheet_name("Thông tin báo cáo", used_names)
    ws_info = wb.add_worksheet(sh_info)
    _write_info_sheet(
        ws_info,
        fmts=fmts,
        report_title=full_report.report_title,
        generated_text=generated_text,
        full_report=full_report,
    )
    wb.close()
    return buf.getvalue()


def build_unified_report_xlsx_bytes(
    settings: Settings,
    *,
    full_report: ReportPreviewResponse,
    headers: Sequence[str],
    typed_rows: Sequence[Sequence[XlsxCellValue]],
    db_session: Session | None = None,
    source_namespace: str | None = None,
    code_lookup: dict[str, str] | None = None,
) -> bytes:
    """Unified XlsxWriter entry point for all standard reports."""
    rt = full_report.report_type
    lookup = code_lookup or {}

    if rt in ("current_inventory", "product_performance", "branch_profitability"):
        ext_ids: list[str] = []
        for row in full_report.rows:
            pid = getattr(row, "product_id", None)
            if pid:
                ext_ids.append(str(pid))
        media_ctx = (
            prepare_excel_media_context(
                db_session,
                settings=settings,
                source_namespace=source_namespace or settings.sales_default_namespace,
                external_product_ids=ext_ids,
            )
            if db_session is not None and ext_ids
            else PreparedExcelMediaContext(total_products_checked=len(set(ext_ids)))
        )
        if rt == "current_inventory":
            return _render_inventory_report_xlsx(full_report, media_ctx=media_ctx, code_lookup=lookup)
        if rt == "product_performance":
            return _render_product_performance_xlsx(full_report, media_ctx=media_ctx, code_lookup=lookup)
        return _render_branch_profitability_xlsx(full_report, media_ctx=media_ctx, code_lookup=lookup)

    return _render_compact_table_report_xlsx(
        full_report,
        headers=headers,
        typed_rows=typed_rows,
        code_lookup=lookup,
    )


def render_advisor_tab_xlsx_bytes(
    *,
    title: str,
    sheet_name: str,
    scope_subtitle: str,
    headers: Sequence[str],
    rows: Sequence[Sequence[Any]],
    product_ext_ids: Sequence[str | None],
    product_codes: Sequence[str | None],
    media_ctx: PreparedExcelMediaContext,
    filter_notes: Sequence[tuple[str, str]] = (),
) -> bytes:
    """Render any Business Advisor tab as a styled XlsxWriter workbook with embedded thumbnails."""
    buf = io.BytesIO()
    wb = create_workbook(buf, title=title, subject=title)
    fmts = build_brand_formats(wb)
    used_names: set[str] = set()
    generated_text = format_datetime_vn(datetime.now(timezone.utc))

    sh_main = sanitize_sheet_name(sheet_name, used_names, fallback="Cố vấn")
    sh_info = sanitize_sheet_name("Thông tin báo cáo", used_names)
    ws = wb.add_worksheet(sh_main)
    ws_info = wb.add_worksheet(sh_info)

    # Prepend Ảnh right after Hạng/first col (or col 0)
    insert_img_at = 1 if (headers and str(headers[0]).strip().lower() in ("hạng", "stt", "mức ưu tiên")) else 0
    full_headers = list(headers[:insert_img_at]) + ["Ảnh"] + list(headers[insert_img_at:])
    last_c = len(full_headers) - 1

    ws.merge_range(0, 0, 0, last_c, safe_excel_text(title.upper()), fmts.banner_title)
    ws.set_row(0, 30)
    ws.merge_range(1, 0, 1, last_c, safe_excel_text(f"{scope_subtitle}  |  Xuất lúc: {generated_text}"), fmts.banner_sub)
    ws.set_row(1, 20)

    hdr_r = 3
    ws.set_row(hdr_r, 28)
    col_widths: list[float] = []
    pct_cols: set[int] = set()
    code_cols: set[int] = set()
    for ci, h in enumerate(full_headers):
        hl = str(h)
        h_low = hl.casefold()
        if ci == insert_img_at:
            w = DEFAULT_IMAGE_COL_WIDTH
            th_f = fmts.th_center
        else:
            is_pct = "(%)" in hl or "biên" in h_low or "tỷ trọng" in h_low or "tỷ lệ" in h_low or "tăng trưởng" in h_low
            is_code = "mã hàng" in h_low or "mã sản phẩm" in h_low or "mã sp" in h_low
            if is_pct:
                pct_cols.add(ci)
            if is_code:
                code_cols.add(ci)
            is_num = is_pct or any(k in h_low for k in ("vnd", "số ", "sản lượng", "tồn", "hạng", "giữ chỗ", "giá"))
            th_f = fmts.th_right if is_num else (fmts.th_center if is_code else fmts.th_left)
            if "tên mặt hàng" in h_low or "tên sản phẩm" in h_low:
                w = 38.0
            elif "lý do" in h_low or "bước tiếp theo" in h_low:
                w = 36.0
            elif is_code:
                w = 14.0
            elif "danh mục" in h_low or "nhóm" in h_low or "chi nhánh" in h_low:
                w = 22.0
            else:
                w = max(14.0, min(24.0, len(hl) + 4.0))
        ws.write_string(hdr_r, ci, safe_excel_text(hl), th_f)
        col_widths.append(w)

    d_start = hdr_r + 1
    for i, raw_row in enumerate(rows):
        r = d_start + i
        z = i % 2
        ext_id = product_ext_ids[i] if i < len(product_ext_ids) else None
        pcode = product_codes[i] if i < len(product_codes) else None
        thumb = media_ctx.get_for_product(external_product_id=ext_id, product_code=pcode)

        row_values = list(raw_row[:insert_img_at]) + [None] + list(raw_row[insert_img_at:])
        texts_for_h: list[tuple[str | None, float]] = []
        for ci, val in enumerate(row_values):
            if ci == insert_img_at:
                write_product_image_cell(ws, r, ci, thumb_entry=thumb, img_cell_fmt=fmts.img_cell[z], missing_img_fmt=fmts.missing_img[z])
                continue
            if val is None or val == "":
                ws.write_blank(r, ci, None, fmts.txt[z])
            elif ci in pct_cols and isinstance(val, (int, float)):
                ratio = pct_points_to_excel_ratio(val)
                if ratio is not None:
                    ws.write_number(r, ci, ratio, fmts.pct[z])
                else:
                    ws.write_blank(r, ci, None, fmts.pct[z])
            elif isinstance(val, int):
                ws.write_number(r, ci, val, fmts.int_num[z])
            elif isinstance(val, float):
                ws.write_number(r, ci, val, fmts.dec1[z])
            else:
                s_val = safe_excel_text(val)
                ws.write_string(r, ci, s_val, fmts.code[z] if ci in code_cols else fmts.txt[z])
                texts_for_h.append((s_val, col_widths[ci]))
        ws.set_row(
            r,
            estimate_wrapped_row_height(
                texts_for_h,
                has_image=(thumb is not None),
                min_height=26.0,
                image_min_height=DEFAULT_IMAGE_ROW_HEIGHT_PT,
            ),
        )

    for ci, cw in enumerate(col_widths):
        ws.set_column(ci, ci, cw)
    if rows:
        ws.autofilter(hdr_r, 0, d_start + len(rows) - 1, last_c)
    ws.freeze_panes(d_start, min(insert_img_at + 3, last_c + 1))
    apply_standard_print_setup(ws, report_title=title, header_row=hdr_r, fit_tall=0)

    # Info sheet
    ws_info.merge_range(0, 0, 0, 2, safe_excel_text("THÔNG TIN BÁO CÁO CỐ VẤN KINH DOANH"), fmts.banner_title)
    ws_info.set_row(0, 30)
    ws_info.merge_range(1, 0, 1, 2, safe_excel_text(f"Bán Lẻ Thông Minh  |  Xuất lúc {generated_text}"), fmts.banner_sub)
    ws_info.set_row(1, 20)
    cur_r = 3
    ws_info.merge_range(cur_r, 0, cur_r, 2, safe_excel_text("1. Phạm vi xuất dữ liệu"), fmts.section)
    ws_info.set_row(cur_r, 24)
    cur_r += 1
    meta_rows = list(filter_notes) + [
        ("Tổng số dòng", f"{len(rows):,}".replace(",", ".")),
        ("Độ phủ ảnh hợp lệ", f"{media_ctx.valid_embedded_count}/{media_ctx.total_products_checked} sản phẩm"),
    ]
    for i, (k, v) in enumerate(meta_rows):
        z = i % 2
        ws_info.set_row(cur_r, estimate_wrapped_row_height([(k, 34.0), (v, 80.0)], min_height=22.0))
        ws_info.write_string(cur_r, 0, safe_excel_text(k), fmts.meta_key[z])
        ws_info.merge_range(cur_r, 1, cur_r, 2, safe_excel_text(v), fmts.meta_val[z])
        cur_r += 1
    ws_info.set_column(0, 0, 36)
    ws_info.set_column(1, 2, 44)
    apply_standard_print_setup(ws_info, report_title=f"Thông tin - {title}", fit_tall=0)

    wb.close()
    return buf.getvalue()
