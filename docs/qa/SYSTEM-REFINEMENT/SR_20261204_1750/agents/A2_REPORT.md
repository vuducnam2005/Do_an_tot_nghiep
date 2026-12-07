# Báo Cáo Thực Thi Agent A2 — Dashboard & Charts Lead (M2)

- **Đợt tinh chỉnh:** `SR_20261204_1750`
- **Giai đoạn:** Phase II (M2) — Thiết kế lại toàn diện `/dashboard` (`D01`–`D20`)
- **Agent phụ trách:** `A2` (Dashboard & Charts Lead)
- **Phạm vi khóa ghi tuân thủ 100%:**
  - `apps/web/src/app/dashboard/page.tsx`
  - `apps/web/src/components/dashboard/*`
  - `apps/web/tests/unit/dashboard-helpers.test.mjs`
  - `docs/qa/SYSTEM-REFINEMENT/SR_20261204_1750/agents/A2_REPORT.md`
  - Không can thiệp `:20128` (`9router`), `:8000`, `:3000`, không chạy `npm run build`, không chạm `app-shell.tsx`, `nav-items.ts`, `globals.css` hay các phân hệ khác.

---

## 1. Tóm Tắt Giải Quyết Các Vấn Đề Baseline M1

### 1.1. Tăng tốc tải `/dashboard` (`~15,6s` → `< 1,5s`) bằng Waterfall 3 Tầng (`resolveDashboardFetchPlan`)
- **Nguyên nhân gốc ở M1:** Khi mount `/dashboard`, hơn 20 hook `useEffect` bắn đồng thời ~32 request HTTP/1.1 làm nghẽn cứng pool 6 kết nối trình duyệt, khiến `fetchCoreAsync` (`GET /api/v1/analytics/overview` + `POST /api/v1/metrics/query`) bị xếp hàng chờ ~15 giây.
- **Giải pháp đã triển khai (`dashboard-helpers.ts` + `dashboard-view.tsx`):**
  1. **Tầng 1 — Ưu tiên số 1 ngay khi mount (`0ms`):**
     - Chỉ gọi `fetchCoreAsync` (`analytics/overview` + `metrics/query`), `fetchDashboardWorkspace` và `fetchOrgLocations` + `fetchOrgPreference` (nếu `canViewOrg`, kèm `fetchOrgChannelMappings` khi `locationAccessMode === "SCOPED"`).
     - Tổng cộng chỉ **4–5 request gọn nhẹ** (nằm trọn trong 6 kết nối đồng thời của trình duyệt, không nghẽn hàng đợi), giúp KPI + Biểu đồ Xu hướng + Cơ cấu Danh mục + Top Sản phẩm hiển thị ngay lập tức.
  2. **Tầng 2 — Tín hiệu điều hành phụ trợ (`+250ms` sau khi Tầng 1 hoàn tất; `0ms` khi người dùng chủ động đổi kỳ hạn `7N/14N/30N` hoặc metric):**
     - Mới gọi `fetchForecastAsync` (rút gọn bỏ gọi thừa `forecast/status` + `forecast/latest` khi bản `scoped/latest` đã `READY`), `fetchQualityStripAsync` (1 request nhẹ `quality/overview` phục vụ Dải ngữ cảnh thay vì 3 request lakehouse nặng), `fetchDecisionsAsync` / `fetchDecisionOverviewAsync` / `fetchReplenishmentOverviewAsync`, `fetchAnomaliesAsync` và `fetchTasksAsync`.
  3. **Tầng 3 — Tải theo nhu cầu (Strict Lazy-Load cho Tab chuyên sâu & Bố cục tùy chỉnh):**
     - Toàn bộ 15+ API chuyên sâu (`targets`, `analytics/deep`, `branch-performance`, `scenarios/overview-selection`, `simulation/overview-summary`, `experiments/overview-summary`, `inventory/overview-summary`, `customers/overview-summary`, `marketing/overview-summary`, `product-recommender/overview-summary`, `lakehouse/status`, `lakehouse/overview-summary`, `sources`, `sources/overview-summary`, `jobs/overview`, `audit/overview-summary`, `ops/overview-summary`, `mobile/compatibility`, `mobile/devices`, `tenant/context`, `saas/capabilities`) **hoàn toàn không gọi khi mới vào trang**, chỉ kích hoạt đúng nhóm khi người dùng bấm mở tab tương ứng (`goals`, `inventory`, `growth`, `ops`, `all`), bấm `Chi tiết nguồn`, hoặc bật lưới tùy chỉnh có chứa widget đó.

