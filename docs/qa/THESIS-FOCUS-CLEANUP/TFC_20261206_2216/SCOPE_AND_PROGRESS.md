# SCOPE & PROGRESS — THESIS-FOCUS-CLEANUP (`TFC_20261206_2216`)

- **Đề tài (giữ nguyên):** *“Xây dựng hệ thống hỗ trợ phân tích dữ liệu và ra quyết định trong kinh doanh bán lẻ tích hợp trí tuệ nhân tạo.”*
- **Tên sản phẩm hiển thị:** **Bán Lẻ Thông Minh** *(thay cho Retail Decision AI ở các vị trí nhận diện người dùng cuối; giữ nguyên định danh DB, namespace, API path, cookie, package ID và migrations)*.
- **Chuỗi sản phẩm trọng tâm:** Nhập dữ liệu → Kiểm tra/chuẩn hóa → Phân tích → Dự báo → Đề xuất quyết định → Giải thích bằng AI → Xuất báo cáo.
- **Run ID:** `TFC_20261206_2216` (`2026-12-06`)
- **Pre-change Source Baseline:** `673` tệp · `aggregate_sha256 = 0e01c41831fc91a3a9c7eeb42db343687447cb60cf1875a50d48a2d35dab45cc`
- **Post-change App Source (`apps/web/src` + `services/api/app` + `apps/mobile/src`):** `497` tệp · `aggregate_sha256 = bd0b8eed5184cdc0341003b49a9842befab423bfa1a3d5fce13e17f8d2135243` · Next.js `BUILD_ID = d18JkYNwZ8HtNL-JwMRpA` (`32` routes)
- **Recovery Archive (ngoài workspace/Git/bundle, đã kiểm `testzip()`):** `%TEMP%\retail-decision-ai-tfc-recovery\TFC_20261206_2216\pre_change_source.zip`

---

## 1. Tài nguyên được bảo vệ (Baseline M0)

| Tài nguyên | Hiện trạng M0 | Quy tắc bảo toàn |
|---|---|---|
| **`9router` Gateway** | `http://localhost:20128/` (PID `23336`, `/v1/models` HTTP `200`) | **TUYỆT ĐỐI KHÔNG dừng/restart/sửa cấu hình.** |
| **PostgreSQL Canonical** | `alembic_version = 20261128_0044`, `208` bảng `public`, `active_admins = ["admin"]`, `sales_orders = 42.936` (`41.136` `student_retail_v2_1` + `1.800` `default_retail`), `products = 240`, `stock_balances = 720` | Không `DROP TABLE`, không sửa/xóa migration, không reset DB, không chạm mật khẩu `admin`. |
| **Local Runtime** | FastAPI `127.0.0.1:8000` (`/health` & `/health/ready` `4/4 HEALTHY`), Web Next.js `127.0.0.1:3000` (production), Cloudflare Quick Tunnel (`PID 13636`) | Giữ cố định cổng `:3000` / `:8000`; build cô lập qua `NEXT_DIST_DIR=.next-tfc` khi đang phát triển. |
| **Backend API & Mobile** | `services/api/app/` (`39` routers), `apps/mobile/` (Expo React Native dùng `/api/v1/*`) | Không xóa API dùng chung, auth/RBAC/tenant/scope, hoặc mã Mobile có caller/test (`RETAINED_DEPENDENCY`). |
| **Hồ sơ & Artifacts cũ** | `docs/qa/SYSTEM-REFINEMENT/`, `DASHBOARD-POLISH/`, `QA-46/`, `VERIFY-45/`, `data/lake/`, `data/models/`, `tmp/backups/` | Đóng băng lịch sử, không xóa hay ghi đè. |

---

## 2. Ma trận ánh xạ 28 mục điều hướng cũ → 6 nhóm mục tiêu

### Cấu trúc điều hướng mới (6 nhóm, tối đa 13 mục cho Admin / 7 mục cho Viewer; giảm -53,6% so với 28 mục cũ)

