# Handover — REPORT-46: Báo Cáo Excel/PDF, Mẫu Và Lịch Sử

- **Mã tác vụ:** `REPORT-46` (Prompt 13/45 — Đợt C, Kế hoạch v4)
- **Ngày hoàn thành:** `2026-11-25` (Asia/Saigon)
- **Trạng thái bàn giao:** **`READY_FOR_REVIEW`** (chưa tự gán `USER_APPROVED`, không `git commit` / `git push`)
- **Phụ thuộc đã kiểm chứng:** `09 JOBS-58`, `12 ANALYTICS-32`

---

## 1. Tóm Tắt Những Gì Đã Triển Khai

1. **Định Dạng OpenXML `.xlsx` Gốc, CSV UTF-8 BOM & Bản In PDF Đa Trang:**
   - Xây dựng `services/api/app/modules/analytics/xlsx_writer.py` sử dụng thư viện chuẩn Python (`zipfile`, `xml.etree.ElementTree`, `Decimal`) xuất tệp `.xlsx` OpenXML thực thụ gồm **2 trang tính** (`Báo cáo ...` + `Thông tin đối chiếu` lưu tên báo cáo, phiên chụp, `metric_registry_version`, bộ lọc đã ghim, nguồn phân loại và tổng đối chiếu), giữ nguyên kiểu số `Decimal`/`int` cho doanh thu/tồn kho, chuỗi tiếng Việt UTF-8 `inlineStr`, lọc sạch ký tự điều khiển XML và trung hòa công thức bảng tính (`=`, `+`, `-`, `@`, `\t`, `\r` bao gồm trường hợp có khoảng trắng đầu dòng). Tuyệt đối không đổi đuôi CSV thành `.xlsx`.
   - Giữ và đồng bộ xuất CSV UTF-8 BOM (`GET /api/v1/reports/export.csv`) cùng chế độ **In / Lưu PDF** `@media print` A4 ngang tự nạp đủ toàn bộ dòng sau lọc (`include_all_rows=true` tối đa `5.000` dòng, lặp tiêu đề cột qua nhiều trang).
   - Mọi luồng tải tệp đi kèm `Cache-Control: no-store`, `X-Content-Type-Options: nosniff` và ghim phiên bản `expected_snapshot_token` (`409 REPORT_SNAPSHOT_CHANGED` khi dữ liệu nguồn thay đổi giữa lúc xem trước và lúc tải).

2. **Mở Rộng Lên 8 Loại Báo Cáo Đối Chiếu Khớp Nguồn:**
   - `daily_revenue` (*Doanh thu theo ngày*): không điền `0` giả vào ngày không giao dịch, `COUNT(DISTINCT order_id)` không đếm trùng.
   - `period_revenue` (*Doanh thu tuần và tháng*): gộp theo `week | month`, so kỳ `none | previous_period | same_period_last_year`, khóa cảnh báo kỳ chưa trọn ngày lịch (`PARTIAL_BUCKET` -> `INCOMPLETE_CURRENT_BUCKET`, ẩn `%` biến động).
   - `product_performance` (*Hiệu quả sản phẩm*): xuất đủ toàn bộ mặt hàng sau lọc, không cắt Top 5/25.
   - `store_performance` (*Hiệu suất chi nhánh*): đối chiếu đầy đủ `mapped_revenue_vnd + unmapped_revenue_vnd == total_revenue` theo `ORG-45`.
   - `variance_comparison` (*Đối chiếu biến động kỳ*): cầu nối kế toán số học Giá – Sản lượng – Mặt hàng mới/ngừng phát sinh (`ARITHMETIC_ACCOUNTING_BRIDGE`) khớp chính xác từng đồng VND kèm cảnh báo không tự suy diễn nhân quả.
   - `data_quality_governance` (*Chất lượng dữ liệu*): điểm chất lượng 4 tiêu chí, mức tuân thủ hợp đồng dữ liệu và trạng thái độ mới trên phiên chụp đang hiệu lực (`data_quality:view` + `ALL_LOCATIONS`).
   - `current_inventory` (*Tồn kho hiện tại*): tồn thực tế theo kho/địa điểm (`products:view` + `inventory:view`), chặn truyền khoảng ngày lịch sử (`422 INVALID_REPORT_FILTERS`).
   - `revenue_forecast_7d` (*Dự báo doanh thu 7 ngày*): dự báo tổng doanh thu toàn hệ thống có kiểm tra `SOURCE_MISMATCH` (`503`) và chỉ xuất khoảng tham khảo khi `CALIBRATED`.

