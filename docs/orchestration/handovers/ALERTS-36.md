# Bàn giao `ALERTS-36` — Cảnh báo, thông báo và giao việc

- **Bước kế hoạch v4:** `19/45` (`Đợt D — Predictive AI & MLOps` — khép lại trọn vẹn Đợt D)
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa `USER_APPROVED`, chưa `git commit` / `git push`)*
- **Ngày hoàn tất:** `2026-11-25`
- **Phụ thuộc đã kiểm chứng:** `09 JOBS-58` (Lịch xử lý và trung tâm tác vụ), `18 ANOMALY-49` (Phát hiện bất thường có đánh giá)
- **Danh mục tính năng đáp ứng (`PROMPT_BACKLOG_V4.json`):** `F12-08`, `F16-01`, `F16-02`, `F16-03`, `F16-04`, `F16-05`, `F16-06` + tích hợp chuông thông báo thanh tiêu đề `D01`, khối `D10` (`Việc cần ưu tiên`) và khối `D13` (`Bất thường & sự kiện nổi bật`) trên `/dashboard`

---

## 1. Tóm tắt kiến trúc & kết quả thực tế

1. **Cấu hình quy tắc cảnh báo, Khử trùng lặp đa nguồn & Tách bạch trạng thái cá nhân với vòng đời vận hành (`F16-01`, `F16-02`, `F16-04`):**
   - Triển khai phân hệ `services/api/app/modules/alerts/` và migration PostgreSQL `20261125_0019` (`down_revision = "20261125_0018"`) đồng bộ bằng `pg_advisory_xact_lock`.
   - Danh mục `alert_rule_configs` gồm **5 quy tắc gắn nguồn sự kiện thật đã triển khai** (`ANOMALY_REVENUE_DROP` & `ANOMALY_VOLUME_SHIFT` nối `ANOMALY-49`, `REVENUE_DECLINE_RULE` & `LOW_STOCK_PRIORITY` nối `recommendations` + tồn kho + Gold Parquet, `DATA_FRESHNESS_BREACH` nối `QUALITY-42`, `FORECAST_DRIFT_WARNING` nối `MODEL-48`) và **2 quy tắc chờ phân hệ nguồn** (`PURCHASE_ORDER_OVERDUE`, `RETURN_SPIKE_ALERT`) bị khóa ở `capability_status = 'AWAITING_SOURCE_MODULE'` (`is_enabled = false`, cưỡng bức cả ở tầng dịch vụ `409 ALERT_SOURCE_NOT_IMPLEMENTED` lẫn ràng buộc CSDL `ck_alert_rule_configs_no_enable_unbuilt`).
   - Khử trùng lặp phần cứng bằng partial unique index `uq_alert_events_active_dedupe` trên `(source_namespace, dedupe_key) WHERE lifecycle_status IN ('OPEN', 'ACKNOWLEDGED')`: quét thủ công (`POST /api/v1/alerts/evaluate`) hoặc chạy tự động qua `PlatformJobWorker` (`job_type = 'ALERT_EVALUATION'`) không bao giờ nhân bản cảnh báo trùng đang mở mà chỉ cập nhật `occurrence_count`/`last_seen_at`; sau khi cảnh báo `RESOLVED`, hệ thống tôn trọng cửa sổ chống lặp `max(cooldown_minutes, dedupe_window_hours)` trước khi mở kỳ mới (`episode_number + 1`).
   - Tách bạch nghiêm ngặt **trạng thái hộp thư cá nhân** (`alert_user_states`: `is_read`, `read_at`, `snoozed_until`) với **trạng thái xử lý vận hành chung** (`alert_events.lifecycle_status`: `OPEN -> ACKNOWLEDGED -> RESOLVED`): đánh dấu đã đọc, tạm ẩn cá nhân hay tiếp nhận (`ACKNOWLEDGED`) tuyệt đối không tự đóng cảnh báo (`ACK != RESOLVED`).
2. **Giao việc có người phụ trách, Hạn xử lý, Nhật ký bất biến & Liên kết sâu về nguồn (`F12-08`, `F16-05`):**
   - Triển khai `alert_operational_tasks` (`otsk_...`, vòng đời `OPEN -> IN_PROGRESS -> RESOLVED`, `priority` `HIGH | MEDIUM | LOW`, `due_date`, `assignee_user_id`, `location_public_id`, `alert_event_id`, `source_link_path`) và sổ sự kiện bất biến `alert_operational_task_events` (`otev_...`) ghi lại toàn bộ lịch sử tạo việc, đổi người nhận, đổi hạn, cập nhật trạng thái và ghi chú tiến độ.
   - Kiểm tra chặt chẽ phạm vi chi nhánh của người được giao việc: không cho phép giao việc thuộc một chi nhánh cho tài khoản `SCOPED` không có quyền truy cập chi nhánh đó (`422 ALERT_VALIDATION_ERROR`).
