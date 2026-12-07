# Bàn giao thực thi — Prompt 41 (`SAAS-70`: Thuê bao, hạn mức và thương hiệu tổ chức)

- **Mã công việc:** `SAAS-70` (Bước `41/45` lộ trình v4 — **Đợt I**: thứ 5 trong Đợt I)
- **Ngày hoàn tất:** `2026-11-27`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`; biểu giá VND, đơn giá phát sinh và tên miền cục bộ tuân thủ giả định tạm thời tại `UNCONFIRMED_REQUIREMENTS.md` §3.23)*
- **Mục ánh xạ backlog:** `F29-02`, `F29-03`, `F29-05`
- **Cổng bàn giao trực tuyến:** Giao diện Web `http://127.0.0.1:3000` (Header có huy hiệu gói & thương hiệu không chứa bí mật `shell-saas-plan-badge`, `/dashboard` hiển thị gói & thương hiệu tổ chức theo quyền/vai trò, `/settings` hiển thị bảng tóm tắt quyền hiệu lực, `/reports` mang thương hiệu tổ chức lên trang in PDF, `/organization` bổ sung phân mục thứ 5 `Gói thuê bao & Thương hiệu` ẩn với `viewer`), FastAPI `http://127.0.0.1:8000` (`395` đường dẫn / `437` thao tác OpenAPI), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Lược đồ CSDL 3NF (`20261127_0041`) & Backend SAAS (`services/api/app/modules/tenant/`)
- Bổ sung `7` bảng chuẩn hóa 3NF trong PostgreSQL (`188 -> 195` bảng `public`, bảo toàn 100% kiểm thử hạ cấp Alembic `0006`..`0040`): `saas_plans`, `tenant_subscriptions`, `saas_billing_provider_configs`, `saas_usage_records`, `saas_invoices`, `saas_billing_webhook_events`, `tenant_brand_domains`.
- Khóa toàn vẹn tài chính ngay ở tầng PostgreSQL (`CheckConstraint`):
  - `PAID_ZERO_TIER` chỉ hợp lệ khi `total_amount_vnd = 0`.
  - `PAID_PROVIDER_VERIFIED` bắt buộc đồng thời có `provider_invoice_ref` và `webhook_event_id`.
  - `UniqueConstraint("provider_code", "provider_event_id")` + `pg_advisory_xact_lock` + `SELECT ... FOR UPDATE` chống xử lý lặp khi webhook gửi đồng thời; tuyệt đối không tự thu phí hay đánh dấu đã thu tiền khi `UNCONFIGURED`.
- Triển khai danh mục `4` gói (`STANDARD_LOCAL`, `FREE`, `PRO`, `ENTERPRISE`), đo sử dụng thực tế trong kỳ từ bản ghi PostgreSQL (`WORKSPACES`, `ACTIVE_USERS`, `AI_REQUESTS`, `BACKGROUND_JOBS`, `DATA_SOURCES`, `KNOWLEDGE_DOCS`, `REPORT_EXPORTS`) thành bảng kê VND không phát hành trùng (`_issue_invoice_for_period_in_tx`), mã hóa khóa ký xác thực thanh toán bằng `CTR-HMAC-SHA256` (`encrypt_source_secret` / `mask_secret`), loại trừ `saas_billing_provider_configs` khỏi `audit/backup.py` và gói chuyển đổi portability.
- Mở `10` endpoint mới: `9` endpoint `/api/v1/saas/{plans,capabilities,workspace,subscription,usage/meter-invoice,billing-provider,branding,branding/verify-domain-policy,invoices/{invoice_id}/export}` + `POST /api/v1/billing/webhooks/{tenant_id}/{provider_code}` (nâng OpenAPI `385 -> 395` paths / `427 -> 437` operations).
- Ràng buộc liên phân hệ:
  - `FREE` bị chặn `403 TENANT_ENTITLEMENT_REQUIRED` khi chỉnh `custom_branding`, `custom_domain`, và chính sách gửi báo cáo định kỳ `REPORT-46` (`PUT /api/v1/reports/delivery-policy`).
  - `create_tenant_with_workspace` & `update_tenant` khởi tạo/đồng bộ đồng nhất gói thuê bao, cấu hình thanh toán `UNCONFIGURED` và thương hiệu mặc định.
  - Theo dõi mức độ sẵn sàng (`SLA`) đọc trực tiếp từ `OpsTelemetryRollup` (`OPS-39`), báo trung thực `Chưa đủ dữ liệu` khi chưa có bản ghi đo vận hành.
  - Kiểm tra tên miền tùy chỉnh chặn SSRF, `.local`/`.internal`/`localhost`/IP nội bộ, tạo chuỗi DNS TXT (`rdai-verify-...`) và giữ trung thực `tls_verified = False` tại môi trường cục bộ.

