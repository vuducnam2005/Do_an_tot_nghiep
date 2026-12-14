# V5-P7 — Thiết Kế Lại Toàn Diện Trang Dashboard & Hệ Thống Bộ Lọc

> **LỆNH THỰC THI CHO ANTIGRAVITY:** Trực tiếp triển khai trọn gói **Giai đoạn 7** của [MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md](../../MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md): thiết kế lại hoàn toàn trang **`/dashboard`** thành bàn điều hành bán lẻ đa chi nhánh chuẩn **Enterprise SaaS (`DESIGN.md` — Retail Signal)**, phân tách rạch ròi chế độ **Tổng thể toàn chuỗi ↔ Chi tiết từng chi nhánh**, tích hợp đầy đủ **Doanh thu · Giá vốn · Lợi nhuận gộp · Biên lãi % · Sức khỏe Doanh nghiệp · AI Ngữ cảnh**, bộ lọc thông minh 1 dòng đồng bộ URL, và tái cấu trúc `dashboard-view.tsx` (hiện 4.520 dòng) thành các component modular gọn sạch, tải nhanh (`< 1s` hiện KPI).

---

## 1. Mục tiêu & Ngữ cảnh

- **Workspace:** `D:\luufilecode\DoAnTotNghiep`.
- **Đầu vào bắt buộc:** Đọc `docs/orchestration/handovers/V5-P6.md` (xác nhận `V5-P1..P6` đã `PASS` đầy đủ).
- **Yêu cầu cốt lõi của người dùng:**
  - *“Phân chia rõ ràng dashboard là xem tổng thể các chi nhánh, và xem doanh thu từng chi nhánh.”*
  - *“Thiết kế lại trang dashboard với những tính năng phù hợp, những bộ lọc hợp lý với các tính năng vừa liệt kê ở trên.”*
- **Thành quả cuối GĐ 7:**
  1. **Dual-Mode Scope Header** nổi bật ở đầu `/dashboard`:
     - **Admin (`ALL_LOCATIONS`):** chuyển 1 chạm giữa **`Toàn chuỗi (N chi nhánh)`** ↔ **`Từng chi nhánh`** (chọn nhanh hoặc bấm trực tiếp vào bất kỳ dòng chi nhánh nào trên bảng so sánh).
     - **Quản lý / Nhân viên Chi nhánh (`SCOPED`):** khóa cứng hiển thị thẻ định danh chi nhánh mình kèm trạng thái chốt sổ hôm nay, tuyệt đối không thấy nút Toàn chuỗi hay số liệu chi nhánh khác.
  2. **Smart Dashboard Filter Bar 1 dòng** (desktop) / drawer gọn `< 64px` (mobile): khoảng ngày + presets (`7N/30N/90N/Tháng này/Quý này/Toàn kỳ`), chế độ so sánh (`Kỳ liền trước / Cùng kỳ / Không so sánh`), độ chi tiết (`Ngày / Tuần / Tháng`), và popover `Bộ lọc nâng cao` (`Danh mục`, `Kênh bán`, `Nhóm biên lợi nhuận`, `Sản phẩm`), đồng bộ 2 chiều với URL query params & drill-down.
  3. **6 KPI Tài chính & Vận hành trọng tâm:** Tổng Doanh thu (Navy Hero) · Tổng Giá vốn (COGS) · Lợi nhuận gộp & Biên lãi % (Teal) · Đơn hàng & AOV · Chỉ số Sức khỏe Doanh nghiệp `0–100` · Dự báo 7 ngày / Cảnh báo ưu tiên *(tự động thích ứng ẩn Giá vốn/Lợi nhuận khi user thiếu `finance:view_cost`)*.
  4. **Khối Chi nhánh thích ứng theo chế độ:** Toàn chuỗi hiện Biểu đồ cột so sánh Doanh thu–Lợi nhuận theo chi nhánh + Bảng xếp hạng chi nhánh (có click drill-down & nút AI từng chi nhánh); 1 Chi nhánh hiện Hồ sơ Sức khỏe 6 trụ cột + Tiến độ mục tiêu + Tồn kho cảnh báo + Chốt sổ ngày.
  5. **Dải `PageAiInsightBar` + Biểu đồ Xu hướng Đa lớp (`Doanh thu · Giá vốn · Lợi nhuận · Dự báo`) + Top Sản phẩm theo Lợi nhuận/Biên mỏng + 2 Tab chuyên sâu nạp lười.**
  6. **Tái cấu trúc sạch sẽ `dashboard-view.tsx`:** tách thành các file modular `< 400` dòng, xóa code/import thừa ngay trong lát sửa, giữ tương thích ngược 100% với layout cá nhân đã lưu (`DashboardBuilderDrawer`) & `DashboardSnapshotModal`.

