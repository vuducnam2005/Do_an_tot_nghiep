# Báo cáo Tiến độ & Bàn giao — Thiết kế lại Phân tích doanh thu & Báo cáo & Xuất tệp

- **Ngày hoàn thành:** 2026-12-19
- **Phạm vi thực hiện:**
  1. **Phân tích doanh thu** (`/analytics`) và tab nhúng **Sức khỏe doanh nghiệp** (`?tab=health`)
  2. **Báo cáo & Xuất tệp** (`/reports`), hệ thống xuất **Excel (.xlsx)**, **CSV (.csv)** và **In / Lưu PDF (A4)**
- **Trạng thái môi trường local đã kiểm chứng:** `http://127.0.0.1:3000` (`retail_local_web`) và `http://127.0.0.1:8000` (`retail_local_api`) đang chạy bản build mới nhất; **9router (`http://localhost:20128`)** và toàn bộ dịch vụ/dữ liệu khác được giữ nguyên.
- **Trạng thái triển khai production (`https://retail.ducnamdev.site`):** `PENDING_USER_ACTION` — chưa tự động deploy lên `server-pc` vì workspace hiện có nhiều thay đổi song song ở các phân hệ khác (Sản phẩm, Hỗ trợ quyết định, Storefront) đang được hoàn thiện; sẵn sàng deploy lên `https://retail.ducnamdev.site` bằng Docker trên `server-pc` ngay khi người dùng xác nhận.

---

## 1. Những vấn đề đã xác minh và khắc phục

### A. Lỗi logic nghiệp vụ & phân quyền ở Backend
1. **Hồi quy `CsvDemoAnalyticsRepository.get_business_analytics`** (`services/api/app/modules/analytics/repository.py`): lỗi `NameError: name 'snapshot' is not defined` khi chạy nguồn CSV. Đã gỡ khối cache key sao chép nhầm từ nhánh Gold.
2. **Lỗi 422 sai cho người dùng phân quyền theo chi nhánh trên tập dữ liệu rỗng sau reset** (`repository.py`, `metrics/service.py`): `_probe_silver_direct_location_ids_cached` và `_resolve_source` trả `False` khi bảng Silver rỗng dù đã có cột `location_id` vật lý. Đã sửa điều kiện thành `loc_rows > 0 or total_rows == 0`.
3. **Lỗi 500 `AttributeError` khi người dùng không có quyền xem giá vốn gọi `GET /api/v1/metrics/definitions`** (`services/api/app/modules/metrics/router.py`): truy cập sai `catalog.metrics` thay vì `catalog.definitions`. Đã sửa và kiểm thử với vai trò `viewer`.
4. **Đánh dấu sai `UNMAPPED_LOCATION` cho chỉ tiêu kinh doanh (`deep_service.py`)**: `_evaluate_target_progress` không truyền trực tiếp `location_id`/`allowed_location_ids` khi `has_direct_location_ids = True`, đồng thời thiếu nhãn riêng cho chỉ tiêu vượt 100%. Đã sửa và bổ sung nhãn `"Vượt chỉ tiêu"` khi `attainment_pct > 100%`.
5. **Sai mẫu số biên lợi nhuận khi thiếu một phần giá vốn (`branch_reports_builder.py`)**: `build_branch_profitability_report` (cả nhánh DuckDB và PostgreSQL) trước đây chia lãi gộp trên toàn bộ doanh thu (kể cả dòng chưa có giá vốn) khiến biên lãi bị kéo thấp sai lệch. Đã tách `cost_covered_revenue` và `cost_covered_qty` để chỉ tính giá vốn bình quân và biên lãi gộp trên phần có giá vốn; đồng thời escape ký tự wildcard `LIKE` và bổ sung lọc `channel`/`q` bị thiếu ở nhánh PostgreSQL.
6. **Nguy cơ lộ xu hướng chi nhánh khác trên Sheet 3 của báo cáo đa chi nhánh (`branch_reports_builder.py`)**: `build_multi_branch_xlsx_sheets` bổ sung truyền `allowed_channels` ở chế độ ánh xạ kênh cũ.
7. **AOV trả về `0` thay vì `None` khi không có đơn hàng (`reports_service.py`)**: `_build_gold_sales_report` và `_build_csv_sales_report` đã dùng `compute_average_order_value_nullable` nhất quán với `metrics/registry.py` và `deep_service.py`.
8. **Chặn âm thầm cắt dữ liệu & truy vấn lặp 2 lần khi xuất (`reports_service.py`, `branch_reports_builder.py`)**: thay cắt âm thầm `rows[:5000]` bằng lỗi tường minh vượt ngưỡng; bổ sung `unpaged=True` một lượt truy vấn (giới hạn an toàn `MAX_EXPORT_ROWS = 100_000` kèm thông báo rõ), bỏ giới hạn cứng `page_size=50`/`14` trên báo cáo chất lượng dữ liệu & dự báo.
9. **Bổ sung sắp xếp phía máy chủ có allowlist (`reports_schemas.py`, `reports_service.py`, `reports_router.py`)**: hỗ trợ `sort_by` & `sort_dir` đồng nhất giữa Xem trước, CSV, Excel và `snapshot_token`; từ chối `422` nếu cột không nằm trong allowlist.
10. **Lỗi biến số âm thành chuỗi `'-...` khi xuất CSV `executive_overview` (`reports_service.py`)**: chỉ trung hòa công thức trên giá trị chuỗi văn bản, giữ nguyên kiểu số âm hợp lệ.

