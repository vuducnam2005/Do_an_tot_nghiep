# DASHBOARD-POLISH-DEPLOY — Kế hoạch & Tiến độ (DP_20261204_1524)

- **Dự án:** Retail Decision AI (`D:\luufilecode\DoAnTotNghiep`)
- **Mã đợt thực hiện:** `DP_20261204_1524`
- **Ngày hoàn tất:** `2026-12-04`
- **Trạng thái tổng thể:** **HOÀN TẤT M0 → M7** — Bản production local đã triển khai & xác minh (`LOCAL_PRODUCTION_VERIFIED` tại `http://127.0.0.1:3000`); đích công khai/container giữ trạng thái trung thực `READY_TO_DEPLOY_PENDING_USER_ACTION`.
- **Source identity (không dùng git commit/push vì repo chưa khởi tạo commit):**
  - Pre-change manifest (`516` tệp): `pre_change_source_manifest.json` — `SHA256 = 063fbb212cbe5fe5ae76a579dd701caf1c27210d0297315dc945093ea0b807e4`
  - Post-change manifest (`518` tệp): `post_change_source_manifest.json` — `SHA256 = e5b9d167dd8957173767dbaf2dd58e78f1ccbd2fcebe1ed23762fa45df8428d4`
  - Tổng số tệp thay đổi: **17 tệp** (`13` chỉnh sửa trong `apps/web/src` & `Dockerfile`, `2` thành phần mới `dashboard-toolbar.tsx` và `dashboard-context-strip.tsx`, `2` tệp unit test `dashboard-helpers.test.mjs` và `auth-bff.test.mjs`).
- **Kỹ năng thực sự áp dụng:** `retail-frontend-design`, `ui-ux-pro-max`, `frontend-design`, `ponytail`, `retail-quality-assurance`, `playwright-cli`.
- **Bảo vệ tiến trình hệ thống:** `9router` tại `http://localhost:20128/` (PID `27052`) và PostgreSQL 18 (`127.0.0.1:5433`) giữ nguyên không gián đoạn trong suốt phiên (`HTTP 200`).

---

## Bảng tiến độ theo mốc (M0 → M7)