3. **Mẫu Báo Cáo Có Lịch Sử Phiên Bản, Tác Vụ Xuất Nền & Gửi Thư Fail-Closed (`20261125_0015`):**
   - Tạo 5 bảng PostgreSQL (`report_templates`, `report_template_versions`, `report_export_runs`, `report_delivery_policies`, `report_delivery_logs`) và quyền `"reports:manage"` (`admin`, `manager`).
   - Lưu mẫu báo cáo cá nhân hoặc dùng chung với nhật ký phiên bản bất biến tăng tuần tự (`v1 -> v2 -> ...`), cho phép khôi phục bộ lọc từ bất kỳ phiên bản nào.
   - Nối trực tiếp với `PlatformJobWorker` (`REPORT_SNAPSHOT`, hỗ trợ cả `xlsx` và `csv`, `GET /api/v1/jobs/{job_id}/artifact` và `GET /api/v1/reports/exports/{export_id}/download`). Đặc biệt, `get_system_or_owner_user` và luồng tải/gửi tệp **kiểm tra lại trực tiếp trạng thái hoạt động, quyền RBAC và phạm vi `UserLocationScope` hiện hành của người dùng tại thời điểm chạy job hoặc tải tệp** (thu hồi quyền hoặc khóa tài khoản sẽ chặn ngay với `403`, không bao giờ leo thang thành `admin`).
   - Quản trị gửi thư điện tử **fail-closed**: chỉ gửi thực tế qua SMTP khi `REPORT_EMAIL_DELIVERY_ENABLED=true`, máy chủ/người gửi đã cấu hình, chính sách không gian bật và người nhận thuộc `authorized_recipients`. Khi dịch vụ tắt hoặc SMTP lỗi, ghi nhật ký `BLOCKED_*` / `FAILED_PROVIDER` (`delivered_at = NULL`, khóa bởi `ck_report_delivery_logs_delivered_ts`) và **tuyệt đối không bao giờ đánh dấu `DELIVERED`**.

4. **Không Gian `/reports` 3 Tab Tiếng Việt Đời Thường & Nối `/dashboard` (`D14` + Liên Kết Ngữ Cảnh):**
   - Mở BFF allowlist & binary download stream cho `.xlsx` và `.csv`.
   - Nâng cấp `/reports` thành 3 tab (`Xem trước & Xuất báo cáo`, `Mẫu báo cáo & Phiên bản`, `Lịch sử xuất, Định kỳ & Gửi thư`), đồng bộ URL và mở rộng tóm tắt AI có căn cứ cho cả 8 loại báo cáo.
   - Nâng cấp khối `D14` trên `/dashboard` (`Xuất Excel`, `Xuất CSV`, `Mở Báo cáo`) và bổ sung liên kết `"Báo cáo ..."` truyền nguyên bộ lọc từ `TopProductsTable` (`D07`), `BranchPerformanceCard` (`D09`), `VarianceDriversCard`, `DataQualitySummaryCard` (`D11`) và `ForecastSummaryCard` (`D12`).

---

## 2. Danh Sách Tệp Tạo Mới / Chỉnh Sửa

### Backend & Database
- `services/api/app/modules/auth/schemas.py`
- `services/api/app/core/config.py`
- `services/api/app/core/errors.py`
- `services/api/app/modules/analytics/models.py`
- `services/api/app/modules/analytics/xlsx_writer.py` *(mới)*
- `services/api/app/modules/analytics/reports_schemas.py`
- `services/api/app/modules/analytics/reports_service.py`
- `services/api/app/modules/analytics/reports_governance.py` *(mới)*
- `services/api/app/modules/analytics/reports_router.py`
- `services/api/app/modules/jobs/schemas.py`
- `services/api/app/modules/jobs/service.py`
- `services/api/app/modules/jobs/worker.py`
- `services/api/app/modules/jobs/router.py`
- `services/api/app/ai/schemas.py`
- `services/api/app/ai/context_builder.py`
- `services/api/app/ai/router.py`
- `services/api/migrations/versions/20261125_0015_create_report_templates_exports_and_delivery.py` *(mới)*
- `services/api/tests/analytics/test_report_46_xlsx_and_types.py` *(mới)*
- `services/api/tests/analytics/test_report_46_templates_jobs_delivery_postgres.py` *(mới)*

### Frontend & Tests
- `apps/web/src/lib/auth/bff.ts`
- `apps/web/src/app/api/v1/[...path]/route.ts`
- `apps/web/src/types/reports.ts`
- `apps/web/src/types/ai.ts`
- `apps/web/src/types/jobs.ts`
- `apps/web/src/lib/api/client.ts`
- `apps/web/src/app/reports/page.tsx`
- `apps/web/src/components/reports/report-helpers.ts`
- `apps/web/src/components/reports/report-preview-panels.tsx` *(mới)*
- `apps/web/src/components/reports/reports-view.tsx`
- `apps/web/src/components/jobs/jobs-view.tsx`
- `apps/web/src/components/dashboard/dashboard-helpers.ts`
- `apps/web/src/components/dashboard/dashboard-view.tsx`
- `apps/web/src/components/dashboard/top-products-table.tsx`
- `apps/web/src/components/dashboard/branch-performance-card.tsx`
- `apps/web/src/components/dashboard/dashboard-target-variance-cards.tsx`
- `apps/web/src/components/dashboard/dashboard-side-widgets.tsx`
- `apps/web/tests/unit/auth-bff.test.mjs`
- `apps/web/tests/unit/dashboard-helpers.test.mjs`
- `apps/web/tests/unit/plain-language.test.mjs`