### B. Lỗi giao diện, biểu đồ & trải nghiệm đã xác minh trước/sau
1. **Lệch cột bảng `period_revenue` (`report-preview-panels.tsx`)**: bảng render 11 ô `<td>` trong khi header có 10 cột `<th>`, làm lệch toàn bộ cột từ `Độ phủ ngày lịch` sang phải 1 ô. Đã gộp khoảng ngày làm phụ đề ngay trong cột 1 (`10 <td>` khớp `10 <th>`).
2. **Tràn bảng `current_inventory` trên Desktop `1440px`**: cột `TRẠNG THÁI` bị cắt ở mép phải. Đã tối ưu chiều rộng & đệm cột giúp cả 9 cột vừa khít `1127px` không cần cuộn ngang trên `1440x900`.
3. **Hiển thị chuỗi kỹ thuật trên giao diện nghiệp vụ**: đã gỡ `Bộ chỉ số v1.0.0`, lặp thời điểm cập nhật trên `/reports`, và gỡ `(health-v1.0)` + mã kênh dạng gạch dưới trên tab Sức khỏe doanh nghiệp.
4. **Biểu đồ Radar Sức khỏe doanh nghiệp trống / nhãn sát chữ**: cố định kích thước `ResponsiveContainer` (`height={272}`, `minWidth={240}`), tắt animation giật, xoay `PolarRadiusAxis angle={30}` tách khỏi nhãn `"Doanh thu"`.
5. **Chữ `<select>` bị đẩy sát mép trên và mũi tên kép**: bổ sung `padding-top/bottom` và `align-items: center` trong `globals.css`, bỏ icon `ChevronDown` trùng lặp trên `analytics-filter-bar.tsx`.
6. **Bỏ sót bộ lọc khi gửi API ở `/reports`**: sửa lỗi `executive_overview` bỏ rơi `grain`/`compareMode` và `product_catalog` bỏ rơi `status`/`marginBand` nhờ gom về 1 nguồn sự thật `getSupportedFiltersForReportType`.
7. **Thẻ `Lãi gộp & Biên lãi` của `executive_overview` khi kỳ rỗng**: đổi từ `0 ₫` + `"Không thay dữ liệu thiếu bằng 0"` thành `"Chưa có giao dịch"` (`"Chưa phát sinh doanh thu và giá vốn trong kỳ"`).

---

## 2. Những thay đổi chính về giao diện & trải nghiệm

