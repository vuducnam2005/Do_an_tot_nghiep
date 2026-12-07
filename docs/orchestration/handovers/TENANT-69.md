# Bàn giao thực thi — Prompt 40 (`TENANT-69`: Tổ chức, workspace và tenant isolation)

- **Mã công việc:** `TENANT-69` (Bước `40/45` lộ trình v4 — **Đợt I**: thứ 4 trong Đợt I)
- **Ngày hoàn tất:** `2026-11-27`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`; hạn mức gói và lưu giữ mặc định là giả định tạm thời trước bước `41 SAAS-70`)*
- **Mục ánh xạ backlog:** `F2-09`, `F26-02`, `F29-01`, `F29-03`, `F29-04`
- **Cổng bàn giao trực tuyến:** Giao diện Web `http://127.0.0.1:3000` (Header có `header-tenant-switcher`, `/dashboard` có biểu ngữ phạm vi tổ chức + xóa state cũ khi chuyển ngữ cảnh, `/organization` có thẻ thứ 4 `Quản trị tổ chức & Cô lập` ẩn với `viewer`), FastAPI `http://127.0.0.1:8000` (`385` đường dẫn / `427` thao tác OpenAPI), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Lược đồ CSDL 3NF (`20261127_0040`) & Domain Tenant (`services/api/app/modules/tenant/`)
- Bổ sung `8` bảng chuẩn hóa 3NF trong PostgreSQL (`180 -> 188` bảng `public`, bảo toàn 100% kiểm thử hạ cấp Alembic `0006`..`0039`): `tenants`, `tenant_workspaces`, `tenant_memberships`, `tenant_user_active_contexts`, `tenant_quotas`, `tenant_resource_bindings`, `tenant_portability_bundles`, `tenant_lifecycle_events`.
- Tách biệt rạch ròi **`source_namespace` (chỉ là provenance của Lakehouse/ML)** khỏi ranh giới bảo mật `tenant_id` / `workspace_id`, giữ nguyên vẹn toàn bộ lịch sử `student_retail_v2_1` (`41.136` đơn hàng) và `default_retail`.
- Mở `12` đường dẫn / `12` thao tác dưới `/api/v1/tenant/*` (`context`, `context/switch`, `admin/tenants`, `admin/workspace`, `admin/workspaces`, `admin/memberships`, `admin/quotas`, `admin/retention`, `admin/export-portability`, `admin/portability-bundles/{id}/download`, `admin/events`, `cross-org/summary`).
- Guard toàn cục `enforce_request_tenant_headers` (`async` + `run_in_threadpool` + `ContextVar` reset an toàn): khởi tạo lười `ten_default_retail` / `wsp_default_main` dưới `pg_advisory_xact_lock`, chặn `fail-closed` `403 TENANT_CROSS_ACCESS_DENIED` / `404` khi giả mạo `X-Tenant-ID`, `X-Workspace-ID`, `?tenant_id=`, `?workspace_id=` kèm ghi sự kiện kiểm toán `ACCESS_CONTROL` (`CROSS_TENANT_SPOOF_BLOCKED`), và giữ miễn trừ có kiểm soát chỉ cho probe chẩn đoán (`/health`, `/health/ready`, `/api/v1/lakehouse/status`) khi không gửi header ghi đè tổ chức.
- Áp dụng kiểm soát sở hữu & hạn mức (`403` / `429 TENANT_QUOTA_EXCEEDED`) trên:
  - `sources` (danh sách, đồng bộ, API key và đối chiếu chéo tổ chức giữa `DataSource` với `IntegrationApiKey` tại webhook).
  - `jobs` (enqueue, phạm vi `idempotency_key` tách theo tổ chức, schedule, retry/cancel, artifact, hạn mức ngày).
  - `ai/knowledge_service.py` (ACL tìm kiếm, chữ ký corpus, quản trị tài liệu theo tổ chức, bảo toàn tài liệu seed hệ thống chỉ đọc).
  - `ai/llmops_service.py` & `ai/conversational_service.py` (nối `tenant_context_key` vào payload SHA-256 của `build_scoped_cache_key`, kiểm & ghi hạn mức `ai_request` ngày).
- Gói xuất chuyển đổi ZIP+JSON không chứa bí mật (`bundle_sha256` / `content_sha256`, chống path traversal), chính sách lưu trữ (`dry_run` / thực thi bảo toàn `central_audit_events`), bảo vệ chủ sở hữu cuối cùng (`409 LAST_TENANT_OWNER_PROTECTED`), và tổng hợp liên đơn vị có kiểm soát `cross-org/summary` (`tenant:cross_org:view` trên các tổ chức `ACTIVE`).
- Xử lý bản vá ổn định `ScenarioFilterOptions` (`available_snapshots` fallback `m.gold_run_id`) trong `modules/scenarios/engine.py`.