3. **Kênh nhận thông báo Web ưu tiên & Cơ chế Fail-Closed cho Email / Thiết bị di động (`F16-03`, `F16-06`):**
   - Bảng `alert_channel_preferences` và `alert_channel_delivery_logs` quản lý kênh nhận theo từng người dùng: hộp thư Web nội bộ (`WEB_INBOX`) hoạt động mặc định; kênh thư điện tử (`EMAIL_SMTP`) và thông báo đẩy thiết bị di động (`MOBILE_PUSH` chuẩn bị cho `44 MOBILE-54`) chỉ được kích hoạt khi người dùng chủ động đăng ký và dịch vụ/mã thiết bị thật sẵn sàng — khi chưa bật hoặc chưa có hạ tầng/mã thiết bị, hệ thống ghi nhận trung thực `SKIPPED_NOT_OPTED_IN`, `BLOCKED_PROVIDER_DISABLED` hoặc `BLOCKED_NO_DEVICE_TOKEN`, **tuyệt đối không ghi nhận khống trạng thái đã gửi**.
4. **Phân quyền RBAC, Cô lập `ORG-45` & Tích hợp Header `D01` + Tổng quan `D10` / `D13`:**
   - Bổ sung 3 quyền vào `ROLE_PERMISSIONS`: `alerts:view` (`admin`, `manager`, `analyst`, `viewer`), `alerts:triage` (`admin`, `manager`, `analyst`), `alerts:manage` (`admin`, `manager`). Mỗi sự kiện cảnh báo kiểm tra đồng thời quyền nguồn (`required_permission`: `anomalies:view`, `decisions:view`, `data_quality:view`, `forecasting:view`) và phạm vi đơn vị `ORG-45` (`UserLocationScope` -> `403 LOCATION_ACCESS_DENIED` khi truy cập ngoài chi nhánh được cấp) để `unread_count` và danh sách hộp thư khớp 100% quyền thực tế của từng người dùng.
   - Tích hợp biểu tượng chuông **`NotificationBellMenu` (`D01`)** trên thanh tiêu đề `AppShell` hiển thị số chưa đọc thật, hỗ trợ điều hướng bàn phím chuẩn (`Escape` đóng menu và trả tiêu điểm về nút chuông, không dùng `aria-live="assertive"` gây nhiễu trình đọc màn hình), trang `/alerts` 3 phân mục tiếng Việt đời thường (`Hộp thư cảnh báo`, `Giao việc & theo dõi`, `Quy tắc & kênh nhận`), nâng cấp thẻ **`D10` (`PriorityRecommendationsCard`)** hiển thị cả công việc đang giao lẫn cảnh báo ưu tiên, và nối thẻ **`D13` (`AnomalySummaryCard`)** cùng màn hình `/anomalies` sang hộp thư cảnh báo & giao việc.

---

## 2. Danh sách tệp đã tạo mới / chỉnh sửa

- **Backend & Database (`services/api`):**
  - `services/api/migrations/versions/20261125_0019_create_alerts_and_tasks_tables.py` *(mới)*
  - `services/api/migrations/env.py`
  - `services/api/app/modules/alerts/__init__.py` *(mới)*
  - `services/api/app/modules/alerts/models.py` *(mới)*
  - `services/api/app/modules/alerts/schemas.py` *(mới)*
  - `services/api/app/modules/alerts/service.py` *(mới)*
  - `services/api/app/modules/alerts/router.py` *(mới)*
  - `services/api/app/main.py`
  - `services/api/app/modules/auth/schemas.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/modules/jobs/models.py`
  - `services/api/app/modules/jobs/schemas.py`
  - `services/api/app/modules/jobs/service.py`
  - `services/api/app/modules/jobs/worker.py`
  - `services/api/tests/alerts/test_alerts_36_postgres_integration.py` *(mới)*
  - `services/api/tests/auth/test_auth_contract_and_guards.py`
  - `services/api/tests/jobs/test_jobs_postgres_integration.py`
- **Frontend Web App (`apps/web`):**
  - `apps/web/src/types/alerts.ts` *(mới)*
  - `apps/web/src/components/alerts/alert-helpers.ts` *(mới)*
  - `apps/web/src/components/alerts/alerts-view.tsx` *(mới)*
  - `apps/web/src/app/alerts/page.tsx` *(mới)*
  - `apps/web/src/components/layout/notification-bell-menu.tsx` *(mới)*
  - `apps/web/src/components/layout/app-shell.tsx`
  - `apps/web/src/components/layout/nav-items.ts`
  - `apps/web/src/lib/auth/bff.ts`
  - `apps/web/src/lib/auth/redirect.ts`
  - `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/dashboard/dashboard-side-widgets.tsx`
  - `apps/web/src/components/dashboard/dashboard-view.tsx`
  - `apps/web/src/app/dashboard/page.tsx`
  - `apps/web/src/components/anomalies/anomalies-view.tsx`
  - `apps/web/src/components/jobs/jobs-view.tsx`
  - `apps/web/src/types/jobs.ts`
  - `apps/web/src/types/reports.ts`
  - `apps/web/package.json`
  - `apps/web/tests/unit/alert-helpers.test.mjs` *(mới)*
  - `apps/web/tests/unit/auth-bff.test.mjs`
  - `apps/web/tests/unit/plain-language.test.mjs`
