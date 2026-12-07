# Hồ sơ bàn giao — `DASH-47`: Dashboard cá nhân, widget và chia sẻ

- **Task ID:** `DASH-47` (Bước 14/45 — hoàn thành Đợt C lộ trình v4)
- **Trạng thái:** `READY_FOR_REVIEW` (chưa tự gán `USER_APPROVED`, không `git commit` / `git push`)
- **Ngày hoàn thành:** `2026-11-25`
- **Các mục chức năng hoàn thiện:** `F12-04`, `F12-05` và khối `D15` + biến thể theo vai trò trên `/dashboard`

---

## 1. Tóm tắt kết quả thực hiện

1. **Danh mục 11 khối điều hành thật & Lưới 12 cột tùy biến (`F12-04`, `D15`):**
   - Toàn bộ danh mục thành phần điều hành (`GET /api/v1/dashboard/workspace`) chỉ xuất phát từ các phân hệ đã triển khai thật (`kpi_summary_strip`, `revenue_trend_chart`, `top_products_table`, `branch_performance`, `target_progress`, `variance_drivers`, `category_breakdown`, `priority_recommendations`, `forecast_summary`, `data_quality_summary`, `source_sync_status`); tuyệt đối không tạo widget rỗng/giả cho phân hệ chưa code.
   - Hỗ trợ đồng thời hai chế độ tùy chỉnh: **Sắp xếp trên trang** (ngay trên lưới `/dashboard`) và ngăn **Tùy chỉnh & Mẫu lưu** (`DashboardBuilderDrawer`), cho phép ẩn/hiện (luôn giữ tối thiểu 1 khối hiển thị), đổi độ rộng (`Nhỏ 1/3`, `Vừa 5/12`, `Nửa hàng 1/2`, `Rộng 7/12`, `Toàn chiều ngang`), kéo thả HTML5 và điều khiển bàn phím đầy đủ (nút `Lên` / `Xuống` + phím tắt `Alt + ↑` / `Alt + ↓`).
   - Ẩn khối hiển thị hoặc xóa bố cục tùy chỉnh chỉ tác động đến siêu dữ liệu trình bày, bảo toàn 100% dữ liệu giao dịch bán hàng, sản phẩm, tồn kho và chi nhánh gốc.

2. **Mẫu vai trò chuẩn, Lưu phiên bản bố cục bất biến & Khôi phục mặc định 1 chạm (`F12-05`, `D15`):**
   - Bổ sung 4 mẫu chuẩn theo vai trò (`preset_executive_default`, `preset_store_operations`, `preset_analyst_deep`, `preset_viewer_compact`). Mặc định mở trang luôn là `preset_executive_default` khớp đúng cấu trúc Bàn điều hành trung tâm chuẩn (không bao giờ là trang trắng đòi người dùng tự lắp ghép) và luôn có nút **Khôi phục mặc định** (`POST /api/v1/dashboard/preferences/reset`).
   - Triển khai PostgreSQL migration `20261125_0016` (`dashboard_layouts` `dlay_...`, `dashboard_layout_versions` `dlav_...`, `user_dashboard_preferences`, `dashboard_snapshots` `dsnp_...`): mỗi lần cập nhật bố cục tự động ghi phiên bản bất biến mới (`v1 -> v2 -> ...`), cho phép xem lịch sử và khôi phục phiên bản trước đó, đồng thời ghim bộ lọc kỳ/danh mục/kênh/chi nhánh/mức gộp/so sánh kỳ.