### Phân tích doanh thu (`/analytics`)
- Tách khối monolith `3.303` dòng thành 6 module rõ trách nhiệm (`analytics-helpers.ts`, `analytics-filter-bar.tsx`, `analytics-overview-charts.tsx`, `analytics-breakdown-panel.tsx`, `analytics-deep-tools.tsx`, `analytics-view.tsx`).
- **Header gọn:** tiêu đề **Phân tích doanh thu**, phạm vi dữ liệu đang áp dụng, thời điểm cập nhật, và **1 nút chính "Xuất báo cáo"** (chuyển ngữ cảnh bộ lọc sang `/reports`), tách rời nút phụ `Định nghĩa chỉ số` & `Làm mới`.
- **Tổ chức lại điều hướng theo ngôn ngữ nghiệp vụ:** 3 nhóm chính (**Tổng quan doanh thu**, **So sánh & đóng góp**, **Phân tích chuyên sâu** với 5 mục phụ: *Nhóm sản phẩm đóng góp & ổn định*, *Biến động theo giá & lượng bán*, *Nhịp bán theo thời gian*, *Theo dõi chỉ tiêu*, *Sức khỏe doanh nghiệp*). Không nhân bản Cố vấn kinh doanh; giữ nguyên liên kết chuyển hướng `/analytics?tab=advisor` → `/advisor`.
- **Bộ lọc có tổ chức & trung thực thời gian:** lựa chọn nhanh (*Hôm nay*, *7 ngày*, *30 ngày*, *Tháng này*, *Toàn bộ*, *Tùy chọn*) neo trung thực vào ngày dữ liệu mới nhất kèm thông báo rõ nếu dữ liệu chưa tới hôm nay; phân biệt rõ trạng thái đang chỉnh (`draftFilters`) với đã áp dụng (`appliedFilters`) bằng cảnh báo cam; hỗ trợ Mobile Bottom Sheet (`<768px`).
- **Biểu đồ & bảng đạt chuẩn:** 4 thẻ KPI cân đối (Doanh thu nổi bật, Số đơn hàng duy nhất, AOV, Chênh lệch kỳ); biểu đồ doanh thu tuyến tính (`type="linear"`, `connectNulls={false}`) chèn điểm `null` ở ngày thiếu dữ liệu (không nối liền giả tạo, không điền `0`), có nút đổi theo ngày/tuần/tháng và xem bảng tương đương; cơ cấu dùng thanh ngang Top N + `"Nhóm còn lại"` bảo toàn 100% tổng; biểu đồ thác nước Recharts cho cầu nối Giá–Lượng & Danh mục kèm lưu ý phi nhân quả; chỉ tiêu hiển thị phần còn thiếu, số ngày còn lại và trạng thái vượt `>100%`.

### Báo cáo & Xuất tệp (`/reports`)
- Tách khối monolith `3.486` dòng thành kiến trúc gọn (`report-helpers.ts`, `report-selector-panel.tsx`, `report-export-menu.tsx`, `report-management-tabs.tsx`, `report-preview-panels.tsx`, `reports-view.tsx`).
- **3 khu vực mạch lạc:** **Tạo & xem trước**, **Mẫu đã lưu**, **Lịch sử xuất** (quản trị lịch định kỳ & chính sách gửi thư tách vào mục gập theo quyền).
- **Chọn biểu mẫu theo 4 nhóm mục đích** kèm 4 lựa chọn nhanh thường dùng; bộ lọc hiển thị đúng theo từng loại báo cáo, giải thích rõ phạm vi cố định của *Dự báo 7 ngày* và mốc chốt của *Tồn kho hiện tại*.
- **1 nút chính "Xuất báo cáo"** mở hộp thoại rõ 3 lựa chọn: **Excel (.xlsx)** (+ *Tạo tệp nền* không giả %), **CSV (.csv)** (UTF-8 thuần), và **In / Lưu PDF (hộp thoại in trình duyệt)** kèm cảnh báo tường minh ngưỡng 5.000 dòng.
- **Vùng xem trước đầy đủ:** KPI tóm tắt, biểu đồ Recharts tương ứng cho từng loại báo cáo (`ReportPreviewChart` + `MultiBranchReportChart`), bảng có sắp xếp máy chủ (`sort_by`/`sort_dir`), phân biệt rõ dòng đang xem và tổng dòng toàn báo cáo, chế độ **Thẻ gọn** / **Bảng cuộn** trên Mobile, và khối Trợ lý AI gập gọn (0 lượt gọi thụ động).

---

## 3. Nâng cấp tệp Excel, CSV & Bản in

- **`xlsx_writer.py` & `report_xlsx_builder.py`:** chuẩn hóa phong cách Retail Signal bằng XlsxWriter; bổ sung **biểu đồ Excel gốc (OOXML native charts)** cho tất cả các báo cáo phân tích (`daily_revenue`, `period_revenue`, `product_performance`, `store_performance`, `variance_comparison`, `branch_profitability`, `multi_branch_consolidated`, `revenue_forecast_7d`); định dạng kiểu ô chuẩn (tiền tệ, số âm dạng số, ngày Excel `dd/mm/yyyy`, mã SP giữ số `0` đầu dạng text `@`, ô trống cho giá trị thiếu), `freeze_panes`, `autofilter`, conditional formatting cho cột chênh lệch, thiết lập vùng in A4 lặp tiêu đề, và trung hòa công thức trên chuỗi văn bản không tin cậy.
- **`globals.css` (`@media print`):** thiết lập khổ A4 ngang, ẩn sidebar/nút thao tác/bộ lọc, lặp tiêu đề bảng `thead`/`tfoot`, tránh cắt khối KPI, hiển thị số dòng in thực tế so với tổng số dòng báo cáo.

