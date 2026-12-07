# Báo Cáo Tổng Kết Giai Đoạn 1 (Audit Toàn Hệ Thống & Ưu Tiên Giao Diện) — QA-46A (`QA46_20261128_1548`)

- **Run ID:** `QA46_20261128_1548`
- **Kết luận Giai đoạn 1:** **`AUDIT_COMPLETE_WITH_FINDINGS`** *(Không phải `SYSTEM_PASS`; Giai đoạn 2 `QA-46B` chưa chạy theo đúng lệnh điều phối)*
- **Source Fingerprint (`app_code_sha256`):** `a746db54ab655cda917912886e4032aa693e229016fdb412f13954b201697c2a` (**0 tệp mã ứng dụng bị chỉnh sửa**)
- **Bề mặt trình duyệt đã điều khiển:** Trình duyệt tích hợp sẵn của **Antigravity** (`http://127.0.0.1:3000`, xác thực bởi `BROWSER_HOST_FACTS`, `blocked_origins: none`), bảo vệ nguyên vẹn `9router` tại `http://localhost:20128/` (`HTTP 200`) và FastAPI tại `http://127.0.0.1:8000` (`HTTP 200`).

---

## 1. Tóm Tắt Điều Hành (Executive Summary)

Đợt kiểm định Giai đoạn 1 (`QA-46A`) đã mở và thao tác trực tiếp trên **toàn bộ `31 / 31` route (`100,0%`)** của ứng dụng Web trên trình duyệt Antigravity qua 6 đợt (`Wave 1A`, `1B`, `2`, `3`, `4`, `5A`, `5B`), kết hợp đọc trực tiếp bằng mắt **`85` ảnh chụp màn hình PNG đã làm sạch bí mật**, kiểm tra đa khung hình (`1920×1080`, `1440×900`, `1280×800`, `1024×768`, `768×1024`, `375×812`, `720×450` zoom `200%`), chuyển đổi vai trò thực tế (`@admin`, `qa46_admin`, `qa46_pwchange`, `qa46_manager`, `qa46_viewer`, khách chưa đăng nhập), đối chiếu giá trị kỳ vọng độc lập (`SQL`/`DuckDB`) và hợp nhất toàn bộ `24/24` phát hiện từ `VERIFY-45`.

- **Tổng số phát hiện mở (`QA46-0001..QA46-0039`):** **`39` lỗi & nhược điểm giao diện**
  - **`P0` (`1`):** `QA46-0001` — Chuyển kho/kiểm kê `STOCK-28` chưa kết chuyển bể giá vốn bình quân sang `FINANCE-31`.
  - **`P1` (`16`):** Gồm **5 lỗi giao diện/bảo mật/tương tác nghiêm trọng phát hiện trực tiếp trên trình duyệt** (`QA46-0002` bỏ lọt công thức CSV `=CMD|...`; `QA46-0003` React StrictMode làm liệt hoàn toàn `/analytics` trên khung xương & treo lần mở đầu `/dashboard`, `/sources`; `QA46-0004` mất hoàn toàn `AppShell` Sidebar/Header trên `/inventory`, `/alerts`, `/knowledge`; `QA46-0005` 55 vị trí dùng lớp màu Tailwind v4 không tồn tại làm vô hình thanh hạn mức trên `/organization`; `QA46-0006` tương phản WCAG AA thấp & màu biểu đồ `#F59E0B` `2.15:1`; `QA46-0007` thiếu `Escape`/focus-trap trên 22/23 overlay & 9 ô OIDC/ABAC không nhãn trên `/settings`; `QA46-0008` lệch số liệu `D08`/`D09`/`DashboardSnapshotModal`) cùng các lỗi hợp đồng Mobile, phân quyền/đa tổ chức và cổng chặn AI kế thừa từ `VERIFY-45` (`QA46-0009..QA46-0017`).
  - **`P2` (`18`):** Đè chữ tâm Donut `D08` lên tooltip (`QA46-0018`), Header rớt dòng 2 che nội dung & đè CTA mobile `/sales` (`QA46-0019`), cắt dấu tiếng Việt `"Chưa đủ giá von"` / `"Tra cı"` (`QA46-0020`), khoảng trắng rỗng `300–430px` trên `/dashboard` (`QA46-0021`), chớp chữ sai `"Chưa xuất bản"` trên `/jobs` (`QA46-0022`), lộ mã `CỬA_HÀNG_*`/`location_id`/lỗi chính tả `"kiểm kiểm kê"`/copy cũ `/scenarios` (`QA46-0023`), bảng 360 dòng không phân trang trên `/replenishment` (`QA46-0024`), giữ thẻ kết quả cũ sau xóa tài liệu `/knowledge` (`QA46-0025`), trùng `<h1>`/lồng `<main>` (`QA46-0026`), cảnh báo `<Suspense>` & thiếu `prefers-reduced-motion` (`QA46-0027`), và `QA46-0028..QA46-0035`.
  - **`P3` (`4`):** Lặp `"admin\nadmin"` trên `/audit`, căn chỉnh ô lọc/ngày (`QA46-0036`) và công cụ/test nội bộ (`QA46-0037..QA46-0039`).