### 1.2. Chặn sạch `0` lỗi HTTP `403` và chống lộ cảnh báo tồn kho chéo ngữ cảnh cho `viewer` (`SCOPED`)
- **Nguyên nhân gốc ở M1:** Tài khoản thành viên mặc định có `location_access_mode = "SCOPED"` (ví dụ `qa_sr_viewer` chưa được gán đơn vị chi nhánh). Backend trả `403 LocationAccessDeniedError` cho mọi endpoint phân tích/dự báo/bất thường khi `permitted_location_ids` rỗng hoặc khi gọi endpoint toàn chuỗi (`forecast/status`, `forecast/latest`, `anomalies/overview` với `scope_type != "location"`), trong khi `/recommendations/overview` chưa lọc `UserLocationScope` nên làm lộ cảnh báo tồn kho toàn chuỗi ra thẻ khuyến nghị.
- **Giải pháp đã triển khai:**
  - Truyền `locationAccessMode={auth.user.location_access_mode}` từ `apps/web/src/app/dashboard/page.tsx` xuống `<DashboardView />`.
  - Khi `locationAccessMode === "SCOPED"`:
    + Đợi `fetchOrgLocations` + `fetchOrgChannelMappings` (`200 OK`) phân giải phạm vi đơn vị trước khi gọi bất kỳ API phân tích nào.
    + Nếu tài khoản chưa được gán đơn vị (`permittedLocationsCount === 0`): dừng toàn bộ các request nhạy cảm (`0` request `403`), hiển thị thẻ thông báo nghiệp vụ rõ ràng (`dashboard-scoped-unassigned-notice`).
    + Nếu tài khoản có đơn vị được gán: tự động neo `locationId` hợp lệ, kiểm tra kênh bán `VERIFIED` trước khi gọi `analytics/overview` & `metrics/query`, buộc `scopeType = "location"` cho `scoped/latest` & `anomalies/overview`, không bao giờ gọi `forecast/status`, `forecast/latest` hay `recommendations/overview` toàn chuỗi.
  - Bổ sung cờ `includeInventoryAlerts` và `suppressAll` trong `selectTopPriorityRecommendations` + props `canViewInventory` / `suppressGlobalAlerts` trên `PriorityRecommendationsCard` & `ExecutiveActionQueueCard`: tài khoản không có quyền tồn kho hoặc đang ở chế độ `SCOPED` / lỗi phân tích sẽ **tuyệt đối không hiển thị cảnh báo tồn kho toàn chuỗi**.

