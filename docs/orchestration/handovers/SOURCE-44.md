# Handover — SOURCE-44 (Quản lý nguồn và connector đầu tiên)

> **Task:** `SOURCE-44` (Prompt 08/45, Đợt B — v4) | **Ngày:** `2026-11-24` (Asia/Saigon) | **Trạng thái:** **`READY_FOR_REVIEW`**
> **Website bàn giao:** `http://127.0.0.1:3000` (API nội bộ `http://127.0.0.1:8000`) | **Git:** `main` (`HEAD UNBORN`), chưa commit/push/deploy.

---

## 1. Tóm Tắt Những Gì Đã Thực Hiện

### 1.1. Tầng Dữ Liệu, Bảo Mật SSRF/Secret & Connector Backend (`/api/v1/sources/*`)
- **Migration PostgreSQL `20261124_0010` (`services/api/migrations/versions/20261124_0010_create_source_registry_and_connectors.py`):**
  - Tạo 4 bảng mới: `data_sources` (`src_...`, ràng buộc duy nhất `source_namespace + name`), `source_sync_runs` (`srun_...`, lưu lịch sử `cursor_before`/`cursor_after`/`idempotency_key`), `integration_api_keys` (`ikey_...`, chỉ lưu `key_prefix` và `key_hash_sha256`), và `source_webhook_events` (`wevt_...`, unique `source_id + delivery_id` chống phát lại).
- **Bảo mật & Mã hóa (`services/api/app/modules/sources/security.py`):**
  - Mã hóa secret kết nối bằng `v1:<salt>:<nonce>:<cipher>:<mac>` (CTR + HMAC-SHA256) trên server; fail-closed bắt buộc cấu hình `SOURCE_SECRET_KEY` trong `production`; trả về `secret_configured` + `secret_mask` (`••••••••1234`), không bao giờ trả secret gốc qua API GET, log hoặc OpenAPI examples.
  - Chính sách chống SSRF: bắt buộc `https://` (chỉ mở `http://127.0.0.1|localhost` khi `source_allow_loopback_http=True` ngoài `production`), chặn URL nhúng `user:pass@`, fragment `#`, tên miền `.local`/`.internal`/`.localhost`, địa chỉ IP riêng tư/loopback/link-local/metadata (`169.254.169.254`), và kiểm tra lại kết quả DNS để chặn DNS rebinding.
- **Đầu nối chỉ đọc `REST_API_READ` & Webhook (`connector.py`, `service.py`, `router.py`):**
  - `probe_rest_read_connector` và `fetch_rest_read_pages`: chỉ gửi `GET`, tắt `follow_redirects=False` (chặn `3xx`), timeout 10s, trần `1 MiB` mỗi phản hồi, kiểm `Content-Type` JSON, phân trang an toàn tối đa 5 trang / 2.000 dòng, ánh xạ trường nguồn sang cấu trúc đơn hàng chuẩn.
  - `trigger_rest_source_sync`: áp dụng khóa `pg_advisory_xact_lock`, hỗ trợ `idempotency_key` chống chạy lặp, đẩy dữ liệu qua `_commit_canonical_csv_in_tx` + hàng đợi `SalesImportWorker(PUBLISH_ONLY)`, và **chỉ cập nhật `cursor_value` cùng commit DB thành công**; mọi lỗi đều rollback giao dịch dữ liệu và giữ nguyên con trỏ cũ trong bảng `source_sync_runs(status="FAILED")`.
  - **Integration API Keys & Signed Webhook:** Phát hành khóa `rdai_live_...` hiển thị plaintext **duy nhất 1 lần** khi tạo, thu hồi tức thì qua `DELETE /api/v1/sources/api-keys/{key_id}`; endpoint `POST /api/v1/sources/{source_id}/webhook` xác thực `X-Webhook-Timestamp` (cửa sổ 300s), `X-Webhook-Signature` HMAC-SHA256 (`timestamp.raw_body`), `X-Webhook-Delivery` chống trùng lặp, và khóa tích hợp phạm vi `sources:webhook_ingest`.
  - **Danh mục trung thực (`GET /api/v1/sources/connector-catalog`):** Liệt kê `MANUAL_FILE`, `REST_API_READ`, `WEBHOOK_INTAKE` ở trạng thái `READY` và đánh dấu rõ `ERP_POS_SYNC` ở trạng thái `PLANNED_NOT_IMPLEMENTED` (`target_prompt_code = "CONNECT-71"`).