---

## 2. Thống Kê Độ Bao Phủ Có Mẫu Số Rõ Ràng (Coverage Metrics)

| Chiều kiểm kê | Đã thực hiện / Mẫu số | Kết quả chi tiết (Không gộp `BLOCKED`/`NOT_RUN` vào `PASS`) |
|---|---|---|
| **Routes thực tế (`apps/web/src/app`)** | **`31 / 31` (`100,0%`)** | `30` route tải và thao tác đầy đủ (`16` route có lỗi/nhược điểm UI, `14` route PASS chức năng chính); **`1` route (`/analytics`) `BLOCKED`** ở tầng UI do `QA46-0003` (`<AnalyticsSkeleton />`) |
| **Trạng thái Route / Tab / Overlay (`ROUTE_INVENTORY.csv`)** | **`34 / 34` (`100,0%`)** | Visual review: `32` `REVIEWED_WITH_FINDINGS`, `2` `REVIEWED_NO_FINDINGS`, `0` `NOT_REVIEWED` |
| **Nhóm điều khiển UI (`CONTROL_INVENTORY.csv`)** | **`59 / 59` (`100,0%`)** | `32` `PASS`, `26` `FAIL` (có ảnh & mã lỗi), **`1` `BLOCKED`** (`CTL-ANL-WORKSPACE-ALL` trên `/analytics`) |
| **Ca kiểm thử tổng hợp (`COVERAGE_MATRIX.csv`)** | **`45 / 46` thực thi (`97,8%`)** | `21` `PASS`, `23` `FAIL`, `1` `BLOCKED` (`/analytics`), **`1` `NOT_RUN`** (`TC-EXT-01`: thiết bị di động vật lý & cổng thanh toán/OIDC/SMTP/FCM/Iceberg thật ngoài môi trường local) |
| **Đối chiếu 45 Prompt + D01–D20 + 206 mục (`FEATURE_TRACEABILITY.csv`)** | **`271 / 271` mục (`100,0%` ánh xạ)** | `45/45` prompt v4, `20/20` khối `D01–D20`, `206/206` mục năng lực v3/v4 đều có kết quả đối chiếu & ghi rõ giới hạn |
| **Suite kỹ thuật nền tảng (kế thừa cùng SHA-256 từ `VERIFY-45` + chạy lại cổng bảo mật/release cuối đợt)** | `372/372` pytest, `137/137` Web unit, `8/8` Mobile unit | `ops_security_scan.py` **`PASSED` (`0` rò rỉ)**, `ops_verify_release.py` **`PASSED`**, `next build` cô lập `36/36` routes |

---

## 3. Contact Sheet Bằng Chứng Ảnh Chụp Tiêu Biểu (`85` Ảnh Trong `evidence/`)