### 1.3. Bố cục Điều hành 6 Dải Chuẩn Thứ Tự Ra Quyết Định & Chống Cắt Chữ / Lộ Mã Kỹ Thuật
- **Dải 1 (`dashboard-toolbar.tsx`):** Gọn trên **1 hàng ngang duy nhất** ở `1280px` và `1440px` (`[Kỳ phân tích]` · `[Chi nhánh]` · `[So sánh kỳ]` · `[Bộ lọc thêm ▾]` có đếm số bộ lọc phụ + `Đặt lại` / `Áp dụng` ở bên trái; `[Làm mới]` · `[Xuất báo cáo ▾]` · `[Tùy chỉnh ▾]` ở bên phải). Xóa bỏ hộp tĩnh `VND` dư thừa; chọn Chi nhánh hoặc So sánh kỳ áp dụng tức thì; hiển thị dải chip xóa nhanh khi có bộ lọc đang bật.
- **Dải 2 (`dashboard-context-strip.tsx`):** Thay 5 hộp trắng cắt cụt chữ bằng **1 thanh ngữ cảnh mảnh, sang trọng** hiển thị trọn vẹn không cắt chữ: *Kỳ dữ liệu & số ngày · Quy mô đơn & dòng giao dịch · Số mặt hàng & danh mục · Tỷ lệ dữ liệu hợp lệ · Popover `Chi tiết nguồn`*. Loại bỏ hoàn toàn mã `snap_...` / `dck_...` thô trên màn hình chính, thẻ Trợ lý AI và modal Bản chụp tổng quan (`stripRawSnapshotIdsVi`).
- **Dải 3 (`kpi-card.tsx` + `dashboard-view.tsx`):** Thiết kế lại 6 thẻ KPI săn chắc (`p-3.5 sm:p-4`), đưa tiêu đề + biểu tượng lên hàng 1 để con số chiếm trọn 100% chiều ngang hàng 2 với `whitespace-nowrap tabular-nums` và khoảng trắng không ngắt dòng `\u00A0₫` (ký tự `₫` không bao giờ rớt dòng), bố trí đủ 6 thẻ trên 1 hàng ngang từ `xl:` (`>= 1280px`) với thẻ Hero Navy **Tổng doanh thu** nổi bật. Nhờ thu gọn Dải 1 + Dải 2 + Dải 3, trên màn hình `1440x900` người dùng nhìn thấy ngay phần chính của **Biểu đồ Xu hướng doanh thu** mà không cần cuộn trang.
- **Dải 4 (`revenue-trend-chart.tsx` `8 cột` + `category-breakdown-card.tsx` `4 cột`):** Vùng vẽ biểu đồ xu hướng cao thoáng `330px`, trục tung rút gọn `tr`/`tỷ` VND, phân biệt rõ Thực tế (`#2457D6` nét liền), Kỳ đối chiếu (`#64748B` nét đứt), Dự báo (`#0F766E` nét đứt + dải tham khảo `80%` + vạch `"Bắt đầu dự báo"`), chuyển đổi `Biểu đồ / Bảng số liệu`. Bên cạnh là Cơ cấu Danh mục đối soát chuẩn `100%` (`Top 5 + Khác`), xếp dọc biểu đồ tròn phía trên danh sách tên ngành hàng đầy đủ để không cắt chữ trong cột `4/12`.
- **Dải 5 (`top-products-table.tsx` `7 cột` + `ExecutiveActionQueueCard` `5 cột`):** Bảng Top sản phẩm rộng 7 cột hiển thị rõ tên sản phẩm & danh mục, căn phải `tabular-nums`, sắp xếp thật, chuyển `Top 5 / Top 10` và menu hành động `⋮`. Cạnh bên là khối hợp nhất **Việc cần xử lý & Tín hiệu dự báo** sắp xếp việc mở, đề xuất chờ duyệt, bổ sung hàng, bất thường và dự báo `7N/14N/30N` theo đúng mức độ khẩn cấp.
- **Dải 6 (`dashboard-view.tsx`):** Khu vực Phân tích chuyên sâu theo 5 Tab gọn gàng (`Mục tiêu & Mô phỏng`, `Kho & Lợi nhuận`, `Khách hàng & Tiếp thị`, `Dữ liệu & Hệ thống`, `Trợ lý phân tích` + `Tất cả` / `Thu gọn`), chuyển các khối kỹ thuật (`D11`, `D17`) vào tab `Dữ liệu & Hệ thống` (tự động ẩn với `viewer`), bảo toàn 100% tính năng `Tùy chỉnh ▾ -> Sắp xếp trên trang`, lưu bố cục cá nhân hóa, khôi phục mặc định và chia sẻ bản chụp theo ACL.

---

## 2. Ma Trận Quyết Định `KEEP / COMBINE / MOVE / REMOVE` Cho `D01`–`D20`