### 1.2. Next.js BFF, Thương hiệu, Quản trị & Phân quyền (`apps/web/`)
- Allowlist BFF `/api/v1/saas/*`, hỗ trợ tải tệp `.json` bảng kê qua `isBinaryDownloadRoute` (`sanitizeAttachmentContentDisposition`), đồng thời **chặn `404` đối với `billing/webhooks/*`** trên trình duyệt.
- Xây dựng [saas-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/organization/saas-helpers.ts) & [saas-governance-panel.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/organization/saas-governance-panel.tsx) gắn vào tab thứ 5 trong `/organization` (ẩn với `viewer`), đồng bộ `SAAS_CAPABILITIES_CHANGED_EVENT` không chứa bí mật sang `AppShell`, `/dashboard`, `/settings` và bản in `/reports` dùng 100% tiếng Việt đời thường.

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
   - Backend `pytest`: **`358 passed` (`0` failed, `0` skipped, `24` warnings, `918,43s`)**.
   - Frontend unit tests (`npm run test:unit`): **`130/130 passed`** (gồm `saas-helpers.test.mjs`, `auth-bff.test.mjs`, `plain-language.test.mjs`).
   - ESLint (`npm run lint`): **`0` lỗi**. TypeScript (`npm run typecheck`): **`0` lỗi**. Production build (`npm run build`): **`36` routes thành công**.
   - `scripts/ops_security_scan.py` (chạy lại sau lần sửa cuối cùng): **`PASSED`** (`749` tệp, `276` AST Python, `0` phát hiện bí mật/AST, `dependency_pins_ok=true`, `staging_isolation_ok=true`, `duration_ms=2230`).
2. **Kiểm thử trình duyệt cô lập Playwright Chrome (`scratch/run_saas70_qa.py`, ports `:18081/:13081`):**
   - **`24/24 checks PASSED`**, `7` ảnh tại `docs/orchestration/evidence/saas_70/` (`0` admin console/`4xx` errors, `0` unexpected non-403 console errors, `0` page/`5xx` errors, `0px` tràn ngang qua `1920x1080`, `1440x900`, `1280x720`, `1024x768`, `768x1024`, `375x812` & zoom `200%` ở `720x450`; xác minh khóa `FREE`, bảng kê `PRO` chờ thanh toán trung thực, tùy chỉnh thương hiệu + đối chiếu tên miền TXT giữ `tls_verified=False`, lan tỏa sang `/dashboard`, `/settings`, `/reports`, và chặn `viewer` không lộ tab hay bí mật thanh toán).
3. **Đối soát CSDL chính & tài sản nền (`verify_saas70_live.py`):**
   - `retail_decision_ai`: `alembic_version = 20261127_0041`, `195` bảng `public`, `1` `admin` hoạt động (mật khẩu giữ nguyên), `0` bản ghi giả trong `saas_*` và `tenant_brand_domains`, `0` schema tạm còn sót.
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039`. `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`.
   - Bảo toàn `4/4` SHA-256 của Gold manifests & active models và `active_scoped_suite_run_id = suite_20261125_015345_081834_325dda`.
   - Runtime chuẩn `:8000/:3000` (`/health` `200 READY`, `/health/ready` `200 READY` 4/4 `HEALTHY`, `/openapi.json` `395` paths / `437` operations / `10` SaaS & webhook paths, `/login`, `/organization`, `/dashboard`, `/settings`, `/reports` đều `200`) và `9router` tại `http://localhost:20128/` (`200`) nguyên vẹn.

---

## 3. Rủi ro còn mở & Bước tiếp theo

- **Giới hạn hiện tại (`UNCONFIRMED_REQUIREMENTS.md` §3.23):**
  - Biểu giá gói VND, đơn giá phát sinh và trạng thái xác minh cổng thanh toán/chứng chỉ TLS ở môi trường phát triển cục bộ chưa nối hạ tầng thanh toán thương mại live hay ACME ngoài.
  - Chưa triển khai connector CSDL / POS / ERP và đồng bộ CDC (thuộc bước tiếp theo `42 CONNECT-71`).
- **Bước tiếp theo:** Sẵn sàng triển khai tiếp **Prompt 42 — `CONNECT-71`: Connector CSDL, POS/ERP và CDC** (`docs/orchestration/prompts/v4/42-CONNECT-71-database-cdc-integrations.md`).
