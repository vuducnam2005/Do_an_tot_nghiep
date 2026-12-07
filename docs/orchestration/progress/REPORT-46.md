# Progress — REPORT-46 (Báo cáo Excel/PDF, mẫu và lịch sử)

> **Task:** `REPORT-46` (Prompt 13/45, Đợt C — v4) | **Trạng thái:** **`READY_FOR_REVIEW`** | **Ngày:** `2026-11-25` (Asia/Saigon)

## Nhật ký M0–M6

- **M0 — Khảo sát & Xác minh điều kiện tiên quyết (`DONE`):**
  - Xác nhận đầy đủ 2 phụ thuộc bắt buộc trong source, CSDL và evidence:
    1. `09 JOBS-58`: `services/api/app/modules/jobs/{models,service,worker,router}.py` (`PlatformJobWorker`, `JobSchedule`, `PlatformJob`, `REPORT_SNAPSHOT`), `docs/orchestration/evidence/JOBS-58_RESULTS.json`.
    2. `12 ANALYTICS-32`: `services/api/app/modules/analytics/{deep_schemas,deep_service,models}.py`, migration `20261125_0014`, `260 pytest` pass, `docs/orchestration/evidence/ANALYTICS-32_RESULTS.json`.
  - Khảo sát `services/api/app/modules/analytics/reports_{schemas,service,router}.py`, `services/api/app/ai/context_builder.py`, `apps/web/src/app/api/v1/[...path]/route.ts`, `apps/web/src/components/reports/reports-view.tsx` và `apps/web/src/components/dashboard/dashboard-view.tsx` (`D14` + liên kết ngữ cảnh từng widget).
  - Kiểm tra cấu hình môi trường: chưa cấu hình máy chủ SMTP bên ngoài (`REPORT_EMAIL_DELIVERY_ENABLED=false`), giữ cơ chế gửi thư điện tử fail-closed trung thực.

- **M1 — Thiết kế Quyền, Mô hình Mẫu/Phiên bản/Lịch sử/Email & Migration `20261125_0015` (`DONE`):**
  - Bổ sung quyền `"reports:manage"` cho `admin` và `manager`.
  - Mở rộng `Settings` (`report_email_delivery_enabled=False`, `report_smtp_*`) và các mã lỗi chuẩn (`ReportTemplateNotFoundError`, `ReportTemplateConflictError`, `ReportTemplateForbiddenError`, `ReportExportRunNotFoundError`, `ReportDeliveryBlockedError`).
  - Tạo 5 bảng PostgreSQL qua migration `20261125_0015`: `report_templates` (`rtpl_...`), `report_template_versions` (`rtpv_...`, bất biến `v1, v2, ...`), `report_export_runs` (`rexp_...`), `report_delivery_policies` (`rdpl_...`), và `report_delivery_logs` (`rdlv_...`, ràng buộc cứng `ck_report_delivery_logs_delivered_ts`).
  - Nâng cấp DB `retail_decision_ai` lên `20261125_0015 (head)`.

- **M2 — Triển khai Backend OpenXML `.xlsx` Gốc, 8 Loại Báo Cáo, Tác Vụ Nền & Quản Trị Gửi Thư (`DONE`):**
  - Xây dựng bộ ghi OpenXML `.xlsx` thuần stdlib (`services/api/app/modules/analytics/xlsx_writer.py`) tạo workbook 2 sheet thật (`Báo cáo ...` + `Thông tin đối chiếu`), giữ số nguyên/thập phân `Decimal` chính xác, chuỗi tiếng Việt UTF-8 `inlineStr`, loại bỏ ký tự điều khiển XML và trung hòa công thức bảng tính.
  - Mở rộng `reports_schemas.py` & `reports_service.py` lên đủ 8 loại báo cáo có gắn `metric_registry_version` (`1.0.0`) và `snapshot_token` (`409 REPORT_SNAPSHOT_CHANGED`): `daily_revenue`, `period_revenue` (khóa cảnh báo kỳ chưa trọn lịch), `product_performance`, `store_performance` (`mapped + unmapped == total`), `variance_comparison` (`ARITHMETIC_ACCOUNTING_BRIDGE` không suy diễn nhân quả), `data_quality_governance`, `current_inventory`, `revenue_forecast_7d`.
  - Triển khai `reports_governance.py`, mở rộng `reports_router.py`, `ai/{schemas,context_builder,router}.py`, và tích hợp `PlatformJobWorker` (`jobs/{schemas,service,worker,router}.py`) kiểm tra lại tài khoản đang hoạt động + RBAC + `ORG-45` `UserLocationScope` ngay tại thời điểm chạy job nền, tải tệp lưu trữ và gửi thư điện tử (tài khoản bị thu hồi quyền hoặc vô hiệu hóa không bao giờ leo thang thành `admin`).