---

## 2. Ràng buộc bất biến

1. Đọc `AGENTS.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`. **TUYỆT ĐỐI KHÔNG tắt/restart `9router :20128`.**
2. **Thẩm mỹ Retail Signal nghiêm ngặt:** giao diện sáng thoáng `#F4F7FB` canvas / `#FFFFFF` surface / `#DCE5EF` border, Navy `#102A43`, Cobalt `#2457D6`, Teal `#0F766E`, Amber `#B45309` (tương phản đạt WCAG AA), font `Be Vietnam Pro`, bắt buộc `tabular-nums` cho mọi số tiền/tỷ lệ; không glassmorphism, không neon, không hiệu ứng giả.
3. **Không có bất kỳ nhãn "demo/giả lập/synthetic/mock" hay mã debug kỹ thuật nào trên UI.**
4. **Hiệu năng & Tránh spam API:**
   - Lịch tải 3 tầng có `AbortController` (tương thích hoàn toàn React StrictMode, chống race condition khi đổi bộ lọc nhanh).
   - Tổng số API call lần mở đầu của Admin `<= 14` request; **`0` lượt gọi LLM thụ động**; **`0` lỗi `403`** cho `branch_manager`, `branch_staff`, `analyst`, `viewer`.
5. **Đủ trạng thái & Trợ năng:** Loading / Empty / Error + nút Thử lại độc lập từng khối; bảng thay thế cho hover biểu đồ; `Escape` đóng mọi popover/drawer; `0px` tràn ngang tại `1920`, `1440`, `1280`, `768`, `375` và zoom `200%` (`720×450`).

---

## 3. Tài liệu & Mã nguồn cần đọc trước khi sửa

- `AGENTS.md`, `DESIGN.md`, `docs/orchestration/MASTER_PLAN_MULTI_BRANCH_PROFIT_AI_V5.md` (GĐ 7), `docs/orchestration/handovers/V5-P6.md`.
- `apps/web/src/app/dashboard/page.tsx`
- Toàn bộ `apps/web/src/components/dashboard/*`
- `apps/web/src/components/health/business-health-summary-card.tsx`
- `apps/web/src/components/ai/{page-ai-insight-bar.tsx, inline-entity-ai-button.tsx}`
- `apps/web/src/lib/api/client.ts`

Áp dụng skills: `retail-dashboard-builder`, `retail-frontend-design`, `ui-ux-pro-max`, `frontend-design`, `vercel-react-best-practices`, `retail-quality-assurance`, `ponytail`.

---

## 4. Đặc tả Triển khai Chi tiết

### Bước 4.1 — Thiết kế Hook Tải Dữ Liệu 3 Tầng (`use-dashboard-data.ts`)
Tạo `apps/web/src/components/dashboard/use-dashboard-data.ts`:
- **Tầng 1 (Tức thì — Above the Fold, gọi song song 2–3 API nhẹ):**
  - `GET /api/v1/dashboard/branch-overview` (trả KPI doanh thu/giá vốn/lợi nhuận/đơn hàng + danh sách tất cả chi nhánh + tăng trưởng kỳ trước trong 1 request!)
  - `GET /api/v1/health-analytics/overview` (trả điểm sức khỏe 6 trụ cột & Branch Health Scorecard — `0` LLM)
  - `GET /api/v1/analytics/overview` (hoặc `/metrics/query` cho chuỗi xu hướng, danh mục, top sản phẩm theo `margin_band` & `location_id`)
- **Tầng 2 (Sau Tầng 1 hoàn tất — dưới nếp gấp):**
  - Dự báo theo phạm vi (`fetchLatestForecast` khi Toàn chuỗi hoặc `fetchScopedForecastLatest` khi 1 Chi nhánh — chỉ gọi nếu user có `forecasting:view`)
  - Khuyến nghị ưu tiên / bất thường (chỉ gọi theo quyền thực tế, không bao giờ gây `403`)
- **Tầng 3 (Nạp lười khi người dùng bấm mở tab chuyên sâu):**
  - Tab 1 (`Vận hành & Cảnh báo`): chi tiết cảnh báo, tồn kho/chuyển kho, chốt sổ ngày.
  - Tab 2 (`Mục tiêu & Biến động`): tiến độ mục tiêu (`business_targets`) và cầu nối biến động Giá–Lượng (`deep_analytics`).