### 1.2. Giao Diện `/sources`, BFF & Liên Kết `D03`/`D17` Trên `/dashboard`
- **Same-Origin BFF & Navigation (`apps/web/src/lib/auth/{bff,redirect}.ts`, `components/layout/nav-items.ts`, `lib/api/client.ts`):**
  - Thêm mục **Kết nối dữ liệu** (`/sources`, quyền `sources:view`), mở allowlist BFF cho `sources/*` (chặn `/webhook` không đi qua BFF trình duyệt), tạo `apps/web/src/types/sources.ts` không dùng `any`.
- **Màn hình `/sources` (`apps/web/src/app/sources/{layout,page}.tsx`, `components/sources/sources-view.tsx`):**
  - 3 tab tiếng Việt đời thường (đã thêm vào `plain-language.test.mjs`):
    1. *Nguồn kết nối & lịch sử đồng bộ* (tạo/sửa nguồn với ô secret luôn để trống khi chỉnh sửa, kiểm tra kết nối, đồng bộ ngay kèm cửa sổ ngày, tạm dừng/kích hoạt lại, bảng lịch sử đồng bộ hiển thị `cursor_before -> cursor_after`).
    2. *Khóa kết nối & điểm nhận đẩy* (tạo khóa theo phạm vi `sources:webhook_ingest` / `sources:read`, banner sao chép 1 lần, thu hồi khóa, hướng dẫn header ký xác thực không kèm bí mật mặc định).
    3. *Danh mục đầu nối hỗ trợ* (hiển thị rõ các đầu nối `Sẵn sàng` và `Chưa triển khai · Lộ trình: CONNECT-71`).
- **Tích hợp `/dashboard` (`apps/web/src/components/dashboard/{source-sync-card,dashboard-view}.tsx`, `app/dashboard/page.tsx`):**
  - Nối `D03` (chỉ báo số nguồn đang bật & thời gian đồng bộ gần nhất khi thực tế có nguồn/lượt chạy) và thẻ `D17` (`SourceSyncCard` có đủ trạng thái Loading/Empty/Error, liên kết tới `/sources`, không tự bịa `"tự động mỗi 15 phút"` khi chưa có scheduler `JOBS-58`).

---

## 2. Những File Đã Tạo / Sửa

- **Tạo mới:**
  - `services/api/app/modules/sources/{__init__,models,security,schemas,connector,service,router}.py`
  - `services/api/migrations/versions/20261124_0010_create_source_registry_and_connectors.py`
  - `services/api/tests/sources/{test_source_security_unit,test_sources_postgres_integration}.py`
  - `apps/web/src/types/sources.ts`
  - `apps/web/src/app/sources/{layout,page}.tsx`
  - `apps/web/src/components/sources/sources-view.tsx`
  - `apps/web/src/components/dashboard/source-sync-card.tsx`
  - `docs/orchestration/progress/SOURCE-44.md`, `handovers/SOURCE-44.md`, `evidence/SOURCE-44_RESULTS.json`
  - `docs/orchestration/evidence/source_44/` (`5` ảnh PNG + `browser_qa_report.json`)
- **Chỉnh sửa:**
  - `services/api/app/core/{config,errors}.py`, `services/api/app/main.py`, `services/api/migrations/env.py`, `services/api/app/modules/auth/schemas.py`
  - `apps/web/src/lib/auth/{bff,redirect}.ts`, `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/layout/nav-items.ts`, `apps/web/src/components/dashboard/dashboard-view.tsx`, `apps/web/src/app/dashboard/page.tsx`
  - `apps/web/tests/unit/{auth-bff,plain-language}.test.mjs`
  - `docs/PROJECT_STATUS.md`, `docs/orchestration/{TASK_BOARD,PROGRESS_SUMMARY,PROMPT_CATALOG_V4}.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`