3. **Bản chụp chia sẻ nội bộ có phân quyền & Cô lập tức thì khi đổi vai trò/chi nhánh:**
   - Quyền `dashboard:share` (`admin`, `manager`) kiểm soát việc chia sẻ bố cục và bản chụp theo `ROLES` hoặc `USERS` (`analyst`/`viewer` chỉ lưu `PRIVATE` và xem các mục được cấp quyền).
   - Mọi bản chụp (`POST /api/v1/dashboard/snapshots`, `GET /api/v1/dashboard/snapshots/{snapshot_id}`, `PATCH .../acl`, `DELETE ...`) bắt buộc xác thực phiên đăng nhập (`401 AUTH_REQUIRED` khi ẩn danh — tuyệt đối không tạo liên kết công khai tự do), kiểm tra đồng thời ACL và phạm vi đơn vị `ORG-45` (`403 LOCATION_ACCESS_DENIED` khi lệch chi nhánh), kiểm tra cấm tuyệt đối từ khóa nhạy cảm (`password`, `token`, `session`, `cookie`, `secret`, `dsn`) trước khi lưu, và tự động cắt bỏ các khối vượt quyền người xem ngay lúc đọc (ví dụ cắt `data_quality_summary` và `source_sync_status` khi `viewer` mở bản chụp).
   - Sinh `scope_cache_key` (`dck_...` SHA-256 bao gồm `user_id`, `role`, `permissions`, `location_scope`, `source_namespace`, `layout_code`, `version`, `filters`) đi kèm `Cache-Control: private, no-store` và `Vary: Cookie, Authorization`; khi hạ quyền trực tiếp (`admin -> viewer`), phiên làm việc xoay khóa cache ngay lập tức, loại bỏ khối trái quyền và không phát sinh truy vấn tới API đặc quyền.

---

## 2. Danh sách tệp tạo mới / cập nhật

### Backend (`services/api/`)
- [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/schemas.py) — thêm quyền `"dashboard:share"` cho `admin` và `manager`.
- [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py) — thêm 5 lớp lỗi chuẩn hóa cho bố cục và bản chụp tổng quan.
- [models.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/models.py) — thêm `DashboardLayout`, `DashboardLayoutVersion`, `UserDashboardPreference`, `DashboardSnapshot`.
- [20261125_0016_create_dashboard_layouts_preferences_and_snapshots.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261125_0016_create_dashboard_layouts_preferences_and_snapshots.py) — Alembic migration `20261125_0016`.
- [dashboard_schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/dashboard_schemas.py) — Pydantic schemas cho catalog, presets, layouts, preferences và snapshots.
- [dashboard_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/dashboard_service.py) — nghiệp vụ danh mục 11 widget, 4 role presets, versioning `v1 -> v2`, `scope_cache_key`, chụp & lọc quyền ACL/chi nhánh.
- [dashboard_router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/dashboard_router.py) & [main.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/main.py) — 10 REST operations dưới `/api/v1/dashboard/*` với header `Cache-Control: private, no-store`.
- [test_dash_47_unit.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/analytics/test_dash_47_unit.py) & [test_dash_47_postgres.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/analytics/test_dash_47_postgres.py) — bộ kiểm thử đơn vị và tích hợp PostgreSQL cho `DASH-47`.

### Frontend (`apps/web/`)
- [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts) — mở allowlist BFF cùng miền cho các tuyến `dashboard/{workspace,preferences,preferences/reset,layouts*,snapshots*}`.
- [dashboard-builder.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/dashboard-builder.ts) & [client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts) — hợp đồng TypeScript `strict` và các hàm gọi API.
- [dashboard-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-helpers.ts) — hàm tiện ích tính cột lưới 12 cột responsive, di chuyển/kéo thả/ẩn-hiện an toàn và chuyển đổi bộ lọc ghim.
- [dashboard-builder-drawer.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-builder-drawer.tsx) — ngăn cá nhân hóa 3 tab tiếng Việt đời thường có kéo thả + phím tắt `Alt + ↑/↓` + quản lý phiên bản & chia sẻ.
- [dashboard-snapshot-modal.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-snapshot-modal.tsx) — hộp thoại xem bản chụp tĩnh có kiểm soát ACL nội bộ.
- [dashboard-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/dashboard/dashboard-view.tsx) & [page.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/dashboard/page.tsx) — thanh `D15`, lưới 12 cột tùy biến và cô lập truy vấn theo quyền/khối hiển thị.
- [auth-bff.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/auth-bff.test.mjs), [dashboard-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/dashboard-helpers.test.mjs), [plain-language.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/plain-language.test.mjs) — mở rộng kiểm thử đơn vị Web & quét từ ngữ kỹ thuật bị cấm.

---

