# REPORTS-24 Progress Log

> **Task:** Báo cáo kinh doanh, tải CSV và in/lưu PDF (`/reports`)
> **Workspace:** `D:\luufilecode\DoAnTotNghiep`
> **Start Timestamp:** 2026-11-24T04:01+07:00
> **Completion Timestamp:** 2026-11-24T04:28+07:00
> **Status:** `READY_FOR_REVIEW`

---

## Milestone Checklist

- [x] **M0 — Khảo sát và bảo vệ hiện trạng**
- [x] **M1 — Thiết kế hợp đồng báo cáo (`docs/REPORTING.md`)**
- [x] **M2 — Backend API báo cáo, CSV UTF-8 BOM, Snapshot Pinning & AI scope**
- [x] **M3 — Next.js BFF CSV whitelist & trang `/reports` chuẩn giao diện**
- [x] **M4 — In / Lưu PDF trình duyệt & AI tóm tắt theo yêu cầu**
- [x] **M5 — Kiểm thử tự động (`pytest`, Web checks, Playwright đa màn hình & 4 vai trò)**
- [x] **M6 — Tài liệu hóa (`ARCHITECTURE.md`, `DECISIONS.md`, `PROJECT_STATUS.md`, handover & evidence)**

---

## Tổng hợp kết quả theo mốc

- **M0:** Xác minh `DATA-23` (`READY_FOR_REVIEW`), đối chiếu số liệu `student_retail_v2_1` (`41.136` đơn / `126.465` dòng / `181.756` đơn vị / `4.618.756.400 VND` / `120` sản phẩm / `4.039` tồn kho), `default_retail` và `auth_users` (`1` admin) vào `tmp/reports24/m0_snapshot.json`.
- **M1:** Chốt hợp đồng kỹ thuật [docs/REPORTING.md](file:///d:/luufilecode/DoAnTotNghiep/docs/REPORTING.md) cho 4 báo cáo (`daily_revenue`, `product_performance`, `current_inventory`, `revenue_forecast_7d`), chính sách không lấp 0 / không tồn lịch sử / tổng hợp không trùng lặp / dự báo tổng hệ thống / snapshot pinning / formula injection protection / RBAC.
- **M2:** Cài đặt `reports_schemas.py`, `reports_service.py`, `reports_router.py` (`GET /api/v1/reports/preview`, `GET /api/v1/reports/export.csv` UTF-8 BOM stdlib `csv`), `InvalidReportFilterError` (`422`), `ReportSnapshotChangedError` (`409`), và `context_scope="reports"` trong `app/ai/*`.
- **M3 & M4:** Mở allowlist BFF chỉ cho `/api/v1/reports/export.csv` stream binary CSV an toàn (`Content-Disposition`, `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`), giữ JSON error & cookie bảo mật; xây dựng `/reports` (`ReportsView`) dùng tiếng Việt đời thường, guard dirty-filter, xuất đầy đủ tập kết quả lọc (CSV & Print PDF `@media print` A4 landscape lặp `<thead>` tải full rows qua `include_all_rows=true`), và nút **Xem tóm tắt** AI chỉ chạy khi bấm nút (`assistant:use`).
- **M5:**
  - `.\scripts\check.ps1 -EnvFile .env.auth.local`: exit **`0`** — **203 pytest** (0 failed, 0 skipped), **44 Web unit** (0 failed), **ESLint 0**, **TypeScript 0**, **`next build` 18/18 routes**.
  - Playwright E2E cô lập (`m5_harness.py` + `m5_browser.mjs` tại `13024`/`18024`): **27/27 checks PASS** (`1440×900`, `768×1024`, `375×812`, tải CSV UTF-8 BOM cho 4 loại báo cáo, PDF A4 landscape `93.840 bytes` đủ `120` dòng sản phẩm, **`2/2` live Gemini**, role `viewer` ẩn AI & tải CSV bình thường, `0` console/page/5xx errors).
- **M6:** Khởi chạy lại daemon canonical `http://127.0.0.1:3000` & `http://127.0.0.1:8000` (`200 OK`), kiểm chứng DB/tệp bảo toàn 100% và hoàn tất tài liệu bàn giao + evidence.