| Nhóm mới (6 nhóm) | Mục hiển thị | Route | Quyền hiển thị | Phân loại |
|---|---|---|---|---|
| **1. Tổng quan** | Tổng quan | `/dashboard` | `dashboard:view` | `KEEP_CORE` |
| **2. Dữ liệu & Sản phẩm** | Đơn bán & Nhập liệu | `/sales` | `sales:view` | `KEEP_CORE` |
| **2. Dữ liệu & Sản phẩm** | Chất lượng dữ liệu | `/data-quality` | `data_quality:view` | `KEEP_CORE` |
| **2. Dữ liệu & Sản phẩm** | Sản phẩm & Tồn kho | `/products` | `products:view` | `KEEP_CORE` |
| **3. Phân tích & Báo cáo** | Phân tích doanh thu | `/analytics` | `analytics:view` | `KEEP_CORE` |
| **3. Phân tích & Báo cáo** | Báo cáo & Xuất tệp | `/reports` | `analytics:view` | `KEEP_CORE` |
| **4. Dự báo & Quyết định** | Dự báo nhu cầu | `/forecasting` | `forecasting:view` | `KEEP_CORE` |
| **4. Dự báo & Quyết định** | Hỗ trợ quyết định | `/decisions` | `decisions:view` | `KEEP_CORE` + `COMBINE` |
| **5. Trợ lý AI** | Trợ lý phân tích | `/assistant` | `assistant:use` | `KEEP_CORE` + `COMBINE` |
| **6. Quản trị** | Cài đặt & Tài khoản | `/settings` | *(mọi vai trò)* | `KEEP_CORE` |
| **6. Quản trị** | Chi nhánh & Cửa hàng | `/organization` | `org:manage` | `MOVE_ADMIN_OR_EXTENSION` |
| **6. Quản trị** | Nhật ký & Sao lưu | `/audit` | `audit:view` | `MOVE_ADMIN_OR_EXTENSION` |
| **6. Quản trị** | Hệ thống & Dữ liệu nền | `/ops` | `ops:view\|jobs:view\|sources:view\|lakehouse:view` | `COMBINE` + `MOVE_ADMIN_OR_EXTENSION` |

### Toàn bộ 28 route cũ và xử lý cụ thể