### 1.2. Next.js BFF, Header Switcher, `/organization` & `/dashboard` (`apps/web/`)
- Allowlist BFF `/api/v1/tenant/*`, streaming `.zip` kèm header `X-Content-SHA256`, chỉ forward `X-Tenant-ID`/`X-Workspace-ID` hợp lệ (`/^[a-z0-9_-]{4,36}$/i`).
- Header switcher (`header-tenant-switcher` trong `app-shell.tsx`), chuyển ngữ cảnh phát `TENANT_CONTEXT_CHANGED_EVENT` để `dashboard-view.tsx` dọn sạch state tổ chức cũ trước khi nạp lại, và phân mục `Quản trị tổ chức & Cô lập` trong `organization-view.tsx` / `tenant-governance-panel.tsx` (ẩn với `viewer`) dùng 100% tiếng Việt nghiệp vụ thuần.
- Sửa tràn ngang responsive ở `badge.tsx`, `assistant-overview-card.tsx`, `dashboard-target-variance-cards.tsx`, `top-products-table.tsx`.

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
   - Backend `pytest`: **`354 passed` (`0` failed, `0` skipped, `24` warnings, `775,04s`)**.
   - Frontend unit tests (`npm run test:unit`): **`128/128 passed`** (gồm `auth-bff.test.mjs`, `tenant-helpers.test.mjs`, `plain-language.test.mjs`).
   - ESLint (`npm run lint`): **`0` lỗi**. TypeScript (`npm run typecheck`): **`0` lỗi**. Production build (`npm run build`): **`36` routes thành công**.
   - `scripts/ops_security_scan.py`: **`PASSED`** (`739` tệp, `272` AST Python, `0` phát hiện bí mật/AST, `dependency_pins_ok=true`, `staging_isolation_ok=true`, `duration_ms=1906`).
2. **Kiểm thử trình duyệt cô lập Playwright Chrome (`scratch/run_tenant69_qa.py`, ports `:18080/:13080`):**
   - **`24/24 checks PASSED`**, `7` ảnh tại `docs/orchestration/evidence/tenant_69/` (`0px` tràn ngang qua `1920x1080`, `1440x900`, `1280x720`, `1024x768`, `768x1024`, `375x812` & zoom `200%` ở `720x450`; `0` admin console/`4xx` errors, `0` unexpected non-403 console errors, `0` page/`5xx` errors; xác minh onboarding tổ chức B, xuất gói ZIP, tổng hợp liên tổ chức, chuyển ngữ cảnh trên `/dashboard`, và fail-closed `403` với `viewer_qa`).
3. **Đối soát CSDL chính & tài sản nền (`verify_tenant69_live.py`):**
   - `retail_decision_ai`: `alembic_version = 20261127_0040`, `188` bảng `public`, `1` `admin` hoạt động (mật khẩu giữ nguyên), `0` schema tạm còn sót trên cả `DATABASE_URL` và `TEST_DATABASE_URL`, `0` dòng giả trong 8 bảng `tenant_*` (khởi tạo lười khi đăng nhập thực tế).
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039`. `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`.
   - Bảo toàn `4/4` SHA-256 của Gold manifests & active models và `active_scoped_suite_run_id = suite_20261125_015345_081834_325dda`.
   - Runtime chuẩn `:8000/:3000` (`/health` `200 READY`, `/health/ready` `200 READY` 4/4 `HEALTHY`, `/openapi.json` `385` paths / `427` operations / `12` tenant paths, `/login`, `/organization`, `/dashboard` `200`) và `9router` tại `http://localhost:20128/` (`200`) nguyên vẹn.

---

## 3. Rủi ro còn mở & Bước tiếp theo

- **Giới hạn hiện tại (`UNCONFIRMED_REQUIREMENTS.md` §3.22):**
  - Hạn mức mặc định của gói (`max_workspaces=5`, `max_users=25`, `max_sources=10`, `max_jobs_per_day=50`, `max_ai_requests_per_day=200`, `max_knowledge_docs=100`), thời gian lưu giữ mặc định và mô hình dùng chung cluster PostgreSQL (`ten_*` logic isolation) là thiết lập tạm thời trước khi doanh nghiệp phê duyệt quy chuẩn thương mại & phân tầng gói.
  - Chưa triển khai thanh toán, gói cước tự động hay thương hiệu riêng theo tổ chức (thuộc bước tiếp theo `41 SAAS-70`).
- **Bước tiếp theo:** Sẵn sàng triển khai tiếp **Prompt 41 — `SAAS-70`: Thuê bao, hạn mức và thương hiệu tổ chức** (`docs/orchestration/prompts/v4/41-SAAS-70-subscription-white-label.md`).