- **Xác thực & Chặn truy cập chưa đăng nhập:**
  - [w1a_login_1440x900.png](evidence/w1a_login_1440x900.png) · [w1a_login_mobile_375x812.png](evidence/w1a_login_mobile_375x812.png) · [w1a_login_recovery_step2_anti_enum.png](evidence/w1a_login_recovery_step2_anti_enum.png)
  - [w1a_unauth_alerts_misleading_rbac_bug.png](evidence/w1a_unauth_alerts_misleading_rbac_bug.png) · [w1a_unauth_inventory_no_shell_8x401_bug.png](evidence/w1a_unauth_inventory_no_shell_8x401_bug.png) · [w1b_change_password_forced.png](evidence/w1b_change_password_forced.png)
- **Dashboard `D01–D20` & `/analytics`:**
  - [w1b_dashboard_initial_skeleton_v45_0024.png](evidence/w1b_dashboard_initial_skeleton_v45_0024.png) · [w1b_dashboard_d06_hover_tooltip_and_header_wrap.png](evidence/w1b_dashboard_d06_hover_tooltip_and_header_wrap.png) · [w1b_dashboard_d08_donut_tooltip_zindex_overlap.png](evidence/w1b_dashboard_d08_donut_tooltip_zindex_overlap.png)
  - [w1b_dashboard_snapshot_modal_mismatch.png](evidence/w1b_dashboard_snapshot_modal_mismatch.png) · [w1b_dashboard_mobile_375x812.png](evidence/w1b_dashboard_mobile_375x812.png) · [w1b_analytics_bricked_skeleton_v45_0024.png](evidence/w1b_analytics_bricked_skeleton_v45_0024.png)
- **Báo cáo, Bán hàng, CSV, Sản phẩm, Kho, Mua hàng, Tài chính, Bổ sung hàng:**
  - [w2_reports_daily_revenue.png](evidence/w2_reports_daily_revenue.png) · [w2_sales_mobile_375x812_header_overlap.png](evidence/w2_sales_mobile_375x812_header_overlap.png) · [w3_sales_csv_bad_validation.png](evidence/w3_sales_csv_bad_validation.png) · [w3_sales_csv_preview_step2.png](evidence/w3_sales_csv_preview_step2.png)
  - [w2_products_modal_neg_price_and_clip.png](evidence/w2_products_modal_neg_price_and_clip.png) · [w3_inventory_desktop.png](evidence/w3_inventory_desktop.png) · [w3_purchasing_desktop.png](evidence/w3_purchasing_desktop.png) · [w3_finance_desktop.png](evidence/w3_finance_desktop.png) · [w3_replenishment_desktop.png](evidence/w3_replenishment_desktop.png)
- **Dự báo, Bất thường, Cảnh báo, Quyết định, Mô phỏng, Trợ lý AI & Tri thức:**
  - [w4_forecasting_desktop.png](evidence/w4_forecasting_desktop.png) · [w4_anomalies_desktop.png](evidence/w4_anomalies_desktop.png) · [w4_alerts_desktop.png](evidence/w4_alerts_desktop.png) · [w4_decisions_desktop.png](evidence/w4_decisions_desktop.png)
  - [w4_scenarios_desktop.png](evidence/w4_scenarios_desktop.png) · [w4_assistant_desktop.png](evidence/w4_assistant_desktop.png) · [w4_assistant_mobile_375.png](evidence/w4_assistant_mobile_375.png) · [w4_knowledge_desktop.png](evidence/w4_knowledge_desktop.png)
