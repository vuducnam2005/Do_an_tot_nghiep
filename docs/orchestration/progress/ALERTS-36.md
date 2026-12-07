# Tiến độ thực thi — ALERTS-36: Cảnh báo, thông báo và giao việc

- **Mã tác vụ:** `ALERTS-36` (Thứ tự `19/45` — Wave D: Predictive AI & MLOps)
- **Phụ thuộc:** `09 JOBS-58` (Lịch xử lý và trung tâm tác vụ), `18 ANOMALY-49` (Phát hiện bất thường có đánh giá)
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0`–`M6` hoàn tất; chưa `USER_APPROVED` / `git commit` / `git push`)

---

## M0 — Khảo sát baseline, kiểm chứng phụ thuộc & ranh giới bảo vệ

### 1. Kiểm chứng phụ thuộc bắt buộc
- **`09 JOBS-58`:** Đã kiểm chứng mã nguồn và PostgreSQL (`services/api/app/modules/jobs/{models,schemas,service,worker}.py`, Alembic `20261124_0010`..`20261125_0018`, endpoint `/api/v1/jobs*`, `PlatformJobWorker` với lease/idempotency).
- **`18 ANOMALY-49`:** Đã kiểm chứng mã nguồn và PostgreSQL (`services/api/app/modules/anomalies/{models,schemas,service,router}.py`, Alembic `20261125_0018`, `49` sự kiện bất thường trên `student_retail_v2_1`, cổng chắn `pipeline_gate_status`).
- **Nguồn sự kiện hiện có khác để đối chiếu cảnh báo thật:**
  - `recommendations` (`R1` sụt giảm doanh thu kỳ liên tiếp, cảnh báo tồn kho thấp/hết hàng/bán chậm).
  - `QUALITY-42` (`get_quality_overview`: độ mới dữ liệu `BREACHED`, lệch hợp đồng dữ liệu, đợt nhập bị chặn `halted_batch_alert`).
  - `MODEL-48` (`get_forecast_monitoring`: trôi sai số dự báo `DRIFT_DETECTED` / `SOURCE_OUTDATED`, ứng viên chờ duyệt).
- **Nguồn sự kiện thuộc module chưa triển khai (`PO-29`, `RETURNS-30`, `CRM-32`, `PROMO-33`):** Chỉ đăng ký ở danh mục quy tắc với trạng thái `AWAITING_SOURCE_MODULE` (`is_enabled=false`) và bị chặn bật (`409 ALERT_SOURCE_NOT_IMPLEMENTED`) cho đến khi module nguồn có sự kiện thật.

### 2. Ranh giới bảo vệ dữ liệu chuẩn
- Giữ nguyên tuyệt đối DB chuẩn `retail_decision_ai` (`student_retail_v2_1`, `41.136` đơn hàng, tài khoản `admin`), 4 mã băm SHA-256 của Gold manifests & active ML pointers, và `active_scoped_suite.json` (`suite_20261125_015345_081834_325dda`).
- Mọi kiểm thử tích hợp PostgreSQL dùng schema tạm `test_alerts_36_*` + thư mục tạm `tmp_path` và dọn sạch `DROP SCHEMA ... CASCADE`.

---

## M1 — Thiết kế miền nghiệp vụ, lược đồ `20261125_0019`, phân quyền & tích hợp Tổng quan

### 1. Lược đồ PostgreSQL (`20261125_0019_create_alerts_and_tasks_tables.py`, `down_revision = "20261125_0018"`)
1. `alert_rule_configs`: Cấu hình quy tắc theo `(source_namespace, rule_code)` với `severity` (`CRITICAL | WARNING | INFO`), `is_enabled`, `threshold_value`, `dedupe_window_hours`, `cooldown_minutes`, `capability_status` (`AVAILABLE | AWAITING_SOURCE_MODULE`).
2. `alert_events`: Dòng sự kiện cảnh báo đã khử trùng lặp theo `(source_namespace, dedupe_key)` khi còn hiệu lực/trong thời gian chống lặp; phân biệt rạch ròi vòng đời vận hành `OPEN -> ACKNOWLEDGED -> RESOLVED` (`ACK != RESOLVED`), lưu `occurrence_count`, `first_seen_at`, `last_seen_at`, `location_public_id`, `source_domain`, `source_ref_id`, `source_link_path`, `evidence_json`, `acknowledged_by_user_id`, `resolved_by_user_id`, `resolution_note`.
3. `alert_user_states`: Trạng thái hộp thư cá nhân theo `(alert_event_id, user_id)` — tách biệt hoàn toàn `is_read`/`read_at` và `snoozed_until` khỏi trạng thái vận hành chung (`ACKNOWLEDGED`/`RESOLVED`).
4. `alert_operational_tasks`: Công việc giao xử lý (`OPEN -> IN_PROGRESS -> RESOLVED`) gắn `assignee_user_id`, `due_date`, `priority`, `location_public_id`, liên kết ngược về `alert_event_id` và đường dẫn nguồn (`source_link_path`).
5. `alert_operational_task_events`: Nhật ký bất biến ghi nhận mọi bước tạo việc, đổi trạng thái, đổi người phụ trách, đổi hạn xử lý và ghi chú tiến độ.
6. `alert_channel_preferences` & `alert_channel_delivery_logs`: Tùy chọn nhận thông báo theo người dùng (Web hộp thư nội bộ bật mặc định; Email và Thiết bị di động chỉ chạy sau khi người dùng bật và hạ tầng/quyền thiết bị sẵn sàng — tuyệt đối fail-closed `BLOCKED_PROVIDER_DISABLED` / `BLOCKED_NO_DEVICE_TOKEN`, không bao giờ giả lập đã gửi).
7. Mở rộng ràng buộc `job_type` của `job_schedules` và `platform_jobs` thêm `'ALERT_EVALUATION'` để `PlatformJobWorker` chạy quét cảnh báo định kỳ/thủ công bất biến (idempotent, tuần tự hóa bằng `pg_advisory_xact_lock`).

### 2. Phân quyền RBAC & cô lập chi nhánh (`ORG-45`)
- Quyền mới trong `ROLE_PERMISSIONS`:
  - `alerts:view`: `admin`, `manager`, `analyst`, `viewer` (xem hộp thư, số chưa đọc thật, đánh dấu đã đọc/chưa đọc và tạm ẩn cá nhân; xem danh sách việc & quy tắc trong phạm vi được phép).
  - `alerts:triage`: `admin`, `manager`, `analyst` (tiếp nhận `ACKNOWLEDGED` cảnh báo, cập nhật tiến độ & thêm ghi chú cho việc được giao).
  - `alerts:manage`: `admin`, `manager` (tạo/giao việc, đóng/mở lại cảnh báo hoặc công việc trong phạm vi chi nhánh được phép, chỉnh quy tắc ngưỡng/chống lặp cấp hệ thống khi có `ALL_LOCATIONS`, kích hoạt quét cảnh báo).
- Cô lập dữ liệu:
  - Mỗi cảnh báo mang `required_permission` của miền nguồn (`anomalies:view`, `decisions:view`, `data_quality:view`, `forecasting:view`) — người dùng chỉ thấy và được tính `unread_count` trên cảnh báo mà vai trò của họ có quyền đọc nguồn tương ứng.
  - Người dùng `SCOPED` (`ORG-45`) chỉ thấy cảnh báo và công việc có `location_public_id` nằm trong `allowed_location_public_ids`; mọi truy cập/giao việc chéo chi nhánh hoặc sửa quy tắc toàn hệ thống đều trả `403 LOCATION_ACCESS_DENIED`.

### 3. Hợp đồng API `/api/v1/alerts/*` & tích hợp UI / Tổng quan
- `GET /api/v1/alerts/inbox/summary` — Số chưa đọc thật + danh sách thông báo nhanh cho chuông Header `D01`.
- `GET /api/v1/alerts/workspace` — Hộp thư cảnh báo, công việc, quy tắc, tùy chọn kênh thông báo, danh sách thành viên hợp lệ để giao việc.
- `POST /api/v1/alerts/evaluate` — Quét đánh giá quy tắc cảnh báo bất biến (không nhân bản thông báo trùng).
- `POST /api/v1/alerts/inbox/read-all`, `POST /api/v1/alerts/events/{alert_id}/read`, `POST /api/v1/alerts/events/{alert_id}/snooze`, `POST /api/v1/alerts/events/{alert_id}/triage` (`ACKNOWLEDGE` | `RESOLVE` | `REOPEN`).
- `GET /api/v1/alerts/tasks`, `POST /api/v1/alerts/tasks`, `GET /api/v1/alerts/tasks/{task_id}`, `PATCH /api/v1/alerts/tasks/{task_id}`, `POST /api/v1/alerts/tasks/{task_id}/notes`.
- `PUT /api/v1/alerts/rules/{rule_code}`, `PUT /api/v1/alerts/channels/preferences`, `POST /api/v1/alerts/channels/test-dispatch`.
- Giao diện:
  - `D01` (`AppShell`): Chuông thông báo có badge số chưa đọc thật, popover điều hướng bàn phím (`Escape`, `Tab`), không dùng `aria-live="assertive"` gây nhiễu trình đọc màn hình.
  - Trang `/alerts`: 3 phân khu tiếng Việt đời thường (`Hộp thư cảnh báo`, `Giao việc & theo dõi`, `Quy tắc & kênh nhận`).
  - Tổng quan `/dashboard`: Nối `D10` (`PriorityRecommendationsCard` hiển thị cả việc đang giao & cảnh báo ưu tiên kèm nút mở/giao việc) và `D13` (`AnomalySummaryCard` nối sang hộp thư cảnh báo & giao việc).

---

## M2 — Backend cảnh báo, khử trùng lặp, giao việc, kênh fail-closed & migration `20261125_0019` (Hoàn tất)

- **Các file tạo/sửa:**
  - `services/api/app/modules/alerts/{__init__,models,schemas,service,router}.py`
  - `services/api/migrations/versions/20261125_0019_create_alerts_and_tasks_tables.py` & `services/api/migrations/env.py`
  - `services/api/app/modules/auth/schemas.py` (`alerts:view`, `alerts:triage`, `alerts:manage`)
  - `services/api/app/core/errors.py` (`AlertEventNotFoundError`, `AlertRuleNotFoundError`, `AlertSourceNotImplementedError`, `OperationalTaskNotFoundError`, `AlertValidationError`, `AlertStateConflictError`, `AlertChannelDeliveryBlockedError`)
  - `services/api/app/modules/jobs/{models,schemas,service,worker}.py` (`ALERT_EVALUATION` idempotent job type)
  - `services/api/app/main.py` (`alerts_router`)
  - `services/api/tests/alerts/test_alerts_36_postgres_integration.py`, `services/api/tests/auth/test_auth_contract_and_guards.py`, `services/api/tests/jobs/test_jobs_postgres_integration.py`
- **Kiểm thử M2 đã chạy:**
  - `pytest -q tests/alerts` -> **`3 passed` (exit code `0`)**: xác nhận upgrade/downgrade `20261125_0019`, chặn bật quy tắc của module chưa xây (`409 ALERT_SOURCE_NOT_IMPLEMENTED`), khử trùng lặp qua nhiều lần quét & `PlatformJobWorker`, `READ`/`SNOOZED` cá nhân tách biệt `ACKNOWLEDGED != RESOLVED` + cooldown, vòng đời giao việc `OPEN -> IN_PROGRESS -> RESOLVED` kèm nhật ký tiến độ, cô lập chi nhánh `ORG-45`, RBAC `viewer` và kênh gửi Email/Mobile fail-closed.

---

## M3 & M4 — Frontend `/alerts`, chuông Header `D01` & tích hợp Tổng quan `D10`/`D13` (Hoàn tất)

- **Các file tạo/sửa:**
  - `apps/web/src/types/alerts.ts`, `apps/web/src/types/jobs.ts`, `apps/web/src/types/reports.ts`
  - `apps/web/src/lib/auth/bff.ts`, `apps/web/src/lib/auth/redirect.ts`, `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/alerts/alert-helpers.ts`, `apps/web/src/components/alerts/alerts-view.tsx`, `apps/web/src/app/alerts/page.tsx`
  - `apps/web/src/components/layout/notification-bell-menu.tsx`, `apps/web/src/components/layout/app-shell.tsx`, `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/components/dashboard/dashboard-side-widgets.tsx`, `apps/web/src/components/dashboard/dashboard-view.tsx`, `apps/web/src/app/dashboard/page.tsx`
  - `apps/web/src/components/anomalies/anomalies-view.tsx`, `apps/web/src/components/jobs/jobs-view.tsx`
  - `apps/web/tests/unit/alert-helpers.test.mjs`, `apps/web/tests/unit/auth-bff.test.mjs`, `apps/web/tests/unit/plain-language.test.mjs`, `apps/web/package.json`


---

## M5 — Kiểm thử tự động toàn diện & Nghiệm thu trình duyệt thật Playwright (Hoàn tất)

1. **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`) sau lần sửa mã nguồn cuối cùng:** **PASS (`exit code 0`)**
   - Backend `pytest`: **`289/289` PASSED** (`0` failed, `0` skipped — bao gồm `4` bài kiểm thử mới trong `tests/alerts/test_alerts_36_postgres_integration.py` kiểm chứng catalog/sanitization, upgrade/downgrade `20261125_0019 <-> 20261125_0018`, khử trùng lặp qua nhiều lần quét & `PlatformJobWorker` `ALERT_EVALUATION`, tách biệt `READ`/`SNOOZED` cá nhân với `ACKNOWLEDGED != RESOLVED` + cooldown, vòng đời giao việc `OPEN -> IN_PROGRESS -> RESOLVED` kèm nhật ký bất biến, RBAC `viewer`, cô lập chi nhánh `ORG-45` `SCOPED`, chặn bật quy tắc module chưa xây `409 ALERT_SOURCE_NOT_IMPLEMENTED`, kênh gửi Email/Mobile fail-closed và quy tắc `REVENUE_DECLINE_RULE` / `LOW_STOCK_PRIORITY` trên Gold Parquet).
   - Web unit (`node --test`): **`74/74` PASSED** (`0` failed, `0` skipped — bổ sung `tests/unit/alert-helpers.test.mjs` và mở rộng `auth-bff.test.mjs`, `plain-language.test.mjs`).
   - ESLint: **`0` errors, `0` warnings**.
   - TypeScript (`tsc --noEmit`): **`0` errors**.
   - Next.js 16.4.6 production build: **`24/24` routes** (bổ sung `/alerts`).
2. **Real-Browser Chrome Playwright E2E QA (`docs/orchestration/evidence/alerts_36/browser_qa_summary.json`):** **`13/13` checks PASSED** trên cổng tạm cô lập (`:18036` / `:13036`):
   - Xác minh chuông thông báo Header `D01` hiển thị số chưa đọc thật, mở popover, nhấn `Escape` đóng và trả tiêu điểm (`focus`) về nút chuông mà không dùng `aria-live="assertive"`.
   - Xác minh quét cảnh báo bất biến chống lặp (`0` cảnh báo mới nhân bản, gộp `4` sự kiện đang mở), đánh dấu `Đã tiếp nhận` (`ACKNOWLEDGED`) tách biệt hoàn toàn với `Đã xử lý xong` (`RESOLVED`), giao việc từ cảnh báo cho `qa_q1_analyst` kèm nhật ký tiến độ bất biến, khóa cứng quy tắc chờ module nguồn (`PURCHASE_ORDER_OVERDUE`, `RETURN_SPIKE_ALERT`) và kênh Email/Mobile fail-closed.
   - Xác minh nối khối `D10` (`Việc cần ưu tiên` hiển thị việc đang giao + cảnh báo ưu tiên) và `D13` (`Bất thường & sự kiện nổi bật` nối sang `/alerts?source_domain=ANOMALY`) trên `/dashboard`, RBAC chỉ đọc với `viewer`, và cô lập chi nhánh `ORG-45` cho `qa_q1_analyst` (`seesQ1=true`, `leaksQ7=false`, truy cập chéo chi nhánh trả `403`, cập nhật hoàn tất việc được giao).
   - Đạt `0px` tràn ngang trên toàn bộ `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `720×450` (zoom 200%), `0` lỗi console/page/HTTP 5xx ngoài kịch bản kiểm thử âm, và đã rà soát trực quan toàn bộ `11/11` ảnh chụp màn hình.

---

## M6 — Nâng cấp CSDL chuẩn, khởi chạy lại cổng chuẩn `:8000`/`:3000` & bàn giao (Hoàn tất)

- Nâng cấp PostgreSQL chuẩn `retail_decision_ai` từ `20261125_0018` lên `20261125_0019`: khởi tạo `7` quy tắc cảnh báo (`5` `AVAILABLE` đang bật, `2` `AWAITING_SOURCE_MODULE` khóa tắt) và `26` sự kiện cảnh báo khử trùng lặp trên `student_retail_v2_1`.
- Bảo toàn 100% `41.136` đơn hàng `student_retail_v2_1`, `1` tài khoản `admin` hoạt động, `0` schema `test_*` còn sót trên `retail_decision_ai_test`, con trỏ dự báo `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 baseline.
- Khởi chạy lại dịch vụ chuẩn `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local`: FastAPI `http://127.0.0.1:8000/health` (`200 OK`, OpenAPI `162` paths / `181` operations) và Web App `http://127.0.0.1:3000/login` (`200 OK`).