## 3. Bằng chứng kiểm thử & Nghiệm thu

- **Cổng kiểm tra toàn diện (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** `exit_code = 0`
  - Backend `pytest`: **270 passed, 0 failed, 0 skipped**.
  - Web unit tests (`node --test`): **62 passed, 0 failed**.
  - Frontend `lint` (`eslint`): **0 errors, 0 warnings**.
  - Frontend `typecheck` (`tsc --noEmit`): **0 errors**.
  - Frontend `build` (`next build`): **22/22 routes** biên dịch thành công.
- **Kiểm thử trình duyệt cô lập Playwright ([browser_qa_report.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/dash_47/browser_qa_report.json)):** **17/17 checks PASS**, **8 ảnh chụp màn hình** tại `docs/orchestration/evidence/dash_47/`:
  - Mặc định `preset_executive_default` mở đủ `11/11` khối (`69.355.000 ₫`), không trang trống.
  - Sắp xếp trên trang (đổi rộng `full`, nút `Lên`, phím `Alt+ArrowUp`, ẩn `top_products_table`) giữ nguyên `69.355.000 ₫` không mất dữ liệu kinh doanh.
  - Kéo thả HTML5 trong ngăn tùy chỉnh, lưu `v1` -> cập nhật `v2` (hiển thị lịch sử bất biến `Phiên bản v2`, `Phiên bản v1`), xóa bố cục tạm an toàn, chuyển mẫu `preset_store_operations` và bấm **Khôi phục mặc định** trả lại nguyên vẹn `11/11` khối.
  - Chụp bản tổng quan Quận 1 chia sẻ theo vai trò `viewer` (`100,00%` / `194` dòng hợp lệ với `admin`, `0` rò rỉ secret/token, `Cache-Control: no-store`); truy cập ẩn danh bị chặn `401`; `viewer` thuộc Quận 1 xem được `9` khối (đã tự động cắt `data_quality_summary` & `source_sync_status`); `viewer` thuộc Quận 7 bị chặn `403`.
  - Hạ quyền trực tiếp (`admin -> viewer`) trên phiên đang mở: tải lại `/dashboard` xoay ngay `scope_cache_key`, cắt còn `9/9` khối và không phát sinh bất kỳ request nào tới `/quality/*`, `/sources`, `/jobs`.
  - Responsive `0px` tràn ngang trên cả 7 kích cỡ: `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `640×800` (zoom 200%), `720×900` (zoom 200%); `0` lỗi console/page/HTTP 5xx.
- **Xác minh Runtime chuẩn & Bất biến dữ liệu:**
  - `http://127.0.0.1:8000/health` (`200`), `http://127.0.0.1:8000/openapi.json` (`200`, `130` paths / `147` operations), `http://127.0.0.1:3000/login` (`200`), `http://127.0.0.1:3000/dashboard` (`200`).
  - PostgreSQL `retail_decision_ai` ở `20261125_0016`, `0` bản ghi thử nghiệm trong 4 bảng `dashboard_*`, `0` schema test còn sót, bảo toàn `admin`, `41.136` đơn `student_retail_v2_1` và khớp 4/4 SHA-256 baseline.

---

## 4. Giới hạn hiện tại & Đề xuất bước tiếp theo

- **Giới hạn trung thực:** Danh mục khối hiển thị hiện tại bao gồm đúng 11 năng lực đã triển khai xong đến hết Đợt C; các khối nâng cao của những đợt sau (như Hộp cảnh báo bất thường `D13`/`ALERTS-36`, Mô phỏng kịch bản `SCENARIO-37` hay Dự báo đa chân trời `FORECAST-33A/33B`) sẽ chỉ bổ sung vào catalog sau khi các phân hệ tương ứng được nghiệm thu.
- **Bước tiếp theo theo lộ trình v4:** Chờ người dùng review `DASH-47` (khép lại Đợt C) trước khi khởi động Đợt D tại **Prompt 15 — `FORECAST-33A`: Backtest nhiều cửa sổ và dự báo danh mục** ([15-FORECAST-33A-backtest-and-category.md](../prompts/v4/15-FORECAST-33A-backtest-and-category.md)).