| # | Route cũ | Nhóm cũ | Quyết định | Xử lý đích & Bảo toàn caller |
|---:|---|---|---|---|
| 1 | `/dashboard` | Tổng quan & Bán hàng | `KEEP_CORE` | Nhóm 1. Giữ 6 KPI, Xu hướng+Dự báo, Cơ cấu danh mục, Top sản phẩm, Việc cần xử lý & Tín hiệu dự báo, + 2 tab mở rộng gọn (`Mục tiêu & Chi nhánh`, `Tồn kho & Chất lượng`). Xóa 6 card ngoài trọng tâm & bỏ ~20 fetch thừa. |
| 2 | `/analytics` | Tổng quan & Bán hàng | `KEEP_CORE` | Nhóm 3. Đồng bộ bộ lọc sang `/reports` giữ nguyên phạm vi. |
| 3 | `/reports` | Tổng quan & Bán hàng | `KEEP_CORE` | Nhóm 3. Đồng bộ bộ lọc quay lại `/analytics`; cập nhật thương hiệu **Bán Lẻ Thông Minh** trên bản in/gửi thư. |
| 4 | `/sales` | Tổng quan & Bán hàng | `KEEP_CORE` | Nhóm 2. Giữ nhập CSV/XLSX 2 bước chống trùng, tra cứu đơn, đơn vận hành; gỡ liên kết CRM/tiếp thị/mua kèm. |
| 5 | `/products` | Sản phẩm & Kho vận | `KEEP_CORE` | Nhóm 2 (`Sản phẩm & Tồn kho`). Giữ danh mục, giá bán/giá vốn, tồn cơ bản; giữ đường dẫn gọn sang Sổ kho (`/inventory`). |
| 6 | `/data-quality` | Dữ liệu & Quản trị | `KEEP_CORE` | Nhóm 2. Đưa lên đúng luồng Nhập dữ liệu → Kiểm tra/chuẩn hóa. |
| 7 | `/forecasting` | Dự báo & Quyết định | `KEEP_CORE` | Nhóm 4. Giữ chiều sâu ML/baseline/conformal/monitoring/research; gỡ liên kết sang `/experiments`. |
| 8 | `/decisions` | Dự báo & Quyết định | `KEEP_CORE` + `COMBINE` | Nhóm 4. Hợp nhất 5 tab theo quyền: `Cảnh báo & Tồn kho`, `Biến động bất thường` (từ `/anomalies`), `Hộp thư & Việc cần làm` (từ `/alerts`), `Đề xuất & Phê duyệt`, `Theo dõi kết quả`. |
| 9 | `/anomalies` | Dự báo & Quyết định | `COMBINE` | Gộp vào `/decisions?tab=anomalies`; `/anomalies` thành server redirect giữ query. |
| 10 | `/alerts` | Dự báo & Quyết định | `COMBINE` | Gộp vào `/decisions?tab=inbox`; `/alerts` thành server redirect giữ query; `NotificationBellMenu` trỏ trực tiếp `/decisions?tab=inbox`. |
| 11 | `/assistant` | Dự báo & Quyết định | `KEEP_CORE` + `COMBINE` | Nhóm 5. Giữ hội thoại grounded + tab `Tài liệu quy chuẩn` (từ `/knowledge`); phân tách tab quản trị LLMOps/Agent theo quyền `assistant:manage`. |
| 12 | `/knowledge` | Dữ liệu & Quản trị | `COMBINE` | Gộp vào `/assistant?view=knowledge`; `/knowledge` thành server redirect giữ query; dọn bỏ wrapper `KnowledgeView` dư thừa. |
| 13 | `/settings` | Dữ liệu & Quản trị | `KEEP_CORE` | Nhóm 6. Tài khoản/phiên cá nhân (mọi vai trò) và quản trị thành viên/bảo mật (`admin`). |
| 14 | `/organization` | Dữ liệu & Quản trị | `MOVE_ADMIN_OR_EXTENSION` | Nhóm 6 (ẩn với `viewer`/`analyst`). Quản trị chi nhánh/lịch/ánh xạ kênh + liên kết gọn tới các màn hình vận hành mở rộng. |
| 15 | `/audit` | Dữ liệu & Quản trị | `MOVE_ADMIN_OR_EXTENSION` | Nhóm 6 (`audit:view`). Nhật ký kiểm toán & sao lưu/khôi phục. |
| 16 | `/ops` | Dữ liệu & Quản trị | `COMBINE` + `MOVE_ADMIN_OR_EXTENSION` | Nhóm 6. Hợp nhất 4 phân khu hạ tầng theo quyền: `Giám sát dịch vụ`, `Tiến trình nền` (`/jobs`), `Kết nối nguồn` (`/sources`), `Kho dữ liệu` (`/lakehouse`). |
| 17 | `/jobs` | Dữ liệu & Quản trị | `COMBINE` | Gộp vào `/ops?section=jobs`; `/jobs` thành server redirect giữ query. |
| 18 | `/sources` | Dữ liệu & Quản trị | `COMBINE` | Gộp vào `/ops?section=sources`; `/sources` thành server redirect giữ query. |
| 19 | `/lakehouse` | Dữ liệu & Quản trị | `COMBINE` | Gộp vào `/ops?section=lakehouse`; `/lakehouse` thành server redirect giữ query. |
| 20 | `/inventory` | Sản phẩm & Kho vận | `MOVE_ADMIN_OR_EXTENSION` | Đưa khỏi sidebar; giữ chức năng sổ kho/chuyển kho/kiểm kê (`RETAINED_DEPENDENCY`), truy cập từ `/products`, `/sales`, `/organization`. |
| 21 | `/finance` | Sản phẩm & Kho vận | `MOVE_ADMIN_OR_EXTENSION` | Đưa khỏi sidebar; giữ trả hàng khách & lợi nhuận gộp (`RETAINED_DEPENDENCY`), truy cập từ `/sales`, `/products`, `/organization`. |
| 22 | `/purchasing` | Sản phẩm & Kho vận | `MOVE_ADMIN_OR_EXTENSION` | Đưa khỏi sidebar; giữ nhà cung cấp/đơn mua/giá vốn nhập (`RETAINED_DEPENDENCY`), truy cập từ `/inventory`, `/replenishment`, `/organization`. |
| 23 | `/replenishment` | Sản phẩm & Kho vận | `MOVE_ADMIN_OR_EXTENSION` | Đưa khỏi sidebar; giữ kế hoạch bổ sung tồn kho, truy cập từ `/decisions`, `/organization`. |
| 24 | `/scenarios` | Dự báo & Quyết định | `MOVE_ADMIN_OR_EXTENSION` | Đưa khỏi sidebar; giữ so sánh phương án có căn cứ, truy cập từ `/decisions`, `/organization`. |
| 25 | `/customers` | Khách hàng & Tiếp thị | `REMOVE_VERIFIED_UNUSED` (Web UI) / `RETAINED_DEPENDENCY` (API/DB) | Ngoài trọng tâm đồ án (`100%` đơn ẩn danh). Xóa route/UI Frontend, widget dashboard, types/tests đặc tả thừa; giữ nguyên Backend API/DB/migrations. |
| 26 | `/marketing` | Khách hàng & Tiếp thị | `REMOVE_VERIFIED_UNUSED` (Web UI) / `RETAINED_DEPENDENCY` (API/DB) | Ngoài trọng tâm đồ án (`0` chiến dịch). Xóa route/UI Frontend, widget dashboard, types/tests đặc tả thừa; giữ nguyên Backend API/DB/migrations. |
| 27 | `/product-recommendations` | Khách hàng & Tiếp thị | `REMOVE_VERIFIED_UNUSED` (Web UI) / `RETAINED_DEPENDENCY` (API/DB) | Ngoài trọng tâm đồ án. Xóa route/UI Frontend, widget dashboard, types/tests đặc tả thừa; giữ nguyên Backend API/DB/migrations. |
| 28 | `/experiments` | Dự báo & Quyết định | `REMOVE_VERIFIED_UNUSED` (Web UI) / `RETAINED_DEPENDENCY` (API/DB) | Ngoài trọng tâm đồ án (`0` thử nghiệm). Xóa route/UI Frontend, strip dashboard, types/tests đặc tả thừa; giữ nguyên Backend API/DB/migrations. |