- Đảm bảo mọi đổi filter/chi nhánh đều hủy request cũ bằng `AbortController` và cập nhật đồng bộ URL query (`?scope=chain|branch&location_id=...&start_date=...&end_date=...&compare_mode=...&grain=...&category=...&channel=...&margin_band=...&product_id=...`).

### Bước 4.2 — Xây dựng Các Component Modular Mới Của `/dashboard`
1. **`dashboard-scope-header.tsx`:**
   - Khi `ALL_LOCATIONS`: Segmented toggle nổi bật **`Toàn chuỗi (N chi nhánh)`** | **`Từng chi nhánh`** + dropdown chọn chi nhánh hiển thị tên chi nhánh + doanh thu tóm tắt; khi đang ở chế độ 1 chi nhánh có nút `← Quay lại Toàn chuỗi`.
   - Khi `SCOPED`: Thẻ cố định sang trọng **`Chi nhánh: <Tên> · Mã <Code>`** + huy hiệu trạng thái chốt sổ hôm nay (`Đã chốt sổ` / `Chưa chốt sổ` kèm link tới `/branch-ops` cho `branch_manager`).
2. **`dashboard-smart-filter-bar.tsx`:**
   - Desktop 1 dòng gọn gàng:
     - Trái: Nút khoảng thời gian (presets `7N`, `30N`, `90N`, `Tháng này`, `Quý này`, `Toàn kỳ` + lịch tùy chỉnh), Select `So sánh`, Select `Gộp theo`, Nút `Bộ lọc thêm (N)` mở popover chứa `Danh mục`, `Kênh bán`, `Nhóm biên lợi nhuận`, `Sản phẩm`.
     - Phải: Nút nổi bật **`Phân tích AI`** (mở `ContextualAiDrawer` cho trang `dashboard`), menu **`Xuất báo cáo`** (Excel/CSV trỏ đúng `multi_branch_consolidated` hoặc báo cáo chi nhánh đang xem), nút **`Tùy chỉnh`** (mở `DashboardBuilderDrawer` / `DashboardSnapshotModal`), nút **`Làm mới`**.
   - Dải chip bộ lọc đang kích hoạt (chỉ hiện khi có filter phụ, bấm `×` để gỡ từng bộ lọc hoặc `Xóa bộ lọc`).
3. **`dashboard-kpi-strip.tsx`:**
   - Lưới responsive 6 thẻ (`1280px`: `3×2`; `1440px+`: `6` cột với Hero Doanh thu rộng hơn nhẹ; `mobile`: `1` cột / `2` cột gọn):
     1. **Tổng Doanh thu** (Hero Card `#102A43`, chữ trắng, `%` so kỳ trước).
     2. **Tổng Giá vốn hàng bán** (kèm badge `% độ phủ giá gốc`; ẩn tự động nếu không có `finance:view_cost`).
     3. **Lợi nhuận gộp & Biên lãi** (nhấn Teal `#0F766E`: tiền lãi gộp + pill `Biên XX,X%` + chênh lệch điểm % so kỳ trước; ẩn nếu không có `finance:view_cost`).
     4. **Đơn hàng & Giá trị đơn TB** (số đơn duy nhất + AOV).
     5. **Sức khỏe Doanh nghiệp** (điểm `XX/100` + xếp hạng màu semantic + bấm nhảy xuống khối sức khỏe hoặc `/analytics?tab=health`).
     6. **Dự báo 7 ngày tới** (hoặc **Cảnh báo cần xử lý** khi đang lọc sâu không áp dụng dự báo).
   - Mọi thẻ KPI có liên kết drill-down giữ nguyên bộ lọc đang chọn.
4. **`dashboard-branch-comparison-section.tsx`:**
   - **Ở Chế độ Toàn chuỗi (`scope === "chain"`):**
     - Cột trái (5/12): **Biểu đồ cột ngang Recharts** so sánh song song `Doanh thu` (`#2457D6`) và `Lợi nhuận gộp` (`#0F766E`) từng chi nhánh, tooltip chuẩn VND.
     - Cột phải (7/12): **Bảng Xếp Hạng Chi Nhánh** gồm cột `Chi nhánh`, `Doanh thu`, `Giá vốn`, `Lợi nhuận gộp`, `Biên %`, `Tăng trưởng`, `Sức khỏe`, `Chốt sổ`, và 2 thao tác: bấm dòng/nút **`Xem chi tiết →`** (chuyển ngay sang Chế độ 1 Chi nhánh!) và **`InlineEntityAiButton`** (AI phân tích nhanh chi nhánh đó!). Dòng cuối hiển thị tổng đối soát khớp `100%` toàn chuỗi.
   - **Ở Chế độ 1 Chi nhánh (`scope === "branch"`):**
     - Cột trái (6/12): **`BusinessHealthSummaryCard`** của đúng chi nhánh đang xem (6 trụ cột + nút `AI chẩn đoán sức khỏe chi nhánh`).
     - Cột phải (6/12): **Hồ sơ Vận hành Chi nhánh** (Tiến độ mục tiêu doanh thu/lợi nhuận chi nhánh, Tồn kho dưới ngưỡng/hết hàng tại chi nhánh, Trạng thái chốt sổ gần nhất + nút đi nhanh sang `/branch-ops` & `/inventory`).