### Tài Liệu & Hồ Sơ Điều Phối
- `docs/REPORTING.md`
- `docs/DECISIONS.md`
- `docs/PROJECT_STATUS.md`
- `docs/orchestration/progress/REPORT-46.md`
- `docs/orchestration/handovers/REPORT-46.md`
- `docs/orchestration/evidence/REPORT-46_RESULTS.json`
- `docs/orchestration/evidence/report_46/` (`browser_qa_report.json` + `7` ảnh PNG)
- `docs/orchestration/TASK_BOARD.md`
- `docs/orchestration/PROGRESS_SUMMARY.md`
- `docs/orchestration/PROMPT_CATALOG_V4.md`
- `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kết Quả Kiểm Thử Thực Tế (Sau Lần Sửa Cuối Cùng)

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** **PASS (`exit_code = 0`)**
  - `[1/5]` Backend `pytest`: **`264 passed`** (`0` failed, `0` skipped)
  - `[2/5]` Web unit tests (`node --test`): **`60 passed`** (`0` failed)
  - `[3/5]` Frontend ESLint: **`0` errors, `0` warnings**
  - `[4/5]` Frontend TypeScript (`tsc --noEmit`): **`0` errors**
  - `[5/5]` Production `next build`: **`22/22` routes compiled & prerendered**
- **Real-Browser Playwright QA Cô Lập (`docs/orchestration/evidence/report_46/browser_qa_report.json`):** **PASS (`15/15` checks, `7` screenshots)**
  - Kiểm chứng 8 thẻ loại báo cáo, kết xuất PDF A4 landscape `7` trang đủ `102` dòng, cảnh báo tháng thiếu ngày (`Kỳ chưa trọn (10/30 ngày)`), tải `.xlsx` OpenXML chuẩn 2 sheet (`4.288` bytes) và `.csv` UTF-8 BOM (`792` bytes), cầu nối biến động kỳ khớp chính xác từng đồng + miễn trừ nhân quả, tạo & nâng phiên bản mẫu `v1 -> v2`, xếp hàng job nền `.xlsx` hoàn tất và tải lại từ lịch sử, tạo lịch chụp báo cáo định kỳ, chính sách & nhật ký chặn gửi thư fail-closed (`Chặn — chưa bật dịch vụ thư`, không báo đã gửi), tải `.xlsx` từ `D14` trên `/dashboard` và mở `/reports?report_type=variance_comparison` giữ nguyên bộ lọc, responsive `0px` tràn ngang qua `1920`, `1440`, `1280`, `768`, `375`, `720` (kể cả `/dashboard` `375px`), RBAC `admin`/`analyst`/`viewer`, `0` thuật ngữ cấm, `0` lỗi console/page/HTTP 5xx bất thường.
- **Canonical Runtime & Invariants:**
  - `http://127.0.0.1:8000/health` (`200`), `http://127.0.0.1:8000/openapi.json` (`122` paths / `137` operations), `http://127.0.0.1:3000/login` (`200`), `http://127.0.0.1:3000/reports` (`200`), `http://127.0.0.1:3000/dashboard` (`200`).
  - `retail_decision_ai` ở Alembic `20261125_0015`, `0` dòng thử nghiệm trong `report_templates`/`report_template_versions`/`report_export_runs`/`report_delivery_policies`/`report_delivery_logs`, `41.136` đơn `student_retail_v2_1` (`42.936` tổng đơn, `240` sản phẩm), `admin` hoạt động, `0` schema tạm còn sót ở `retail_decision_ai_test`, và nguyên vẹn `4/4` SHA-256 baseline Gold/model.

---

## 4. Giới Hạn Nghiệp Vụ & Bước Tiếp Theo Được Mở Khóa

- **Giới hạn trung thực:**
  - Máy chủ SMTP bên ngoài hiện chưa cấu hình trong môi trường local (`REPORT_EMAIL_DELIVERY_ENABLED=false`, `provider_status="NOT_CONFIGURED"`), do đó hệ thống cho phép quản trị danh sách người nhận ủy quyền, xem trước nội dung thư và ghi nhận kiểm toán chặn an toàn mà không gửi thư ra ngoài.
  - Xuất PDF hiện dùng cơ chế `@media print` A4 ngang đa trang trên trình duyệt (đã kiểm chứng tạo tệp PDF thật qua Chromium `7` trang đủ dòng); chưa cài đặt trình dựng PDF nhị phân phía máy chủ để tránh thêm phụ thuộc nặng không cần thiết.
- **Mở khóa bước tiếp theo trong lộ trình v4:**
  - **Prompt 14 — `DASH-47`: Dashboard cá nhân, widget và chia sẻ** (phụ thuộc `04 OVERVIEW-56`, `12 ANALYTICS-32`, `13 REPORT-46` — cả ba đã `READY_FOR_REVIEW`), hoàn tất toàn bộ Đợt C!
