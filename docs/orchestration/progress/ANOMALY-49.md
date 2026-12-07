# Progress Log — Prompt 18: `ANOMALY-49` (Phát hiện bất thường có đánh giá)

- **Prompt ID:** `ANOMALY-49` (`18/45` — Wave D: Predictive AI & MLOps)
- **Feature IDs:** `F4-08`, `F5-10`, `F18-01`, `F18-02`, `F18-03`, `F18-04`, `F18-05`
- **Status:** `READY_FOR_REVIEW`
- **Completed At:** `2026-11-25`

---

## M0 — Context Inspection & Skill Alignment (`DONE`)
- Đã đối chiếu đầy đủ `AGENTS.md`, `PROMPT_RULES.md`, `18-ANOMALY-49-anomaly-detection.md`, `DASHBOARD_OVERVIEW_SPEC_V4.md` (`D13`, `D06`, điều hướng `/anomalies`), `PROMPT_BACKLOG_V4.json`, `FEATURE_BACKLOG_V3.md`, `DESIGN.md`, `docs/DESIGN_SYSTEM.md`, `docs/BRAND_GUIDELINES.md` và 6 skills chuyên ngành.

## M1 — Architecture, Data Model, Evaluation Protocol & UX Plan (`DONE`)
- Chốt giao thức `causal-anomaly-eval-v1` (`anomaly-ensemble-v1.0`), 4 bảng PostgreSQL trong migration `20261125_0018`, quyền `anomalies:view | anomalies:feedback | anomalies:manage`, cô lập `ORG-45` `UserLocationScope`, cổng cách ly ngày thiếu dữ liệu / lịch nghỉ / sự cố đồng bộ và rào chắn chống quy kết gian lận hay nhân quả.

## M2 — Backend Engine, Migration `0018` & FastAPI Endpoints (`DONE`)
- Triển khai `services/api/app/modules/anomalies/{models,schemas,engine,service,router}.py`, đăng ký trong `services/api/app/main.py` và `migrations/env.py`, tạo migration `20261125_0018_create_anomaly_detection_tables.py` (kèm khóa tư vấn `pg_advisory_xact_lock` chống tranh chấp khởi tạo đồng thời) và tích hợp `anomaly_summary` (`D13`) vào `dashboard_schemas.py` & `dashboard_service.py`.
- Viết bộ kiểm thử `services/api/tests/anomalies/test_anomaly_49_engine_and_postgres.py` kiểm chứng zero future leakage, chọn ngưỡng chỉ trên `Validation`, cách ly ngày thiếu & lịch nghỉ, khóa chặn khi lỗi đồng bộ, lưu vết phản hồi qua `episode_fingerprint`, RBAC `viewer` và cô lập `SCOPED` `ORG-45`.

## M3 & M4 — Frontend `/anomalies` Workspace, Sidebar Nav & Dashboard `D13`/`D06` (`DONE`)
- Mở allowlist Same-Origin BFF (`bff.ts`, `redirect.ts`), bổ sung typed API client (`client.ts`, `types/anomalies.ts`), mục điều hướng `/anomalies` (`nav-items.ts`), helper thuần (`anomaly-helpers.ts`) và màn hình `/anomalies` 2 tab tiếng Việt đời thường (`anomalies-view.tsx`, `app/anomalies/{layout,page}.tsx`).
- Nối khối tùy biến `D13` (`AnomalySummaryCard`) trên lưới 12 cột `/dashboard` và điểm đánh dấu + cảnh báo bất thường trực tiếp trên `RevenueTrendChart` (`D06`).

## M5 — Full Verification Gate & Real-Browser Playwright QA (`DONE`)
- Chạy `.\scripts\check.ps1 -EnvFile .env.auth.local` sau lần sửa cuối cùng: **`285/285` pytest PASSED**, **`71/71` Web unit PASSED**, **ESLint `0`**, **TypeScript `0`**, **Next.js build `23/23` routes**.
- Chạy kiểm thử trình duyệt cô lập Playwright (`docs/orchestration/evidence/anomaly_49/browser_qa_report.json`): **`14/14` checks PASSED**, `0px` tràn ngang qua `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `720×450` (zoom 200%), `0` từ cấm / quy kết gian lận / nhân quả, `0` lỗi console/page/HTTP 5xx, kiểm tra trực quan đầy đủ `11/11` ảnh chụp màn hình.

## M6 — Canonical Runtime Restoration & Handover Artifacts (`DONE`)
- Nâng cấp PostgreSQL `retail_decision_ai` lên `20261125_0018`, đồng bộ phiên bộ dò chuẩn `arun_20261125_055436_920040_6914b1` trên `student_retail_v2_1` (`49` sự kiện, `outage_false_drop_rate = 0.0`, mã băm `fe7b61635962a4f57056ed8b8c5ff0629a90627e63a8ad83846cd3a1fef35311`), bảo toàn `41.136` đơn, `1` `admin`, `0` schema test dư thừa, con trỏ `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 baseline.
- Khởi chạy lại canonical `:8000` (`/health`, `/openapi.json`: `149` paths / `166` operations) và `:3000` (`/login`) trả `200 OK`, ghi nhận `ADR-028` và hoàn thiện bàn giao `ANOMALY-49`.