- **Hồ sơ kiến trúc, tiến độ & bằng chứng:**
  - `docs/DECISIONS.md` (`ADR-029`)
  - `docs/orchestration/progress/ALERTS-36.md`
  - `docs/orchestration/handovers/ALERTS-36.md`
  - `docs/orchestration/evidence/ALERTS-36_RESULTS.json`
  - `docs/orchestration/evidence/alerts_36/` (`11` ảnh chụp màn hình + `browser_qa_summary.json`)
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kết quả kiểm chứng sau lần sửa cuối cùng

- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local`):** **PASS (`exit 0`)**
  - Backend `pytest`: **`289/289` PASSED** (`0` failed, `0` skipped)
  - Web unit (`node --test`): **`74/74` PASSED** (`0` failed, `0` skipped)
  - ESLint: **`0` errors, `0` warnings**
  - TypeScript (`tsc --noEmit`): **`0` errors**
  - Next.js 16.4.6 production build: **`24/24` routes** (bổ sung `/alerts`)
- **Real-Browser Chrome Playwright E2E QA (`docs/orchestration/evidence/alerts_36/browser_qa_summary.json`):** **`13/13` checks PASSED**
  - Xác minh chuông thông báo Header `D01` (số chưa đọc thật `unreadBadge=4`, đóng bằng phím `Escape` trả tiêu điểm về nút chuông `focusReturned=true`), quét chống lặp không sinh cảnh báo trùng, `Đã tiếp nhận` (`ACKNOWLEDGED`) tách biệt với `Đã xử lý xong` (`RESOLVED`), giao việc từ cảnh báo + nhật ký tiến độ, khóa quy tắc module chưa xây + kênh gửi Email/Mobile fail-closed, nối `D10` & `D13` trên `/dashboard`, RBAC chỉ đọc với `viewer`, và cô lập chi nhánh `ORG-45` của `qa_q1_analyst` (`seesQ1=true`, `leaksQ7=false`, chéo chi nhánh trả `403`, hoàn tất việc được giao).
  - Đạt `0px` tràn ngang qua toàn bộ khung hình `1920×1080`, `1440×900`, `1280×800`, `768×1024`, `375×812`, `720×450` (zoom 200%), `0` từ cấm và `0` lỗi console/page/HTTP 5xx ngoài kịch bản kiểm thử âm (`11` ảnh đã kiểm tra trực quan tại `docs/orchestration/evidence/alerts_36/`).
- **Bảo toàn Runtime & Dữ liệu chuẩn:**
  - Canonical FastAPI `http://127.0.0.1:8000` (`/health`, `/openapi.json`: `162` paths / `181` operations) và Next.js `http://127.0.0.1:3000` (`/login`) trả `200 OK`.
  - PostgreSQL `retail_decision_ai` ở revision `20261125_0019`, nguyên vẹn `41.136` đơn `student_retail_v2_1`, `1` `admin` hoạt động, đồng bộ `7` quy tắc cảnh báo & `26` sự kiện khử trùng lặp, `0` schema tạm còn sót trên `retail_decision_ai_test`.
  - Nguyên vẹn 100% con trỏ `suite_20261125_015345_081834_325dda` và `4/4` mã băm SHA-256 baseline.

---

## 4. Giới hạn hiện tại & Bước tiếp theo đề xuất

- **Giới hạn hiện tại:**
  - Hai quy tắc `PURCHASE_ORDER_OVERDUE` và `RETURN_SPIKE_ALERT` đang giữ trạng thái `AWAITING_SOURCE_MODULE` (`is_enabled=false`) cho đến khi `27 PURCHASE-29` và `29 FINANCE-31` có sự kiện nguồn thật.
  - Gửi thông báo đẩy thiết bị di động (`MOBILE_PUSH`) giữ chế độ fail-closed (`BLOCKED_NO_DEVICE_TOKEN`) cho đến khi `44 MOBILE-54` đăng ký thiết bị thật; gửi thư điện tử (`EMAIL_SMTP`) yêu cầu quản trị viên cấu hình máy chủ SMTP thật và người dùng chủ động bật nhận thư.
- **Bước tiếp theo đề xuất trong lộ trình v4:** **Prompt 20 — `ASSISTANT-35`: Gemini hội thoại, truy vấn và dẫn chứng** (`docs/orchestration/prompts/v4/20-ASSISTANT-35-conversational-bi.md`, mở đầu **Đợt E — Conversational AI, RAG & Agents**).
