# Progress — SOURCE-44 (Quản lý nguồn và connector đầu tiên)

> **Task:** `SOURCE-44` (Prompt 08/45, Đợt B — v4) | **Trạng thái:** **`READY_FOR_REVIEW`** | **Ngày:** `2026-11-24`

## Nhật ký M0–M6

- **M0 — Khảo sát & Xác minh điều kiện tiên quyết:** Xác nhận `05 ORG-45` và `07 IMPORT-43` đều ở trạng thái `READY_FOR_REVIEW`, đối chiếu hệ thống quyền `ROLE_PERMISSIONS` (`auth/schemas.py`), phạm vi đơn vị `UserLocationScope` (`organization/access.py`), luồng commit + worker nền bất biến (`sales/worker.py`, `_commit_canonical_csv_in_tx`), BFF allowlist (`bff.ts`, `redirect.ts`) và đặc tả `D03`/`D17` (`DASHBOARD_OVERVIEW_SPEC_V4.md`).
- **M1 — Thiết kế & Migration `20261124_0010`:**
  - Mở rộng RBAC thêm `sources:view` (`admin`, `manager`, `analyst`) và `sources:manage` (`admin`, `manager`); bổ sung `source_secret_key` và `source_allow_loopback_http` (`core/config.py`, fail-closed ngoài development) cùng 6 lỗi chuẩn hóa (`core/errors.py`).
  - Tạo migration `20261124_0010_create_source_registry_and_connectors.py` với 4 bảng PostgreSQL: `data_sources` (`src_...`), `source_sync_runs` (`srun_...`), `integration_api_keys` (`ikey_...`) và `source_webhook_events` (`wevt_...`), đăng ký vào `migrations/env.py` và `main.py`.
- **M2 — Triển khai Backend (`services/api/app/modules/sources/`):**
  - `security.py`: Mã hóa secret phía máy chủ (`v1:` AES/CTR + HMAC-SHA256 kèm bắt buộc `SOURCE_SECRET_KEY` ở production), che mặt nạ bất biến `mask_secret`, chặn SSRF/HTTP không mã hóa (trừ loopback dev khi bật rõ), IP riêng tư/loopback/link-local/metadata (`169.254.169.254`, `.local/.internal`), kiểm DNS trước và chặn DNS rebinding, sinh khóa API băm SHA-256 hiển thị một lần (`rdai_live_...`), và xác thực chữ ký webhook HMAC-SHA256 chống replay 5 phút.
  - `connector.py`: Đầu nối chỉ đọc `REST_API_READ` (`GET`-only, tắt tự động chuyển hướng `follow_redirects=False`, timeout 10s, giới hạn `1 MiB` phản hồi, kiểm `application/json`, phân trang `<= 5` trang / `<= 2.000` bản ghi/đợt, ánh xạ tường minh sang đơn hàng chuẩn).
  - `service.py` & `router.py`: 11 endpoint dưới `/api/v1/sources*` áp dụng RBAC và `UserLocationScope`; kiểm tra kết nối không ghi dữ liệu; đồng bộ đặt `cursor_value` tiến **chỉ khi** transaction ghi `sales_orders`/`SalesImportJob(PUBLISH_ONLY)` commit thành công và rollback nguyên vẹn khi lỗi; quản lý khóa tích hợp (`create` một lần, `revoke` tức thì); webhook signed intake chống trùng `delivery_id`; và `GET /api/v1/sources/connector-catalog` đánh dấu trung thực `ERP_POS_SYNC` là `PLANNED_NOT_IMPLEMENTED` (`CONNECT-71`).
- **M3 — Triển khai Frontend (`/sources`, Same-Origin BFF, `D03`/`D17` trên `/dashboard`):**
  - Mở allowlist BFF cho `sources/*` (tuyệt đối chặn `/webhook` khỏi BFF trình duyệt) và điều hướng `/sources` theo quyền `sources:view`.
  - Tạo `apps/web/src/components/sources/sources-view.tsx` (3 tab: **Nguồn kết nối & lịch sử đồng bộ**, **Khóa kết nối & điểm nhận đẩy**, **Danh mục đầu nối hỗ trợ**) với tiếng Việt đời thường, không prefill secret khi sửa, banner hiển thị khóa một lần, nút **Kiểm tra kết nối** và **Đồng bộ ngay** có cửa sổ ngày.
  - Tạo `source-sync-card.tsx` (`D17`) và nối chỉ báo `D03` trên `dashboard-view.tsx` chỉ phản ánh nguồn & lượt đồng bộ thật (không bịa nhãn "tự động 15 phút").
- **M4 — Kiểm thử tự động & Migrate Canonical DB:**
  - `.\scripts\check.ps1 -EnvFile .env.auth.local`: **244 pytest (`0` fail, `0` skip)** gồm `7` test chuyên biệt `tests/sources/` (cả migration `0010` downgrade/upgrade, SSRF/redirect blocking, cursor atomic commit/rollback, API key lifecycle, signed webhook replay protection), **54 Web unit**, **ESLint 0**, **TypeScript 0**, **`next build` 20 routes**.
  - Áp dụng sạch `alembic upgrade head` (`20261124_0010`) trên `retail_decision_ai`.
- **M5 — Kiểm thử trình duyệt thật Playwright cô lập (`run_source_44_qa.py` + `run_source_44_browser.mjs`):**
  - Đạt **22/22 checks PASS** với mock HTTP partner cục bộ trong harness QA (`SOURCE_ALLOW_LOOPBACK_HTTP=true`): chặn SSRF `169.254.169.254` từ UI (`422`), tạo `REST_API_READ` che secret `••••••••2026`, form Sửa để trống mật khẩu, **Kiểm tra kết nối** (`1` bản ghi), **Đồng bộ ngay** tiến `cur_qa_tail` & nạp `2` đơn qua worker, tạo khóa `rdai_live_...` một lần + thu hồi, tab danh mục hiển thị `CONNECT-71` `Chưa triển khai`, nối `/dashboard` `D03` & `D17` (`1 nguồn đang bật · Ghi nhận 2 đơn hàng`), responsive `0` tràn ngang (`1920/1440/1280/768/375/720`), `0` từ cấm, RBAC `analyst`/`viewer` và `0` console/page/HTTP 5xx. Lưu `5` ảnh PNG tại `docs/orchestration/evidence/source_44/`.
- **M6 — Đồng bộ Canonical & Bàn giao:** Khởi chạy lại canonical `:8000` & `:3000` (`/health`, `/login`, `/sources` trả `200 OK`), bảo toàn `1` `admin`, `42.936` đơn, `240` sản phẩm, `0` `data_sources` và nguyên vẹn SHA-256 manifest/model.