- **CRM, Tiếp thị, Gợi ý, Thử nghiệm, Tổ chức, Nguồn, Tác vụ, Lakehouse, DQ, Audit, Ops, Cài đặt & RBAC:**
  - [w5a_customers_desktop.png](evidence/w5a_customers_desktop.png) · [w5a_marketing_desktop.png](evidence/w5a_marketing_desktop.png) · [w5a_recommendations_desktop.png](evidence/w5a_recommendations_desktop.png) · [w5a_experiments_desktop.png](evidence/w5a_experiments_desktop.png)
  - [w5a_organization_tenant_quota.png](evidence/w5a_organization_tenant_quota.png) · [w5a_sources_desktop.png](evidence/w5a_sources_desktop.png) · [w5b_jobs_desktop_initial_flash_bug.png](evidence/w5b_jobs_desktop_initial_flash_bug.png) · [w5b_jobs_desktop.png](evidence/w5b_jobs_desktop.png)
  - [w5b_lakehouse_desktop.png](evidence/w5b_lakehouse_desktop.png) · [w5b_data_quality_desktop.png](evidence/w5b_data_quality_desktop.png) · [w5b_audit_desktop.png](evidence/w5b_audit_desktop.png) · [w5b_ops_desktop.png](evidence/w5b_ops_desktop.png)
  - [w5b_settings_oidc_abac.png](evidence/w5b_settings_oidc_abac.png) · [w5b_rbac_manager_view.png](evidence/w5b_rbac_manager_view.png) · [w5b_rbac_viewer_denied.png](evidence/w5b_rbac_viewer_denied.png) · [w5b_host_verified_login_clean_final.png](evidence/w5b_host_verified_login_clean_final.png)

---

## 4. Hạng Mục `BLOCKED` / `NOT_RUN` Trung Thực & Trạng Thái Dọn Dẹp Dữ Liệu QA

1. **Hạng mục `BLOCKED` trên UI cần sửa trước rồi retest ở `QA-46B`:**
   - Tương tác chi tiết bên trong màn `/analytics` (biểu đồ Pareto/ABC-XYZ, bảng biến động giá–lượng, form mục tiêu KPI trên giao diện) hiện đang `BLOCKED` bởi `QA46-0003` (`<AnalyticsSkeleton />` kẹt vĩnh viễn dưới React StrictMode; tầng API `/api/v1/analytics/*` đã kiểm chứng hoạt động `200 OK`).
2. **Hạng mục `NOT_RUN` / `EXTERNAL_EFFECT_NOT_EXECUTED` do ranh giới hạ tầng ngoài:**
   - Thiết bị di động iOS/Android vật lý hoặc trình giả lập native (`NOT_RUN_PHYSICAL_DEVICE` — máy local không cài Android Emulator/Xcode; đã kiểm chứng hợp đồng API `/api/v1/mobile/*`, unit tests và Expo Web/Hermes bundle).
   - Giao dịch thu tiền thật `VNPay`/`Stripe`, xác thực OIDC thật với máy chủ Google/Microsoft, gửi SMTP email thật, gửi push `FCM/APNs`, trình điều khiển `pymysql`/`pyodbc`, cụm Docker `Iceberg/MinIO` và chạy live GitHub Actions trên đám mây (`EXTERNAL_EFFECT_NOT_EXECUTED` — toàn bộ ranh giới chặn an toàn `fail-closed` trên UI/API đều đã kiểm chứng đạt PASS).
3. **Trạng thái dữ liệu kiểm thử (`TEST_DATA_LEDGER.csv`):**
   - Toàn bộ 5 tài khoản QA tạm (`qa46_admin`, `qa46_manager`, `qa46_analyst`, `qa46_viewer`, `qa46_pwchange`) đã thu hồi phiên, xoay mật khẩu ngẫu nhiên và khóa `is_active = false`; tệp thông tin đăng nhập tạm và tệp upload tạm trong sandbox đã xóa sạch.
   - Tài khoản gốc duy nhất đang hoạt động: `active_admins == ["admin"]`; dữ liệu chuẩn `student_retail_v2_1` bảo toàn nguyên vẹn **`41.136` đơn hàng**, **`4.039` tồn kho**, **`120` mặt hàng**, **Snapshot `#27`** và mô hình **`Phiên 25/11-325dda`**.
