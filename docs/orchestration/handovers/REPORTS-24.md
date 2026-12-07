# Handover REPORTS-24 — Báo cáo kinh doanh, tải CSV và in/lưu PDF

- **Trạng thái:** `READY_FOR_REVIEW`
- **Hoàn thành:** 2026-11-24 (Asia/Saigon)
- **Website trực tiếp:** `http://127.0.0.1:3000` (trang mới `/reports`, API nội bộ `http://127.0.0.1:8000`)
- **Phân loại nguồn:** `DEMO_SYNTHETIC_DATA` (namespace active `student_retail_v2_1` từ `DATA-23`; giữ nguyên toàn bộ dữ liệu gốc, `default_retail`, `admin` và model artifacts)

## 1. Đã làm gì và tại sao

1. **Hợp đồng kỹ thuật báo cáo ([docs/REPORTING.md](file:///d:/luufilecode/DoAnTotNghiep/docs/REPORTING.md)):** Định nghĩa đầy đủ 4 báo cáo chỉ đọc (`daily_revenue`, `product_performance`, `current_inventory`, `revenue_forecast_7d`), quy tắc phân quyền RBAC theo miền dữ liệu, chống lấp ngày 0 / không ngoại suy tồn kho lịch sử / dự báo chỉ áp dụng tổng doanh thu toàn hệ thống, snapshot pinning (`snapshot_token` chống lệch giữa xem trước và tải xuống), và chuẩn CSV UTF-8 BOM chống Excel Formula Injection.
2. **Backend Modular Monolith (`services/api/app/modules/analytics/` & `services/api/app/ai/`):**
   - Bổ sung `GET /api/v1/reports/preview` (hỗ trợ lọc, phân trang preview, `include_all_rows` cho bản in tới `5.000` dòng, tổng hợp không trùng lặp ở cấp kỳ và chuỗi tồn kho) và `GET /api/v1/reports/export.csv` (dùng stdlib `csv`, UTF-8 BOM `\ufeff`, tiền VND nguyên không ký hiệu/dấu ngăn cách, ngày ISO `YYYY-MM-DD`, thoát công thức `=`, `+`, `-`, `@`, `\t`, `\r`, đối chiếu `expected_snapshot_token` trả `409 REPORT_SNAPSHOT_CHANGED` nếu dữ liệu thay đổi, `Cache-Control: no-store`).
   - Mở rộng `POST /api/v1/ai/insights` hỗ trợ `context_scope="reports"` với ngữ cảnh tổng hợp giới hạn tối đa 7 dòng đại diện theo đúng bộ lọc báo cáo hiện tại, chỉ thực thi khi người dùng chủ động nhấn nút.
3. **Next.js BFF & Web App `/reports` (`apps/web/`):**
   - Mở allowlist BFF cho `GET /api/v1/reports/preview` và stream binary CSV có kiểm soát cho duy nhất `GET /api/v1/reports/export.csv` (kiểm tra `Content-Type: text/csv`, làm sạch `Content-Disposition`, giữ JSON error envelope & `HttpOnly` cookie session an toàn).
   - Xây dựng trang `/reports` với điều hướng Sidebar, 4 thẻ chọn loại báo cáo theo quyền, bộ lọc theo ngữ cảnh (khóa nút tải/in/AI khi bộ lọc đang sửa chưa bấm `Áp dụng`), bảng xem trước phân trang, bản in `@media print` A4 landscape (`window.print()` tự nạp đủ toàn bộ dòng sau lọc và ẩn sidebar/bộ lọc/nút bấm, lặp `<thead>` qua nhiều trang), và khối **Xem tóm tắt** AI theo yêu cầu (`assistant:use`).

## 2. File tạo / sửa

- **Hợp đồng & Tài liệu:** [REPORTING.md](file:///d:/luufilecode/DoAnTotNghiep/docs/REPORTING.md), [ARCHITECTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/ARCHITECTURE.md), [DECISIONS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DECISIONS.md) (`ADR-021`), [PROJECT_STATUS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/PROJECT_STATUS.md), `docs/orchestration/{CURRENT_STATE,TASK_BOARD,PROGRESS_SUMMARY}.md`.
- **Backend:** [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py), [main.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/main.py), [reports_schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/reports_schemas.py), [reports_service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/reports_service.py), [reports_router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/analytics/reports_router.py), `services/api/app/ai/{schemas,context_builder,service,router}.py`, [retail_assistant.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/ai/prompts/retail_assistant.py).
- **Frontend & BFF:** [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts), [redirect.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/redirect.ts), [route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/[...path]/route.ts), [client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts), [ai.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/ai.ts), [reports.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/reports.ts), [nav-items.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/nav-items.ts), [app-shell.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/app-shell.tsx), [globals.css](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/globals.css), `apps/web/src/app/reports/{layout,page}.tsx`, `apps/web/src/components/reports/{report-helpers.ts,reports-view.tsx}`.
- **Tests & Evidence:** [test_reports_api.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/analytics/test_reports_api.py), [auth-bff.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/auth-bff.test.mjs), [plain-language.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/plain-language.test.mjs), [REPORTS-24.md](../progress/REPORTS-24.md), [REPORTS_24_RESULTS.json](../evidence/REPORTS_24_RESULTS.json), và `docs/orchestration/evidence/reports_24/` (4 tệp CSV mẫu, PDF 9 trang `120` dòng, `3` ảnh chụp desktop/mobile, `browser_verification_summary.json`).

## 3. Kết quả kiểm thử & bảo toàn sau sửa cuối

- `.\scripts\check.ps1 -EnvFile .env.auth.local`: exit **`0`** — **203 pytest (0 failed, 0 skipped), 44 Web unit (0 failed), ESLint 0, TypeScript 0, `next build` 18/18 routes**.
- Playwright E2E cô lập (`m5_harness.py` + `m5_browser.mjs` tại `13024`/`18024`): **27/27 checks PASS** (`1440×900`, `768×1024`, `375×812`, 0 console/page/5xx errors, tải đủ `731` / `121` / `361` / `8` dòng CSV UTF-8 BOM, xuất PDF A4 landscape 9 trang `93.840 bytes` chứa đủ `120` sản phẩm, **`2/2` live Gemini `200 OK`**, `0` tự gọi AI khi mở trang/đổi bộ lọc/tải CSV, `viewer` tải được báo cáo và không thấy AI).
- Canonical `http://127.0.0.1:8000/health` (`200`), `http://127.0.0.1:3000/login` (`200`), `student_retail_v2_1` (`41.136` đơn / `4.618.756.400 VND` / `120` sản phẩm / `4.039` tồn), `default_retail` (`1.800` đơn / `667.340.000 VND`), `auth_users` (`1` admin) bảo toàn 100%.

## 4. Giới hạn

- Nguồn runtime hiện tại giữ nguyên `DEMO_SYNTHETIC_DATA` (`student_retail_v2_1`).
- Không hỗ trợ `.xlsx` gốc, sinh PDF phía server, email/lịch gửi định kỳ hay tùy biến cột động theo đúng phạm vi `REPORTS-24`.
- Chưa tự gán `USER_APPROVED` và không `git commit` / `push` / deploy.
