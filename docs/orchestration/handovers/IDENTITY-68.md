# Bàn giao thực thi — Prompt 39 (`IDENTITY-68`: Hồ sơ, khôi phục tài khoản, SSO và MFA)

- **Mã công việc:** `IDENTITY-68` (Bước `39/45` lộ trình v4 — **Đợt I**: thứ 3 trong Đợt I)
- **Ngày hoàn tất:** `2026-11-27`
- **Trạng thái:** `READY_FOR_REVIEW` *(chưa tự gán `USER_APPROVED`, chưa `git commit`/`git push`; chưa cấu hình Google/Microsoft OIDC client hoặc SMTP ngoài nên chưa chứng minh xác thực live với nhà cung cấp ngoài — `live_verified: false`)*
- **Mục ánh xạ backlog:** `F2-01`, `F2-02`, `F2-03`, `F2-04`, `F2-05`, `F2-06`, `F2-08`, `F14-06`, `F26-02`, `F26-03`, `F29-03`
- **Cổng bàn giao trực tuyến:** Giao diện Web `http://127.0.0.1:3000` (`/login` với bước thử thách MFA, quên mật khẩu, tự đăng ký theo chính sách & nút OIDC trung thực; `/settings` 5 phân mục tiếng Việt đời thường), FastAPI `http://127.0.0.1:8000` (`373` đường dẫn / `415` thao tác OpenAPI), bảo toàn nguyên vẹn tiến trình `9router` tại `http://localhost:20128/`.

---

## 1. Tóm tắt các hạng mục đã triển khai

### 1.1. Lược đồ CSDL 3NF (`20261127_0039`) & Domain Identity (`services/api/app/modules/identity/` + `auth/`)
- Bổ sung `11` bảng chuẩn hóa 3NF trong PostgreSQL (`169 -> 180` bảng `public`, giữ nguyên cấu trúc bảng `auth_users` & `auth_sessions`, tương thích 100% kiểm thử hạ cấp Alembic `0006`..`0038`): `identity_user_profiles`, `identity_security_policies`, `identity_registration_requests`, `identity_recovery_tokens`, `identity_mfa_credentials`, `identity_auth_challenges`, `identity_session_metadata`, `identity_oidc_providers`, `identity_sso_links`, `identity_access_requests`, `identity_abac_policies`.
- Mở `17` đường dẫn / `17` thao tác mới dưới `/api/v1/identity/*` và `8` đường dẫn / `8` thao tác dưới `/api/v1/auth/*` (`+25` paths / `+25` operations gắn `Cache-Control: private, no-store`), giữ nguyên hoàn toàn hợp đồng `POST /api/v1/auth/login` đối với tài khoản chưa bật MFA.
- **Bảo mật định danh, khôi phục & MFA:**
  - `PATCH /api/v1/identity/me/profile` dùng `extra="forbid"` chống tự gán `role`/`is_admin`/`permissions`.
  - Chính sách mặc định `DISABLED_ADMIN_ONLY`, vai trò tự đăng ký giới hạn ở `viewer | analyst`.
  - `POST /api/v1/auth/recovery/request` trả `202` đồng nhất thời gian chống dò tài khoản; hỗ trợ quản trị viên cấp mã một lần và xác nhận nguyên tử `SELECT ... FOR UPDATE` thu hồi toàn bộ phiên + chặn dùng lại (`409 RECOVERY_TOKEN_REUSED`).
  - MFA TOTP (`RFC 6238` 6 chữ số, `last_verified_step` chống phát lại mã `401 MFA_CODE_REPLAY_BLOCKED`), `8` mã dự phòng dùng một lần băm SHA-256, mã hóa CTR-HMAC-SHA256 bí mật TOTP & OIDC client secret.
- **OIDC PKCE, Phiên, Yêu cầu quyền, ABAC & Backup Exclusion:**
  - OIDC `PKCE S256` + `state`/`nonce` + kiểm chữ ký `RS256` JWKS (fail-closed `503 OIDC_PROVIDER_NOT_CONFIGURED` khi chưa cấu hình ngoài; tách kiểm tra `redirect_uri` loopback phát triển khỏi SSRF checker ngoài).
  - Trần phiên đồng thời, thời hạn tối đa và tùy chọn `lock_on_ip_change` tại `auth/dependencies.py`.
  - Quy trình yêu cầu & thu hồi quyền (`403 SELF_APPROVAL_FORBIDDEN`, `409 LAST_ADMIN_MFA_LOCKOUT_GUARD`, hoàn nguyên snapshot vai trò/phạm vi & thu hồi phiên khi `REVOKE`).
  - Bộ đánh giá ABAC và thực thi runtime `enforce_abac_access` nối vào `/api/v1/audit/events/export` và `/api/v1/customers/{customer_id}?reveal_pii=true` (dùng `extract_optional_bearer_token` & kiểm tra bảng tồn tại cho kiểm thử hạ cấp).
  - Loại trừ 7 bảng bí mật/token/challenge `identity_*` khỏi `business_tables.json.gz` trong `audit/backup.py`.