5. **`revenue-profit-trend-chart.tsx` (nâng cấp từ `revenue-trend-chart.tsx`):**
   - 3 nút chuyển chuỗi rõ ràng ngay trên header biểu đồ: **`Doanh thu & Lợi nhuận`** *(mặc định khi có quyền `finance:view_cost`)* | **`So sánh kỳ trước`** | **`Xu hướng & Dự báo ML`**.
   - Vạch phân tách dự báo `Bắt đầu dự báo`, dải bất định từ artifact thật, bảng dữ liệu trợ năng mở/đóng được, không re-mount khi hover.
6. **`category-breakdown-card.tsx` (nâng cấp):**
   - Giữ đối soát Donut `100,0%` (`Top 5 + Khác`), bổ sung hiển thị **`Biên lãi %`** cho từng danh mục (khi có `finance:view_cost`) và click lọc nhanh theo danh mục.
7. **`top-products-profit-table.tsx` (nâng cấp từ `top-products-table.tsx`):**
   - 3 tab lọc nhanh: **`Lợi nhuận cao nhất`** | **`Doanh thu cao nhất`** | **`Biên mỏng & Bán lỗ`**.
   - Hiển thị rõ: `Sản phẩm`, `Giá gốc`, `Giá bán`, `SL bán`, `Doanh thu`, `Lợi nhuận gộp`, `Biên lãi %`, nút `InlineEntityAiButton` (AI phân tích sản phẩm) và link mở `/products`.
8. **Tích hợp `PageAiInsightBar` (từ GĐ 6):** đặt ngay dưới dải 6 KPI, tự đổi bộ gợi ý thông minh giữa chế độ Toàn chuỗi và chế độ 1 Chi nhánh.
9. **Dọn dẹp mã nguồn ngay trong lát sửa:** Cập nhật `dashboard-view.tsx` làm orchestrator mỏng (< 350 dòng), xóa bỏ các component/helper/CSS chết của dashboard cũ đã được thay thế (sau khi kiểm bằng `rg` không còn caller ngoài `/dashboard`).

---

## 5. Cổng Kiểm Chứng Bắt Buộc (Gate 7)

1. Cập nhật & bổ sung Web unit tests trong `apps/web/tests/unit/dashboard-helpers.test.mjs` cho:
   - Parse/serialize URL query mới (`scope`, `location_id`, `margin_band`).
   - Tự động khóa `SINGLE_BRANCH` khi `locationAccessMode === "SCOPED"`.
   - Ẩn KPI giá vốn/lợi nhuận khi `canViewCost === false`.
2. Chạy đầy đủ kiểm tra Frontend:
   - `npm.cmd run test:unit`
   - `npm.cmd run lint` (`0` lỗi/cảnh báo mới)
   - `npm.cmd run typecheck` (`0` lỗi)
   - `npm.cmd run build` (build thành công toàn bộ routes)
3. Kiểm tra trực tiếp `/dashboard` trên trình duyệt thật (`http://127.0.0.1:3000/dashboard`):
   - Kiểm chuyển qua lại mượt mà giữa **Toàn chuỗi** ↔ **Cửa hàng An Bình** ↔ **Cửa hàng Bình Minh**, kiểm đối soát số liệu.
   - Kiểm `0px` tràn ngang trên `1920`, `1440`, `1280`, `768`, `375` và zoom `200%` (`720×450`).
   - Kiểm `passivePaidAiCalls == 0`, tổng số API call Admin `<= 14`, và `0` lỗi console/network.
4. Kiểm tra `9router :20128` còn sống nguyên trạng.
5. Ghi handover tại `docs/orchestration/handovers/V5-P7.md`.

---

## 6. Định dạng Báo cáo Kết thúc

Báo cáo đủ 6 mục chuẩn `AGENTS.md` §10, nêu rõ số lượng dòng rút gọn của `dashboard-view.tsx`, số API call thực đo và kết quả responsive trên 6 khung hình.
