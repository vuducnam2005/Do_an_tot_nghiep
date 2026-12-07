# Tiến Độ Triển Khai — `TENANT-69` (Tổ chức, workspace và tenant isolation)

- **Bước kế hoạch:** `40/45` (`Wave I` — thứ 4 trong Đợt I)
- **Phạm vi backlog:** `F2-09`, `F26-02`, `F29-01`, `F29-03`, `F29-04`
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0–M6 DONE`)

---

## M0 — Khảo sát Baseline & Xác minh Phụ thuộc (`DONE`)

- **Phụ thuộc bắt buộc đã xác minh trực tiếp qua code & tests:**
  1. `05 ORG-45` (`services/api/app/modules/organization/`): `OrganizationProfile`, `OrgLocation`, `OrgChannelLocationMapping`, `UserLocationMembership`, `UserLocationScope` đã vận hành ổn định, đang phân tách dòng dữ liệu theo `source_namespace` + `OrgLocation`.
  2. `37 AUDIT-67` (`services/api/app/modules/audit/`): `central_audit_events` chuỗi băm `SHA-256` bất biến + `redaction.py` + `backup.py` tách phân vùng mã hóa.
  3. `39 IDENTITY-68` (`services/api/app/modules/identity/`): `identity_*` (`20261127_0039`, `180` bảng `public`), `350` pytest & `125` Web unit tests `PASS`.
- **Khoảng trống kiến trúc được xác định cho `TENANT-69`:**
  - `source_namespace` hiện chỉ là provenance (`student_retail_v2_1`, `default_retail`), chưa có khái niệm `Tenant` / `Workspace` / `TenantMembership` / `TenantResourceBinding` hay `TenantQuota` tường minh.
  - Header giả mạo `X-Tenant-ID` / `X-Workspace-ID` chưa bị chặn fail-closed toàn cục trên `/api/v1/*`; khóa bộ nhớ đệm AI (`AiResponseCache`), `KnowledgeDocument`, `PlatformJob`, `DataSource` webhook và `/dashboard` cần khóa ràng buộc ngữ cảnh `(tenant_id, workspace_id)` thực sự và xóa state client sạch khi chuyển tổ chức.

---

## M1 — Thiết kế Kiến trúc, Lược đồ 3NF & Cô lập Đa lớp (`DONE`)

- Ghi nhận giả định tạm thời §3.22 trong `docs/UNCONFIRMED_REQUIREMENTS.md`.
- Thiết kế migration `20261127_0040` với `8` bảng chuẩn hóa 3NF (`tenants`, `tenant_workspaces`, `tenant_memberships`, `tenant_user_active_contexts`, `tenant_quotas`, `tenant_resource_bindings`, `tenant_portability_bundles`, `tenant_lifecycle_events`; `180 -> 188` bảng `public`, giữ nguyên 100% bảng lịch sử để bảo toàn downgrade `0006`..`0039`).
- Thiết kế guard toàn cục `enforce_request_tenant_headers` gắn ở cấp `FastAPI` trong `app/main.py` (tôn trọng `dependency_overrides` trong test, chặn fail-closed `403`/`404` mọi truy vấn giả mạo `X-Tenant-ID` / `X-Workspace-ID`, lưu `ContextVar` + `request.state.tenant_context`).
- Thiết kế tích hợp kiểm soát xuyên mô-đun:
  - AI Cache SHA-256 key (`build_scoped_cache_key` + `lookup_valid_cache_entry_in_tx`) khóa thêm `tenant_context_key` (`ten_...:wsp_...`) chống rò cache giữa hai tổ chức.
  - Knowledge Docs, Platform Jobs & Sources/Webhooks (`IntegrationApiKey` + `DataSource`) khóa kiểm tra `TenantResourceBinding` + `TenantQuota` (`429 TENANT_QUOTA_EXCEEDED`, `403 TENANT_CROSS_ACCESS_DENIED`).
  - Bảo toàn tuyệt đối dữ liệu gốc `student_retail_v2_1`, `default_retail`, Gold/model SHA-256, `admin` hiện hành và `9router` (`:20128`).
  - Giao diện Header Switcher, `/organization` tab thứ 4 (`Quản trị tổ chức & Cô lập` + `Tổng hợp đa tổ chức` theo quyền), và badge phạm vi Tổ chức/Chi nhánh trên `/dashboard` tự xóa state cũ khi chuyển ngữ cảnh (`TENANT_CONTEXT_CHANGED_EVENT`).


---

## M2 — Lược đồ DB & Alembic `20261127_0040` (`DONE`)

- Tạo `services/api/app/modules/tenant/models.py` gồm `8` bảng chuẩn 3NF (`tenants`, `tenant_workspaces`, `tenant_memberships`, `tenant_user_active_contexts`, `tenant_quotas`, `tenant_resource_bindings`, `tenant_portability_bundles`, `tenant_lifecycle_events`) và migration `20261127_0040` (`180 -> 188` bảng `public`, kiểm chứng downgrade/upgrade roundtrip toàn vẹn).
- Cập nhật `migrations/env.py`, `ops/telemetry.py` (`EXPECTED_ALEMBIC_HEAD = "20261127_0040"`) và loại trừ dữ liệu nhạy cảm khỏi backup theo chuẩn.

## M3 — Cô lập chéo tổ chức, API `/api/v1/tenant/*` & Bản vá liên quan (`DONE`)

- Triển khai `context.py`, `schemas.py`, `service.py`, `router.py` (`12` endpoints `/api/v1/tenant/*`), gắn toàn cục `enforce_request_tenant_headers` qua `run_in_threadpool` + `ContextVar` trên `app.main`, miễn trừ có kiểm soát chỉ cho các diagnostic probe (`/health`, `/health/ready`, `/api/v1/lakehouse/status`) khi không có header ghi đè tổ chức.
- Áp dụng ràng buộc sở hữu & hạn mức (`403`/`429`) trên `sources` (gồm webhook), `jobs` (gồm `idempotency_key`), `knowledge`, `llmops_service` + `conversational_service` (`tenant_context_key` trong SHA-256 cache key).
- Sửa lỗi `ScenarioFilterOptions` (`available_snapshots` fallback `m.gold_run_id`) trong `modules/scenarios/engine.py`.

## M4 — Tích hợp Web BFF, Header Switcher, `/organization` & `/dashboard` (`DONE`)

- Mở allowlist BFF `/api/v1/tenant/*`, tải `.zip` + `X-Content-SHA256`, forward `X-Tenant-ID`/`X-Workspace-ID` an toàn.
- Bổ sung `header-tenant-switcher` trong `app-shell.tsx`, tab thứ 4 `Quản trị tổ chức & Cô lập` trong `organization-view.tsx` / `tenant-governance-panel.tsx` (ẩn với `viewer`), sự kiện `TENANT_CONTEXT_CHANGED_EVENT` xóa state cũ trong `dashboard-view.tsx`, và xử lý tràn ngang responsive tại `badge.tsx`, `assistant-overview-card.tsx`, `dashboard-target-variance-cards.tsx`, `top-products-table.tsx`.

## M5 — Kiểm thử toàn diện & Đối soát live (`DONE`)

- Chrome QA cô lập (`scratch/run_tenant69_qa.py`): **`24/24 checks PASSED`**, `0px` tràn ngang (`1920..375px` & zoom `200%`), `0` admin console/4xx errors, `0` page/`5xx`, `7` ảnh tại `docs/orchestration/evidence/tenant_69/`.
- Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`): **`354 passed` pytest (`775,04s`)**, **`128/128` Web unit**, ESLint `0`, TypeScript `0`, `next build` `36` routes; `ops_security_scan.py` **`PASSED`** (`739` tệp / `272` AST, `0` phát hiện).
- Canonical DB `retail_decision_ai` ở `20261127_0040` (`188` bảng), bảo toàn 100% bất biến `student_retail_v2_1`, `default_retail`, `4/4` SHA-256, `suite_20261125_015345_081834_325dda`, `:8000/:3000` (`385` paths / `427` operations) và `9router` (`:20128`).

## M6 — Tài liệu, Handover & Evidence (`DONE`)

- Cập nhật `docs/DECISIONS.md` (`ADR-050`), `docs/ARCHITECTURE.md` (§31), `docs/PROJECT_STATUS.md`, `docs/orchestration/{PROGRESS_SUMMARY.md,TASK_BOARD.md,PROMPT_CATALOG_V4.md,PROMPT_BACKLOG_V4.json}`, tạo `docs/orchestration/handovers/TENANT-69.md` và `docs/orchestration/evidence/TENANT-69_RESULTS.json` ở trạng thái `READY_FOR_REVIEW`.