### 1.2. Next.js BFF Cookie Governance, `/login` & `/settings` (`apps/web/`)
- Mở allowlist BFF cùng origin cho toàn bộ `/api/v1/auth/{public-options,register,recovery/*,oidc/*}` và `/api/v1/identity/*` (bổ sung `DELETE` và phản hồi `204`), quản lý cookie `HttpOnly` `retail_decision_mfa_challenge` không lộ token về trình duyệt.
- Nâng cấp `/login` (thử thách MFA 2 bước, quên mật khẩu / nhập mã khôi phục, tự đăng ký theo chính sách, nút Google/Microsoft trung thực `Chưa cấu hình`) và `/settings` (`5` phân mục tiếng Việt đời thường cho hồ sơ cá nhân đồng bộ Header qua `router.refresh()`, MFA TOTP + mã dự phòng một lần, phiên thiết bị, yêu cầu quyền, cấp mã khôi phục quản trị, chính sách tổ chức, OIDC và ABAC).

---

## 2. Kết quả kiểm thử & Đối soát bất biến

1. **Cổng kiểm tra toàn kho (`.\scripts\check.ps1 -EnvFile .env.auth.local`):**
   - Backend `pytest`: **`350 passed` (`0` failed, `0` skipped, `24` warnings, `769,05s`)**.
   - Frontend unit tests (`npm run test:unit`): **`125/125 passed`** (bao gồm `plain-language.test.mjs`, `auth-bff.test.mjs`, `identity-helpers.test.mjs`).
   - ESLint (`npm run lint`): **`0` lỗi**. TypeScript (`npm run typecheck`): **`0` lỗi**. Production build (`npm run build`): **`36/36` routes thành công**.
   - `scripts/ops_security_scan.py`: **`PASSED`** (`727` tệp nguồn, `266` AST Python, `0` phát hiện bí mật/AST, `dependency_pins_ok=true`, `staging_isolation_ok=true`).
2. **Kiểm thử trình duyệt cô lập Playwright Chrome (`scratch/run_identity68_qa.py`, ports `:18079/:13079`):**
   - **`20/20 checks PASS`**, `9` ảnh lưu tại `docs/orchestration/evidence/identity_68/` (không lưu mật khẩu/mã khôi phục/mã dự phòng trong JSON hay PNG):
     - `/login` hiển thị trung thực nút Google/Microsoft `Chưa cấu hình` không cắt chữ (`Microsoft`), luồng quên mật khẩu & đặt lại mật khẩu thành công cho `analyst_qa`.
     - `/settings` sửa hồ sơ cá nhân đồng bộ Header (`Quản trị Định danh (Mới)`), bật MFA TOTP + nhận 8 mã dự phòng, thử sai mã OTP bị chặn và đăng nhập lại thành công bằng mã dự phòng trên `/login`, quản trị viên cấp mã khôi phục một lần cho `analyst_qa`, tạo & giả lập quy tắc ABAC, `mgr_qa` chưa MFA xuất `/api/v1/audit/events/export` bị chặn `403`, `viewer_qa` không thấy tab quản trị (`0` tab, `403`), gửi yêu cầu nâng quyền -> admin phê duyệt -> thu hồi làm vô hiệu hóa phiên của `viewer_qa` (`401`).
     - `0px` tràn ngang qua cả 7 khung hình (`1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, `390x844`, `360x800`) và `1280x800` thu phóng `200%`; `0` lỗi console/page/HTTP `5xx`.
3. **Đối soát CSDL chính & tài sản nền:**
   - `retail_decision_ai`: `alembic_version = 20261127_0039`, `180` bảng `public`, `1` `admin` hoạt động (giữ nguyên mật khẩu), `0` schema tạm còn sót trên `DATABASE_URL` và `TEST_DATABASE_URL`, `0` dòng giả trong 11 bảng `identity_*`.
   - `student_retail_v2_1`: `41.136` đơn hàng, `360` dòng `stock_balances` tổng `4.039 == 4.039`. `default_retail`: `360` dòng `stock_balances` tổng `8.537 == 8.537`.
   - Bảo toàn `4/4` mã băm SHA-256 của Gold manifests & active forecast models cùng `active_suite_run_id = suite_20261125_015345_081834_325dda`.
   - Runtime chuẩn `:8000/:3000` (`/health` `200 READY`, `/health/ready` `200 READY`, `/openapi.json` `373` paths / `415` operations, `/api/v1/auth/public-options` `200`, `/login`, `/settings`, `/dashboard` `200`) và `9router` tại `http://localhost:20128/` (`200`) nguyên vẹn.

---

## 3. Rủi ro còn mở & Bước tiếp theo

- **Giới hạn hiện tại (`UNCONFIRMED_REQUIREMENTS.md` §3.21):**
  - Chưa cấu hình OIDC Client ID/Secret thật cho Google/Microsoft và máy chủ SMTP gửi thư ngoài nên chưa thực hiện kiểm thử tương tác live với nhà cung cấp định danh ngoài (`oidc_live_verified = false`, `smtp_live_verified = false`); toàn bộ luồng OIDC PKCE/RS256 và khôi phục đã được kiểm thử cô lập với JWKS RSA-2048 sinh mới trong suite test.
  - Chính sách mặc định (`session_max_ttl_hours = 24`, `max_concurrent_sessions_per_user = 5`, `recovery_token_ttl_minutes = 30`, `lock_on_ip_change = False`) là cấu hình bảo mật tạm thời trước khi doanh nghiệp phê duyệt quy chuẩn vận hành chính thức.
- **Bước tiếp theo:** Sẵn sàng triển khai tiếp **Prompt 40 — `TENANT-69`: Đa tổ chức, phân tách không gian dữ liệu và giới hạn gói** (`docs/orchestration/prompts/v4/40-TENANT-69-multitenant-isolation.md`).