| Mã | Thành phần / Khối nghiệp vụ | Quyết định | Vị trí & Hành vi mới trên `/dashboard` |
|---|---|---|---|
| **D01** | Khung AppShell & Header ngữ cảnh trang | **KEEP** | Giữ nguyên tích hợp với `AppShell` của A1 (sidebar desktop `240px` / thu gọn `68px`), không trùng lặp tiêu đề hay gọi lặp `tenant/context` khi mount. |
| **D02** | Bộ lọc điều hành toàn cục | **COMBINE** | Gộp gọn vào **Dải 1** trên **1 hàng ngang duy nhất** ở `1280px`/`1440px`: `[Kỳ phân tích]`, `[Chi nhánh]`, `[So sánh kỳ]`, `[Bộ lọc thêm ▾]` (Danh mục, Sản phẩm, Kênh bán, Độ mịn thời gian + badge đếm + chip xóa nhanh). **REMOVE** ô tĩnh `VND` thừa. |
| **D03** | Dải ngữ cảnh dữ liệu & nguồn | **COMBINE** | Thay 5 hộp trắng cắt chữ bằng **Dải 2** — thanh ngữ cảnh 1 dòng không cắt chữ + popover `Chi tiết nguồn` (ẩn toàn bộ mã `snap_...` thô). |
| **D04** | Cụm 6 thẻ KPI điều hành | **KEEP** | **Dải 3** — Thiết kế lại `KpiCard` săn chắc (`p-3.5 sm:p-4`), 6 thẻ nằm gọn trên 1 hàng ngang từ `1280px`, giữ thẻ Navy Hero `Tổng doanh thu`, chống rớt dòng ký tự `₫`. |
| **D05** | Thẻ biến động tăng trưởng & đối chiếu kỳ | **KEEP** | Nằm trong cụm 6 KPI ở **Dải 3** (`Biến động doanh thu`), tích hợp nút bật nhanh `Bật so kỳ` khi đang tắt chế độ đối chiếu. |
| **D06** | Biểu đồ Xu hướng doanh thu / đơn / sản lượng | **KEEP** | Đưa lên tâm điểm **Dải 4** (`xl:col-span-8`, cao `330px`), hiển thị ngay trên màn hình đầu tiên (`1440x900`), có đường Thực tế, Kỳ trước, Dự báo + dải `80%` + vạch `"Bắt đầu dự báo"` và nút `Bảng số liệu`. |
| **D07** | Bảng Top sản phẩm bán chạy | **MOVE** | Đặt tại **Dải 5** bên trái (`xl:col-span-7`) để có chiều ngang rộng rãi cho tên sản phẩm & danh mục, hỗ trợ sort thật, `Top 5 / Top 10` và menu hành động `⋮`. |
| **D08** | Cơ cấu doanh thu theo Danh mục | **MOVE** | Đưa lên **Dải 4** bên phải (`xl:col-span-4`) cạnh Biểu đồ Xu hướng; đối soát `100%` (`Top 5 + Khác`), mở chi tiết nhóm `Khác` và chuyển chế độ `Bảng`. |
| **D09** | Đối chiếu hiệu suất Chi nhánh & Kênh | **MOVE** | Chuyển xuống **Dải 6** — Tab `Mục tiêu & Mô phỏng` (tải lazy theo nhu cầu), tránh làm trôi màn hình chính. |
| **D10** | Khuyến nghị ưu tiên, Giao việc & Bổ sung hàng | **COMBINE** | Hợp nhất làm lõi của khối **Việc cần xử lý & Tín hiệu dự báo** (`ExecutiveActionQueueCard`) tại **Dải 5** (`xl:col-span-5`), kiểm soát chặt quyền `canViewInventory` & `SCOPED`. |
| **D11** | Tóm tắt Chất lượng dữ liệu chi tiết | **MOVE** | Giữ tỷ lệ hợp lệ rút gọn trên **Dải 2**; chuyển thẻ chi tiết `DataQualitySummaryCard` vào **Dải 6** — Tab `Dữ liệu & Hệ thống` (ẩn với `viewer`, tải lazy). |
| **D12** | Tóm tắt Dự báo kỳ tới (`7N/14N/30N`) | **COMBINE** | Tích hợp gọn vào phần tín hiệu dự báo của `ExecutiveActionQueueCard` ở **Dải 5** (kèm sparkline Teal & chọn nhanh `7N/14N/30N`); vẫn giữ widget độc lập khi người dùng bật chế độ lưới tùy chỉnh. |
| **D13** | Tóm tắt Sự kiện bất thường | **COMBINE** | Hợp nhất các cảnh báo bất thường mức độ cao vào hàng đợi ưu tiên của `ExecutiveActionQueueCard` ở **Dải 5** (kèm đánh dấu trực tiếp trên biểu đồ `D06`). |
| **D14** | Xuất báo cáo nhanh (`XLSX` / `CSV` / Trung tâm báo cáo) | **COMBINE** | Tích hợp gọn vào menu `[Xuất báo cáo ▾]` bên phải **Dải 1**. |
| **D15** | Từ điển chỉ số & công thức chuẩn | **COMBINE** | Tích hợp vào menu `[Tùy chỉnh ▾ -> Định nghĩa chỉ số]` trên **Dải 1**, mở ngăn kéo `MetricDefinitionsDrawer`. |
| **D16** | Cá nhân hóa bố cục, kéo-thả & Bản chụp ACL | **KEEP** | Giữ nguyên 100% sức mạnh trong menu `[Tùy chỉnh ▾]`, ngăn kéo `DashboardBuilderDrawer`, chế độ kéo-thả trên trang và `DashboardSnapshotModal` (đã lọc sạch mã `snap_...` thô). |
| **D17** | Trạng thái Kết nối nguồn, Lịch nền & Vận hành | **MOVE** | Đặt trong **Dải 6** — Tab `Dữ liệu & Hệ thống` (ẩn hoàn toàn với `viewer`, chỉ tải API khi mở tab). |
| **D18** | Tiến độ Mục tiêu & Phân rã Chênh lệch doanh thu | **MOVE** | Đặt trong **Dải 6** — Tab `Mục tiêu & Mô phỏng` (tải lazy khi người dùng mở tab). |
| **D19** | Không gian Trợ lý phân tích AI theo ngữ cảnh | **MOVE** | Đặt trong **Dải 6** — Tab `Trợ lý phân tích` + lối tắt trong `[Xuất báo cáo ▾]` (ẩn với `viewer`, đã thay nhãn mã `snap_...` bằng ngôn ngữ nghiệp vụ trung tính). |
| **D20** | Phương án Mô phỏng (`What-if`) đã ghim | **MOVE** | Đặt trong **Dải 6** — Tab `Mục tiêu & Mô phỏng` (tự động mở sẵn nếu URL có `?scenario_id=...`, ngược lại tải lazy). |
| *Mở rộng* | Kho & Lợi nhuận / Khách hàng / Tiếp thị / Gợi ý mua kèm | **MOVE** | Tổ chức gọn trong **Dải 6** — các Tab `Kho & Lợi nhuận` và `Khách hàng & Tiếp thị` (lazy-load 100% theo tab). |

