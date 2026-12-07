# Tiến độ thực thi — `DASH-47`: Dashboard cá nhân, widget và chia sẻ

- **Task ID:** `DASH-47` (Bước 14/45 v4 — hoàn tất Đợt C)
- **Prompt nguồn:** [14-DASH-47-dashboard-builder.md](../prompts/v4/14-DASH-47-dashboard-builder.md)
- **Trạng thái hiện tại:** `READY_FOR_REVIEW`
- **Ngày cập nhật:** `2026-11-25`

---

## M0 — Kiểm tra điều kiện tiên quyết & Snapshot nền
- [x] Xác nhận các phụ thuộc `04 OVERVIEW-56`, `12 ANALYTICS-32`, `13 REPORT-46` đều ở trạng thái `READY_FOR_REVIEW` kèm hồ sơ bàn giao và evidence đầy đủ.
- [x] Đọc đầy đủ `PROMPT_RULES.md`, `PRODUCT_PLAN_V4.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md`, `FEATURE_BACKLOG_V3.md` (§12: `F12-04`, `F12-05`), `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md`, ảnh tham chiếu `user-dashboard-reference.png` và 4 skills (`retail-dashboard-builder`, `retail-frontend-design`, `retail-api-development`, `retail-quality-assurance`).
- [x] Ghi nhận 4 mã băm SHA-256 baseline (`published_gold_manifest.json` và `active_model.json` cho cả root lẫn `student_retail_v2_1`) để bảo toàn 100%.

## M1 — Thiết kế mô hình CSDL, quyền hạn RBAC & Migration `20261125_0016`
- [x] Bổ sung quyền `dashboard:share` cho `admin` và `manager` tại `services/api/app/modules/auth/schemas.py`.
- [x] Bổ sung mã lỗi chuyên biệt (`DASHBOARD_LAYOUT_NOT_FOUND`, `DASHBOARD_LAYOUT_CONFLICT`, `DASHBOARD_ACCESS_DENIED`, `DASHBOARD_SNAPSHOT_NOT_FOUND`, `INVALID_DASHBOARD_CONFIG`) tại `services/api/app/core/errors.py`.
- [x] Định nghĩa 4 ORM model tại `services/api/app/modules/analytics/models.py`: `DashboardLayout` (`dlay_...`), `DashboardLayoutVersion` (`dlav_...`), `UserDashboardPreference`, `DashboardSnapshot` (`dsnp_...`).
- [x] Tạo và chạy migration `20261125_0016_create_dashboard_layouts_preferences_and_snapshots.py` nâng cấp `retail_decision_ai` lên `20261125_0016 (head)` thành công.

## M2 — Danh mục Widget thật, Mẫu vai trò, Lưu phiên bản, Khóa Cache & Bản chụp chia sẻ nội bộ
- [x] Xây dựng `dashboard_schemas.py`, `dashboard_service.py` và `dashboard_router.py` (10 REST operations dưới `/api/v1/dashboard/*`, đăng ký tại `app/main.py` nâng tổng OpenAPI lên `130` paths / `147` operations).
- [x] Danh mục 11 khối hiển thị chỉ xuất phát từ các năng lực đã triển khai thật (`kpi_summary_strip`, `revenue_trend_chart`, `top_products_table`, `branch_performance`, `target_progress`, `variance_drivers`, `category_breakdown`, `priority_recommendations`, `forecast_summary`, `data_quality_summary`, `source_sync_status`), không chèn widget giả.
- [x] 4 mẫu chuẩn theo vai trò (`preset_executive_default`, `preset_store_operations`, `preset_analyst_deep`, `preset_viewer_compact`) trong đó `preset_executive_default` giữ đúng thứ tự/tỷ lệ chuẩn theo ảnh tham chiếu ngay khi mở trang, kèm API `POST /api/v1/dashboard/preferences/reset` khôi phục 1 chạm.
- [x] Lưu lịch sử phiên bản bất biến (`v1 -> v2 -> ...`) cho bố cục tùy chỉnh, khóa bộ nhớ đệm `scope_cache_key` (`dck_...`) kèm `Cache-Control: private, no-store` + `Vary: Cookie, Authorization`, kiểm soát ACL (`PRIVATE | ROLES | USERS`) + `ORG-45` `UserLocationScope`, chặn khóa nhạy cảm và tự động cắt bỏ khối vượt quyền khi đọc bản chụp.

## M3–M4 — Mở BFF cùng miền, Thanh cá nhân hóa `D15`, Ngăn tùy chỉnh & Trình xem bản chụp
- [x] Mở allowlist BFF tại `apps/web/src/lib/auth/bff.ts` và bổ sung client hàm định kiểu nghiêm ngặt tại `apps/web/src/types/dashboard-builder.ts` & `apps/web/src/lib/api/client.ts`.
- [x] Xây dựng `DashboardBuilderDrawer` (3 tab: `Khối hiển thị & Lưu`, `Mẫu vai trò & Đã lưu`, `Bản chụp chia sẻ`), `DashboardSnapshotModal` và tích hợp thanh `D15` + lưới 12 cột tùy biến trên `DashboardView` (`apps/web/src/components/dashboard/dashboard-view.tsx`) có đầy đủ kéo thả HTML5 + nút `Lên/Xuống` + phím tắt `Alt + ↑/↓` + đổi kích cỡ + ẩn/hiện không làm mất dữ liệu kinh doanh.

## M5 — Cổng kiểm tra tự động & Kiểm thử trình duyệt cô lập Playwright
- [x] `.\scripts\check.ps1 -EnvFile .env.auth.local`: **ĐẠT 5/5 bước** (`270 pytest` không lỗi/không skip, `62` Web unit tests, `ESLint` 0 lỗi, `tsc --noEmit` 0 lỗi, `next build` 22/22 routes).
- [x] Playwright E2E trên schema PostgreSQL & Gold Parquet cô lập: **ĐẠT 17/17 checks**, xuất **8 ảnh chụp màn hình** đã kiểm tra trực quan (`1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `640×800` zoom 200%, `720×900` zoom 200% đều `0px` tràn ngang, `0` từ cấm, `0` lỗi console/page/HTTP 5xx).

## M6 — Xác minh Runtime chuẩn, Bảo toàn dữ liệu & Bàn giao
- [x] Khởi chạy lại `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local`: `:8000/health` (`200`), `:8000/openapi.json` (`200`, `130` paths / `147` operations), `:3000/login` (`200`), `:3000/dashboard` (`200`).
- [x] CSDL `retail_decision_ai` ở `20261125_0016`, `0` dòng rác thử nghiệm trong 4 bảng `dashboard_*`, `0` schema test còn sót, bảo toàn `admin`, `41.136` đơn `student_retail_v2_1` và `4/4` mã SHA-256 baseline.
- [x] Ghi nhận `ADR-024` tại `docs/DECISIONS.md` và đồng bộ toàn bộ hồ sơ điều phối. Dừng đúng ranh giới trước Prompt 15 (`FORECAST-33A`).