---

## 3. Tiến độ thực hiện theo mốc (M0 → M5)

| Mốc | Nội dung lát cắt & Dọn ngay | Trạng thái |
|---|---|---|
| **M0** | Khảo sát hiện trạng, tạo recovery snapshot `pre_change_source.zip`, đối chiếu DB/9router/callers, chụp ảnh baseline `before/`, chốt mapping 6 nhóm. | `DONE` |
| **M1** | Đổi thương hiệu **Bán Lẻ Thông Minh**, 6 nhóm điều hướng mới, tinh gọn `AppShell` Header (gỡ badge gói SaaS), tinh gọn `/dashboard` (xóa 6 widget thừa & ~20 fetch ngầm), xóa `.next-ui07-preview`, kiểm unit (`144/144` PASS), `lint`, `typecheck` và build cô lập `.next-tfc` PASS. | `DONE` |
| **M2** | Tinh gọn & đồng bộ `/sales`, `/products`, `/data-quality`, `/analytics`, `/reports` (chung filter/drilldown, gỡ link CRM/marketing/recommender, cập nhật thương hiệu bản in/thư, gộp helper trùng `formatFileSizeVi`/`createClientActionKey`), kiểm `144/144` unit + `lint` + `typecheck` PASS. | `DONE` |
| **M3** | Hợp nhất `/decisions` (+ `/anomalies`, `/alerts`), `/assistant` (+ `/knowledge`), `/ops` (+ `/jobs`, `/sources`, `/lakehouse`); xóa 4 bộ UI ngoài trọng tâm (`customers`, `marketing`, `product-recommender`, `experiments`) + `types/mobile.ts` + `-842` dòng hàm thừa trong `client.ts`; cập nhật `/organization`, kiểm `131/131` unit + `lint` + TS `src/` PASS. | `DONE` |
| **M4** | Rà soát dead imports/exports/assets/dependencies cuối (`0` file mồ côi, sửa 3 link cũ trỏ qua redirect, sửa cắt chữ tab `/assistant` & gọn `/decisions`, xóa thêm 2 wrapper chết `client.ts`), cập nhật docs active (`README.md`, `DESIGN.md`, `DESIGN_SYSTEM.md`, `BRAND_GUIDELINES.md`, `ARCHITECTURE.md`, `DECISIONS.md`, `PRODUCT_PLAN_V4.md`, `PROJECT_STATUS.md`, `TASK_BOARD.md`, `PROGRESS_SUMMARY.md`), chạy full gate (`390/390` `pytest`, `131/131` Web unit, ESLint `0`, TS `0`, `next build` `32` routes, `9/9` Mobile unit + TS `0`, `ops_security_scan` & `ops_verify_release` `0` rò rỉ, `3/3` Docker Compose) & browser QA đa vai trò/6 khung hình + zoom `200%` + fault injection. | `DONE` |
| **M5** | Cập nhật bản triển khai production (`http://127.0.0.1:3000` + `:8000` + HTTPS `https://elvis-incentive-bedroom-sys.trycloudflare.com`, bảo toàn `9router :20128` PID `23336`), kiểm live UI/xuất CSV+XLSX/AI 2 lượt `VERIFIED_GROUNDED` trên cả local & HTTPS + xác minh chéo `BROWSER_HOST_FACTS`, thu hồi sạch `4` tài khoản QA tạm (`active_admins == ["admin"]`), dọn scratch của run, hoàn thiện `UI_BEFORE_AFTER.md`, `TEST_AND_DEPLOY_RESULTS.json` & `FINAL_REPORT.md`. | `DONE` |