---

## 3. Kiểm Thử Đã Chạy (Sau Lần Sửa Code Cuối)

1. **`.\scripts\check.ps1 -EnvFile .env.auth.local` (`exit_code = 0`):**
   - Backend `pytest`: **`244 passed`** (`0` failed, `0` skipped — gồm `7` test trong `tests/sources/` kiểm chứng migration `0010` downgrade/upgrade, SSRF/redirect blocking, encryption fail-closed ở production, masked secrets không lọt OpenAPI/GET, pagination + atomic cursor commit vs rollback, API key create-once/revoke, signed webhook HMAC-SHA256 replay protection và RBAC).
   - Frontend `test:unit`: **`54 passed`** (`0` failed, `0` skipped).
   - Frontend `lint`: **`0` lỗi**; `typecheck`: **`0` lỗi**; `next build`: **`20/20` routes** (bao gồm `/sources`).
2. **Playwright Real-Browser QA cô lập (`run_source_44_qa.py` + `run_source_44_browser.mjs`):**
   - Đạt **22/22 checks PASS** trên Chromium thật: empty state `/sources`, chặn SSRF `https://169.254.169.254` qua UI (`422`), tạo `REST_API_READ` nối mock partner HTTP local trong QA harness (secret hiển thị `••••••••2026`, form Sửa để trống mật khẩu), **Kiểm tra kết nối** (`1` bản ghi), **Đồng bộ ngay** tiến con trỏ `cur_qa_tail` & nạp `2` đơn vào lịch sử, tạo khóa `rdai_live_...` 1 lần & thu hồi, tab danh mục hiển thị `CONNECT-71` `Chưa triển khai`, `/dashboard` `D03`/`D17` phản ánh `1 nguồn đang bật` & `Ghi nhận 2 đơn hàng`, 6 kích thước màn hình (`1920/1440/1280/768/375/720`) đạt **`0` tràn ngang**, **`0` từ cấm**, RBAC `analyst` (chỉ đọc) & `viewer` (ẩn nav/card) và **`0` console/page/HTTP 5xx errors**.
3. **Canonical DB & Runtime:**
   - `retail_decision_ai` ở `20261124_0010`, bảo toàn `1` `admin`, `42.936` `sales_orders`, `240` `products`, `0` `data_sources`, và nguyên vẹn SHA-256 `published_gold_manifest.json` (`default_retail`: `671f2687d8f0df2937aba413c609af96d673132cff598913a05050a78a8a49e0`, `student_retail_v2_1`: `5065d5d68732695ff38ae885aeed8d42853247598413bb2367bd26a2a59b632e`) + `active_model.json` (`bc315e740ecf3594d8a8eb4f630b084f11820c979d41f3111fe8782bcf68b0af`, `student_retail_v2_1`: `6ccea152fd17233c029a784b55aca2ddbdbed9a2f7bba40a02bc55fb12a284af`); `:8000/health`, `:3000/login` và `:3000/sources` đều trả `HTTP 200`.

---

## 4. Giới Hạn & Ghi Nhận Thực Tế

- Đồng bộ REST chạy theo thao tác chủ động (`Đồng bộ ngay`) và tiếp nhận webhook ký HMAC; hệ thống chưa có bộ lập lịch định kỳ tự động (`JOBS-58`), và đầu nối POS/ERP hai chiều hoặc CDC CSDL chưa triển khai (`CONNECT-71` được gắn nhãn `PLANNED_NOT_IMPLEMENTED`).
- Trong Playwright QA cô lập, đầu nối REST đọc từ mock HTTP server cục bộ `127.0.0.1` dưới cờ dev `SOURCE_ALLOW_LOOPBACK_HTTP=true`; chưa kết nối tới một partner SaaS internet thật ở ngoài môi trường đồ án.

---

## 5. Bước Tiếp Theo Được Đề Xuất

- Có thể thực hiện **Prompt 09 — `JOBS-58`: Lịch xử lý và trung tâm tác vụ** (phụ thuộc duy nhất vào `08 SOURCE-44` đã `READY_FOR_REVIEW`).