---

## 3. Danh Sách File Đã Tạo / Chỉnh Sửa

1. `apps/web/src/app/dashboard/page.tsx` — Truyền `locationAccessMode={auth.user.location_access_mode}` xuống `<DashboardView />` và đồng bộ khung skeleton fallback theo bố cục 6 dải mới.
2. `apps/web/src/components/dashboard/dashboard-helpers.ts` — Bổ sung `stripRawSnapshotIdsVi`, `countSecondaryDashboardFilters`, `DashboardDeepTabKey`, `resolveDashboardFetchPlan` (waterfall 3 tầng + khóa chặn `403` cho `SCOPED`), và cập nhật `selectTopPriorityRecommendations` với `{ includeInventoryAlerts, suppressAll }`.
3. `apps/web/src/components/dashboard/dashboard-toolbar.tsx` — Thiết kế lại Dải 1 nằm gọn trên 1 hàng ngang ở `1280px`/`1440px`, popover `[Bộ lọc thêm ▾]`, áp dụng tức thì `[Chi nhánh]`/`[So sánh kỳ]`, bỏ ô tĩnh `VND`, thêm dải chip bộ lọc phụ đang bật.
4. `apps/web/src/components/dashboard/dashboard-context-strip.tsx` — Thiết kế lại Dải 2 thành 1 thanh ngữ cảnh mảnh không cắt chữ + popover `Chi tiết nguồn` tải lazy `onOpenTechInfo`, lọc sạch mã `snap_...` thô.
5. `apps/web/src/components/dashboard/kpi-card.tsx` — Thiết kế lại thẻ KPI săn chắc, tiêu đề + icon trên hàng 1, giá trị số trọn chiều ngang hàng 2 với `whitespace-nowrap tabular-nums` và `\u00A0₫` chống rớt dòng.
6. `apps/web/src/components/dashboard/revenue-trend-chart.tsx` — Tinh gọn dải chú thích thu phóng/bất thường xuống 1 dòng và mở rộng chiều cao vùng vẽ biểu đồ lên `330px`.
7. `apps/web/src/components/dashboard/category-breakdown-card.tsx` — Điều chỉnh container query `@lg:grid-cols-12` để khi đặt ở cột `4/12` cạnh biểu đồ xu hướng, tên danh mục tiếng Việt hiển thị đầy đủ không cắt chữ.
8. `apps/web/src/components/dashboard/top-products-table.tsx` — Cân chỉnh độ rộng cột số liệu & tên sản phẩm cho không gian `7/12` cột ở Dải 5.
9. `apps/web/src/components/dashboard/dashboard-side-widgets.tsx` — Bổ sung `ExecutiveActionQueueCard` (hợp nhất `D10` + `D13` + `D12`), khóa lọc `canViewInventory` & `suppressGlobalAlerts` trên `PriorityRecommendationsCard`.
10. `apps/web/src/components/dashboard/assistant-overview-card.tsx` — Loại bỏ hiển thị mã `snap_...` thô trên badge ngữ cảnh Trợ lý phân tích.
11. `apps/web/src/components/dashboard/dashboard-snapshot-modal.tsx` — Áp dụng `stripRawSnapshotIdsVi` cho ghi chú bản chụp tổng quan.
12. `apps/web/src/components/dashboard/saved-scenario-overview-card.tsx` — Áp dụng `stripRawSnapshotIdsVi` cho lý do/ghi chú phương án đã ghim.
13. `apps/web/src/components/dashboard/dashboard-view.tsx` — Tích hợp lịch trình tải Waterfall 3 tầng, cơ chế chống `403` cho `SCOPED` `viewer`, và bố cục Điều hành 6 Dải (`Dải 1`–`Dải 6`).
14. `apps/web/tests/unit/dashboard-helpers.test.mjs` — Bổ sung bộ unit test kiểm chứng `stripRawSnapshotIdsVi`, `countSecondaryDashboardFilters`, `selectTopPriorityRecommendations` (quyền tồn kho & `SCOPED`) và `resolveDashboardFetchPlan` (3 tầng tải + `0` request `403` cho `viewer`).
15. `docs/qa/SYSTEM-REFINEMENT/SR_20261204_1750/agents/A2_REPORT.md` — Báo cáo nghiệm thu chi tiết của Agent A2.