---

## 4. Danh sách tệp đã tạo / chỉnh sửa

### Backend (`services/api/`)
- `services/api/app/modules/analytics/repository.py`
- `services/api/app/modules/analytics/deep_service.py`
- `services/api/app/modules/analytics/branch_reports_builder.py`
- `services/api/app/modules/analytics/reports_schemas.py`
- `services/api/app/modules/analytics/reports_service.py`
- `services/api/app/modules/analytics/reports_router.py`
- `services/api/app/modules/analytics/xlsx_writer.py`
- `services/api/app/modules/analytics/report_xlsx_builder.py`
- `services/api/app/modules/metrics/service.py`
- `services/api/app/modules/metrics/router.py`
- `services/api/tests/analytics/test_analytics_reports_redesign_fixes.py` *(mới)*

### Frontend (`apps/web/`)
- `apps/web/src/app/globals.css`
- `apps/web/src/types/reports.ts`
- `apps/web/src/lib/api/client.ts`
- `apps/web/src/components/health/business-health-workspace.tsx`
- `apps/web/src/components/analytics/analytics-helpers.ts` *(mới)*
- `apps/web/src/components/analytics/analytics-filter-bar.tsx` *(mới)*
- `apps/web/src/components/analytics/analytics-overview-charts.tsx` *(mới)*
- `apps/web/src/components/analytics/analytics-breakdown-panel.tsx` *(mới)*
- `apps/web/src/components/analytics/analytics-deep-tools.tsx` *(mới)*
- `apps/web/src/components/analytics/analytics-view.tsx`
- `apps/web/src/components/reports/report-helpers.ts`
- `apps/web/src/components/reports/report-preview-panels.tsx`
- `apps/web/src/components/reports/report-export-menu.tsx` *(mới)*
- `apps/web/src/components/reports/report-selector-panel.tsx` *(mới)*
- `apps/web/src/components/reports/report-management-tabs.tsx` *(mới)*
- `apps/web/src/components/reports/reports-view.tsx`
- `apps/web/tests/unit/analytics-reports-redesign.test.mjs` *(mới)*

---

## 5. Kết quả kiểm thử thực tế đã chạy (sau lần sửa cuối)

| Hạng mục kiểm thử | Lệnh đã chạy | Kết quả thực tế |
|---|---|---|
| Frontend unit test mới | `node --test tests/unit/analytics-reports-redesign.test.mjs` | **PASS** (`5/5` pass) |
| Frontend unit test toàn dự án | `npm.cmd run test:unit` | `152/153` pass (`1` lỗi không liên quan tại `product-helpers.test.mjs` từ thay đổi song song của phân hệ Sản phẩm; test `plain-language` kiểm cấm từ kỹ thuật **PASS**) |
| TypeScript strict check | `npm.cmd run typecheck` | **PASS** (`TC_EXIT=0`, `0` lỗi) |
| ESLint (phạm vi sửa đổi & toàn repo) | `npx.cmd eslint src/components/analytics/ src/components/reports/ src/components/health/business-health-workspace.tsx` & `npm.cmd run lint` | **PASS** (`0` lỗi, `0` cảnh báo trên toàn bộ file sửa đổi; toàn repo `0` lỗi, `7` cảnh báo `<img>` có sẵn ở `website-admin`) |
| Production build Next.js + Docker local | `npm.cmd run build` & `docker compose -p retail-local --env-file .env.docker.local -f infra/compose.local.yml up -d --build --no-deps api web` | **PASS** (`47/47` route build thành công, `retail_local_api` cổng `8000` & `retail_local_web` cổng `3000` chạy ổn định) |
| Backend `pytest` nghiệp vụ & xuất tệp | `pytest tests/analytics/test_analytics_reports_redesign_fixes.py tests/analytics/test_deep_analytics_unit.py tests/analytics/test_metrics_api.py tests/analytics/test_report_46_xlsx_and_types.py tests/analytics/test_report_46_templates_jobs_delivery_postgres.py tests/analytics/test_targets_and_saved_views_postgres.py tests/test_multi_branch_reports_and_ai_trend_v5.py` | **25/25 ca kiểm thử PASS** (ghi chú: teardown `DROP SCHEMA CASCADE` trên PostgreSQL cục bộ gặp giới hạn cấu hình `max_locks_per_transaction` của máy chủ DB test ở ca cuối; toàn bộ assertion nghiệp vụ đều đạt) |
| Kiểm chứng tệp xuất & đối soát 1-1 | `generate_export_evidence.py` (dữ liệu thử nghiệm cô lập) | **PASS** (`EVIDENCE_EXIT=0` — khớp 1-1 doanh thu `2.350.000 ₫`, `4` đơn duy nhất, `1` biểu đồ Excel gốc mỗi workbook, `freeze_panes=true`, `autofilter=true`, `print_setup=true`, giữ số `0` đầu mã SP, `0` số âm bị lỗi chuỗi, trung hòa công thức `=SUM(1+1)` an toàn) |
| Kiểm chứng trình duyệt thật | Desktop `1440x900`, Tablet `768x1024`, Mobile `375x812` trên `http://127.0.0.1:3000` | **PASS** (`0px` tràn ngang trên cả 3 kích thước; 9 cột `current_inventory` vừa khít `1127px`; sắp xếp máy chủ hoạt động; hộp thoại Xuất báo cáo hiển thị đủ & trung thực ngưỡng in; `<select>` căn giữa 1 mũi tên; Radar 6 trụ cột hiển thị rõ) |