| Mốc | Nội dung chính | Trạng thái | Kết quả xác minh chính |
| --- | --- | --- | --- |
| **M0** | Khảo sát hiện trạng, chụp 12 ảnh baseline BEFORE (desktop/mobile), kiểm DB/auth/deploy target & lập pre-change SHA-256 | **DONE** | Xác định 7 điểm nghẽn UI chính (header/filter card `520px` desktop & `1.347px` mobile, trang dài `8.554px`, `D08` thiếu `16,91%` do cắt top 6, `D17` cao `985px` tạo khoảng trắng lớn). |
| **M1** | Chốt sơ đồ thông tin 3 tầng, ánh xạ `D01–D20` + 4 khối mở rộng, bảo toàn toàn bộ năng lực hiện có & chế độ cá nhân hóa | **DONE** | Thiết kế Compact Toolbar, 5-tile Context Strip, hàng 6 KPI (Hero Navy), lưới Core Executive 7/5 + 3 cột cân đối, và Workspace Tab chuyên sâu + chế độ lưới phẳng khi tùy chỉnh. |
| **M2** | Tinh chỉnh AppShell, xây `DashboardToolbar`, `DashboardContextStrip`, `KpiCard`, sửa `shouldUseSecureCookie` (multi-origin) và `Dockerfile` `/health` check | **DONE** | Chiều cao phần lọc rút từ `520px → 112px` (`-78%` desktop) và `1.347px → 58px` (`-95,7%` mobile); `KpiCard` thêm nút `Bật so kỳ` 1-click. |
| **M3** | Nâng cấp `RevenueTrendChart` (`D06`), `TopProductsTable` (`D07`), `CategoryBreakdownCard` (`D08`), `SourceSyncCard` (`D17`), `BranchPerformanceCard`, `AnomalySummaryCard` và cấu trúc `DashboardView` | **DONE** | `D08` đạt đối soát đúng `100,0%` (`Top 5 + Khác (5 danh mục)` mở rộng được + `Bảng`); `D06` thêm vạch `Bắt đầu dự báo`, toggle legend/bảng, banner zoom `90N`; `D07` thêm sort `SL bán`/`Doanh thu`, `Top 5/Top 10`, menu `⋮` gọn; `D17` thành lưới 3 cột (`502px`). |
| **M4** | Đối chiếu độc lập PostgreSQL ↔ FastAPI, kiểm thử tự động (Web/Mobile/Backend/Security/Release/Compose) & kiểm thử trình duyệt thực (Antigravity browser) | **DONE** | SQL ↔ API khớp `0 ₫` chênh lệch (toàn kỳ `4.618.756.400 ₫` / `41.136` đơn & 30 ngày `206.799.600 ₫` / `+0,13%`); sửa dứt điểm 4 lỗi polish (`D07` scrollbar ngang, tiêu đề `D06`/`D08`/`D03`), lỗi nén thẻ KPI ở `1280px`, trùng lặp banner lỗi trên `Viewer` và tràn ngang `44px` trên `375px`. |
| **M5** | Chạy lại toàn bộ kiểm thử sau lần sửa cuối, lập `post_change_source_manifest.json` (`SHA256`), sao lưu PostgreSQL (`6,31 MB`) & xác minh runbook rollback | **DONE** | `test:unit 140/140`, `eslint 0`, `typecheck 0`, `mobile 9/9`, `pytest 21/21`, `ops_security_scan PASSED (0 secret)`, `ops_verify_release PASSED`, backup `tmp/backups/retail_decision_ai_pre_dp_20261204.dump`. |
| **M6** | Build production Next.js (`BUILD_ID: wHjdwu9ZZN8UnU5I9-Tnh`, `36/36` route), khởi chạy `next start` trên `http://127.0.0.1:3000` và kiểm thử sau triển khai | **DONE** | `http://127.0.0.1:3000/health` `HTTP 200 READY (38ms)`; `0` lỗi console/network/AI thụ động; `0px` tràn ngang mobile `375px`; `1920px` 6 KPI thẳng 1 hàng; `1280px` 3×2 cân đối; tải `.xlsx` thật `22.062 B` & `.csv` thật `19.775 B`; chặn truy cập `/dashboard` sau đăng xuất. |
| **M7** | Thu hồi tài khoản/dữ liệu QA tạm, xác nhận bất biến dữ liệu chuẩn, hoàn thiện 6 báo cáo bằng chứng và cập nhật tài liệu trạng thái dự án | **DONE** | Đã hủy `16` phiên, xóa `12` bản ghi `user_location_memberships` QA, vô hiệu hóa `4` tài khoản `qa_dp_*`, xóa tệp thông tin đăng nhập tạm; `active_admins = ['admin']`; `41.136` đơn nguyên vẹn; `9router :20128` `HTTP 200`. |

---

## Tóm tắt định lượng Trước → Sau

| Chỉ số đo trực tiếp trên trình duyệt | Trước (`BEFORE`) | Sau (`AFTER` / Production) | Mức cải thiện |
| --- | ---: | ---: | ---: |
| Chiều cao vùng lọc/điều khiển trên cùng (`1440×900`) | `520 px` | `112 px` | **`-78,5%`** |
| Tọa độ `y` thẻ KPI chính (`dashboard-kpi-revenue`, `1440×900`) | `632 px` (bị cắt ở nếp gấp) | `294,5 px` (đủ KPI + biểu đồ trên fold) | **`-337,5 px` (`-53,4%`)** |
| Tổng chiều cao trang mặc định (`1440×900`) | `8.554 px` | `3.138 – 3.496 px` | **`-59% → -63%`** |
| Chiều cao `D17` Trạng thái kết nối (`SourceSyncCard`) | `984,8 px` (cột lẻ + khoảng trắng chết) | `501,7 px` (lưới 3 cột đầy chiều ngang `1.109 px`) | **`-49,1%`, 0 khoảng trắng thừa** |
| Độ phủ đối soát biểu đồ cơ cấu danh mục (`D08`) | `83,09%` (bỏ rơi 4 danh mục = `781,2 tr ₫`) | **`100,00%`** (`Top 5 + Khác (5 danh mục)`) | **Khắc phục sai lệch `16,91%`** |
| Chiều cao thanh bộ lọc trên cùng mobile (`375×812`) | `1.347 px` | `58 px` (nút `Bộ lọc` thu gọn) | **`-95,7%`** |
| Tổng chiều cao trang mobile (`375×812`) | `16.874 px` | `8.545 px` | **`-49,4%`** |
| Tràn ngang trên mọi viewport (`1920/1440/1280/768/375`) | `0 px` | **`0 px`** (đã triệt tiêu lỗi `44 px` tạm ở `375 px`) | **Đạt chuẩn responsive** |