- **M3 — Mở Rộng BFF Binary Stream, Không Gian `/reports` 3 Tab & Liên Kết `/dashboard` (`D14`) (`DONE`):**
  - Mở allowlist BFF (`bff.ts`, `route.ts`) cho toàn bộ API `/api/v1/reports/*` và `/api/v1/jobs/{id}/artifact`, truyền tải nhị phân `.xlsx` (`application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`) và `.csv` kèm `Cache-Control: no-store`, `X-Content-Type-Options: nosniff`, `X-Report-Snapshot-Token`.
  - Nâng cấp `/reports` thành không gian 3 tab tiếng Việt đời thường (`Xem trước & Xuất báo cáo`, `Mẫu báo cáo & Phiên bản`, `Lịch sử xuất, Định kỳ & Gửi thư`), hỗ trợ xuất `.xlsx`, `.csv`, hàng đợi nền `.xlsx`, in/lưu PDF A4 landscape đủ dòng, quản lý mẫu `v1 -> v2`, lịch chụp định kỳ và xem trước/kiểm toán gửi thư fail-closed.
  - Nâng cấp `D14` trên `/dashboard` (`Xuất Excel`, `Xuất CSV`, `Mở Báo cáo`) và bổ sung liên kết ngữ cảnh `"Báo cáo ..."` từ các widget `D07`, `D09`, `Giải thích chênh lệch doanh thu`, `D11`, `D12` kèm tinh chỉnh tiêu đề thẻ không tràn ngang ở `375px` và không bó chữ ở lưới 3 cột `1440px`.

- **M4 — Kiểm Thử Tự Động Backend & Frontend (`DONE`):**
  - Viết mới `services/api/tests/analytics/test_report_46_xlsx_and_types.py` và `services/api/tests/analytics/test_report_46_templates_jobs_delivery_postgres.py`; mở rộng `apps/web/tests/unit/{auth-bff,dashboard-helpers,plain-language}.test.mjs`.
  - Chạy `.\scripts\check.ps1 -EnvFile .env.auth.local` sau chỉnh sửa cuối cùng: **264 pytest PASS (0 fail, 0 skip)**, **60 Web unit PASS**, **ESLint 0**, **TypeScript 0**, **`next build` 22/22 routes PASS**.

- **M5 — Nghiệm Thu Trình Duyệt Thực Tế Playwright Cô Lập (`DONE`):**
  - Chạy Playwright cô lập trên PostgreSQL schema riêng + dữ liệu kiểm thử đầy đủ (`docs/orchestration/evidence/report_46/browser_qa_report.json`): **15/15 checks PASS**, **7 ảnh chụp màn hình** đã kiểm tra trực quan, xác minh workbook `.xlsx` chuẩn OpenXML ZIP (`PK\x03\x04` + 2 sheet), PDF A4 ngang 7 trang đủ `102` dòng, mẫu `v1 -> v2`, job nền `.xlsx` hoàn tất, lịch định kỳ, chặn gửi thư fail-closed trung thực, `D14` `.xlsx` + điều hướng widget sang `/reports`, `0px` tràn ngang qua `1920/1440/1280/768/375/720`, RBAC `admin`/`analyst`/`viewer`, `0` thuật ngữ cấm, `0` lỗi console/page/HTTP 5xx ngoài ý muốn.

- **M6 — Khôi Phục Runtime Chuẩn `:8000`/`:3000`, Kiểm Tra Bất Biến & Bàn Giao (`DONE`):**
  - Khởi chạy lại `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local`: `:8000/health` (`200`), `:8000/openapi.json` (`122` paths / `137` operations), `:3000/login` (`200`), `:3000/reports` (`200`), `:3000/dashboard` (`200`).
  - Xác nhận `retail_decision_ai` ở `20261125_0015`, `admin` hoạt động, `41.136` đơn `student_retail_v2_1` (`42.936` tổng đơn, `240` sản phẩm), `0` dòng rác trong các bảng `report_*` và `0` schema tạm còn sót trong `retail_decision_ai_test`, giữ nguyên `4/4` SHA-256 baseline Gold/model.