---

## 6. Bằng chứng ảnh chụp & tệp xuất kiểm chứng

- **Ảnh trước chỉnh sửa:** `C:\Users\vuduc\.gemini\antigravity\brain\ee4a6dce-00f7-4515-9527-462266f0587b\before_screenshots\` (`before_analytics_desktop.png`, `before_analytics_health_desktop.png`, `before_analytics_mobile.png`, `before_reports_desktop.png`, `before_reports_inventory_desktop.png`, `before_reports_mobile.png`)
- **Ảnh sau chỉnh sửa:** `C:\Users\vuduc\.gemini\antigravity\brain\ee4a6dce-00f7-4515-9527-462266f0587b\after_screenshots\` (`after_analytics_desktop.png`, `after_analytics_health_desktop.png`, `after_analytics_mobile.png`, `after_reports_desktop.png`, `after_reports_inventory_desktop.png`, `after_reports_export_dialog_desktop.png`, `after_reports_mobile.png`, `after_reports_mobile_top.png`)
- **Tệp xuất kiểm chứng & báo cáo đối soát:** `C:\Users\vuduc\.gemini\antigravity\brain\ee4a6dce-00f7-4515-9527-462266f0587b\export_evidence\` (`daily_revenue_verified.xlsx`, `period_revenue_verified.xlsx`, `product_performance_verified.xlsx`, `variance_comparison_verified.xlsx`, `product_performance_verified.csv`, `variance_comparison_verified.csv`, `reconciliation_summary.json`)

---

## 7. Hạn chế còn tồn tại & Lưu ý trung thực

1. **Dữ liệu doanh thu cục bộ hiện đang trống (0 đơn bán sau đợt reset vận hành):** vì `student_retail_v2_1` hiện có `0` đơn bán và `29.778` dòng tồn kho, các trạng thái có doanh thu (biểu đồ đường đa ngày, ABC/XYZ, thác nước PVM, xuất Excel/CSV nhiều dòng bán hàng) được kiểm chứng bằng bộ dữ liệu thử nghiệm cô lập trong `pytest` và `generate_export_evidence.py`, còn trạng thái rỗng và bảng tồn kho lớn (`29.778` dòng) được kiểm chứng trực tiếp trên giao diện live.
2. **Báo cáo `revenue_forecast_7d` trên môi trường cục bộ:** hiện trả `HTTP 404` (*"Chưa có mô hình dự báo nào được kích hoạt."*) do chưa có phiên bản mô hình dự báo active trên tập dữ liệu sau reset; UI đã hiển thị thông báo phạm vi và trạng thái lỗi thân thiện, không tạo bộ lọc giả.
3. **Các bài kiểm thử có sẵn bị ảnh hưởng từ nhánh song song khác (ngoài phạm vi nhiệm vụ này):** `tests/analytics/test_reports_api.py::test_inventory_report_multi_namespace_isolation_no_duplication_and_rbac`, `tests/test_executive_dashboard_excel.py`, và `apps/web/tests/unit/product-helpers.test.mjs` đang lệch với các thay đổi `ORG-45` và cột ảnh/`Mã tham chiếu` sản phẩm của luồng song song.
4. **Nhãn trục bán kính Radar (`100`):** trên `PolarRadiusAxis angle={30}` giá trị `100` nằm gần chữ `"L"` của `"Lợi nhuận"` (nhưng đã tách hoàn toàn khỏi `"Doanh thu"`).
5. **Chưa tự động `git push` và chưa tự deploy lên `https://retail.ducnamdev.site`** chờ xác nhận của người dùng khi các thay đổi song song trong workspace đã chốt.