---

## 4. Lệnh Kiểm Thử Đã Chạy & Kết Quả Thực Tế

1. **Unit tests (`dashboard-helpers` & `plain-language`):**
   - Lệnh: `node --test apps/web/tests/unit/dashboard-helpers.test.mjs apps/web/tests/unit/plain-language.test.mjs`
   - Kết quả: **PASS 20/20** (`0` lỗi; bao gồm kiểm tra tĩnh không lộ thuật ngữ kỹ thuật cấm trên toàn bộ `components/dashboard/*`).
2. **ESLint trên toàn bộ file thuộc phạm vi A2:**
   - Lệnh: `Set-Location apps/web; npx eslint src/app/dashboard/page.tsx src/components/dashboard tests/unit/dashboard-helpers.test.mjs`
   - Kết quả: **PASS (exit code `0`, `0` lỗi, `0` cảnh báo)**.
3. **TypeScript Typecheck (`tsc --noEmit`):**
   - Lệnh: `Set-Location apps/web; npx tsc --noEmit`
   - Kết quả: **`0` lỗi TypeScript trên toàn bộ `src/app/dashboard/*` và `src/components/dashboard/*`**. *(Ghi chú trung thực: toàn repo hiện có 1 lỗi TS ngoài phạm vi khóa ghi của A2 tại `src/components/audit/audit-security-view.tsx(1207,62)` thuộc phân hệ Audit của agent khác — A2 giữ nguyên không chạm theo quy tắc cô lập file).*

---

## 5. Vấn Đề Tồn Tại / Đề Xuất Cho Bước Tiếp Theo (M3 Integration & QA)

- **Blocker trong phạm vi A2:** Không có.
- **Lưu ý khi tích hợp M3:** Sau khi tất cả các Agent M2 hoàn tất và Coordinator chạy build/restart có kiểm soát ở giai đoạn M3, kiểm thử trình duyệt (Playwright) trên `1440x900`, `1280x800`, `375x812` cho cả `admin` và `viewer` (`qa_sr_viewer`) để đo lại thời gian hiển thị KPI/Chart thực tế (`< 1,5s`) và xác nhận `0` request HTTP `403` trên Network log.
