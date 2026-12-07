# Tiến Độ Triển Khai — `IDENTITY-68` (Hồ sơ, khôi phục tài khoản, SSO và MFA)

- **Bước kế hoạch:** `39/45` (`Wave I` — thứ 3 trong Đợt I)
- **Phạm vi backlog:** `F2-01`, `F2-02`, `F2-03`, `F2-04`, `F2-05`, `F2-06`, `F2-08`, `F14-06`, `F26-02`, `F26-03`, `F29-03`
- **Trạng thái hiện tại:** `READY_FOR_REVIEW` (`M0–M6 DONE`, chưa `USER_APPROVED` / commit / push)

---

## M5 — Kiểm Thử Toàn Dự Án, Bảo Mật & Trình Duyệt Thật (`DONE`)

- `.\scripts\check.ps1 -EnvFile .env.auth.local`: **`350 pytest passed`** (`0` failed, `0` skipped, `24` warnings, `769,05s`), **`125` Web unit tests passed** (kể cả `plain-language.test.mjs`, `auth-bff.test.mjs`, `identity-helpers.test.mjs`), **ESLint `0`**, **TypeScript `0`**, **`next build` `36/36` routes**.
- `scripts/ops_security_scan.py`: **`PASSED`** (`727` tệp nguồn, `266` AST Python, `0` rò rỉ bí mật/AST).
- Playwright Chrome cô lập (`scratch/run_identity68_qa.py`, ports `:18079/:13079`): **`20/20 checks PASS`**, `0` console errors / page errors / HTTP `5xx`, `0px` tràn ngang qua `1920x1080`, `1440x900`, `1280x800`, `1024x768`, `768x1024`, `390x844`, `360x800` và `1280x800` zoom `200%`; `9` ảnh sạch lưu tại `docs/orchestration/evidence/identity_68/`.

---

## M6 — Nâng Cấp Canonical Runtime, Tài Liệu & Bàn Giao (`DONE`)

- Nâng cấp canonical PostgreSQL `retail_decision_ai` lên `20261127_0039` (`180` bảng `public`, `1` `admin` giữ nguyên mật khẩu, `0` schema tạm còn sót trên `DATABASE_URL` & `TEST_DATABASE_URL`, `0` dòng giả tại `identity_*`, bảo toàn 100% `student_retail_v2_1` `41.136` đơn & `360` balances `4.039==4.039`, `default_retail` `360` balances `8.537==8.537`, `active_suite_run_id` và `4/4` baseline SHA-256).
- Khởi chạy lại `.\scripts\dev.ps1 -ApiEnvFile .env.auth.local`: `/health` & `/health/ready` `200 READY`, `/openapi.json` `373` paths / `415` operations, `/api/v1/auth/public-options` `200 DISABLED_ADMIN_ONLY`, `/login`, `/settings`, `/dashboard` `200`, và `9router` tại `http://localhost:20128/` `200`.
- Cập nhật `docs/DECISIONS.md` (`ADR-049`), `docs/ARCHITECTURE.md` (`§30`), `docs/PROJECT_STATUS.md`, `docs/orchestration/PROGRESS_SUMMARY.md`, `docs/orchestration/TASK_BOARD.md`, `docs/orchestration/PROMPT_CATALOG_V4.md`, `docs/orchestration/PROMPT_BACKLOG_V4.json`, `docs/orchestration/handovers/IDENTITY-68.md`, và `docs/orchestration/evidence/IDENTITY-68_RESULTS.json`.

---

## M3–M4 — Frontend Next.js & BFF Cookie Governance (`DONE`)

- Cập nhật `apps/web/src/lib/auth/bff.ts`, `apps/web/src/app/api/v1/[...path]/route.ts`, `apps/web/src/types/auth.ts`, `apps/web/src/types/identity.ts`, `apps/web/src/lib/api/client.ts` (hỗ trợ hai cookie `HttpOnly` cho phiên + MFA challenge, không lộ token ra trình duyệt, hỗ trợ `DELETE` và phản hồi `204`).
- Hoàn thiện giao diện `apps/web/src/components/auth/login-view.tsx` (bước xác thực 2 lớp, quên mật khẩu / nhập mã khôi phục, tự đăng ký theo chính sách, nút Google/Microsoft trung thực `Chưa cấu hình` khi chưa cấp secret), `identity-helpers.ts`, `identity-security-panels.tsx`, và `settings-view.tsx` (hồ sơ cá nhân đồng bộ Header qua `router.refresh()`, MFA TOTP + mã dự phòng một lần, phiên thiết bị, yêu cầu cấp/thu hồi quyền, cấp mã khôi phục quản trị, chính sách tổ chức, OIDC và ABAC).
- Kiểm chứng cổng Web `npm.cmd run test:unit && lint && typecheck && build`: `125/125` unit test đạt (kể cả `plain-language.test.mjs`), `0` lỗi ESLint/TypeScript, build `36/36` route.

---

## M2 — Backend FastAPI, Bảo Mật Identity, OIDC/MFA, ABAC & Migration (`DONE`)

- Triển khai `services/api/app/modules/identity/` (`models.py`, `crypto.py`, `schemas.py`, `abac.py`, `oidc_service.py`, `service.py`, `router.py`) + mở rộng `auth/router.py` (`/public-options`, `/register`, `/recovery/request`, `/recovery/confirm`, `/oidc/{provider_key}/start`, `/oidc/{provider_key}/callback`) & `auth/dependencies.py` (`lock_on_ip_change`).
- Bổ sung migration `20261127_0039` (`169 -> 180 -> 169` bảng `public`) và loại trừ 7 bảng bí mật/challenge/token `identity_*` khỏi `business_tables.json.gz` trong `audit/backup.py`; nối `enforce_abac_access` vào `audit/router.py` và `customers/router.py`.
- Xác minh `pytest tests/auth/test_identity_68_sso_mfa_abac_recovery.py tests/auth/test_auth_contract_and_guards.py tests/audit/ -v`: `15 passed` (`0` lỗi).

---

## M0 — Khảo sát Baseline & Xác minh Phụ thuộc (`DONE`)

- **Phụ thuộc bắt buộc đã xác minh:**
  1. `05 ORG-45` (`services/api/app/modules/organization/`): `OrgLocation`, `UserLocationMembership`, `UserLocationScope` vận hành chuẩn, hỗ trợ cô lập `ALL_LOCATIONS` vs `SCOPED`.
  2. `37 AUDIT-67` (`services/api/app/modules/audit/`): `central_audit_events` có trigger PostgreSQL bất biến, chuỗi băm SHA-256, `redaction.py`, `backup.py` tách phân vùng auth mã hóa `CTR-HMAC-SHA256` (`_AUTH_EXCLUDED_FROM_PLAINTEXT`).
- **Hiện trạng & khoảng trống cần đóng ở `IDENTITY-68`:**
  1. `auth_users` hiện chỉ cho phép admin tạo/sửa user, chưa có self-profile (`email`, `department`, `job_title`, timezone/locale), chưa có quy trình tự đăng ký theo chính sách (`DISABLED_ADMIN_ONLY | APPROVAL_REQUIRED`), chưa có luồng quên/khôi phục mật khẩu chống dò tên & chống tái sử dụng token.
  2. Chưa có MFA TOTP (`RFC 6238`) + mã dự phòng một lần + chống phát lại theo step thời gian, chưa có cấu hình/luồng OIDC PKCE cho Google/Microsoft (khi chưa có secret ngoài thì sẵn sàng hạ tầng + kiểm thử cô lập, không giả xác thực live).
  3. Chưa có metadata thiết bị/chính sách phiên đồng thời, yêu cầu cấp/phê duyệt/thu hồi quyền và bộ đánh giá chính sách ABAC theo vai trò/phạm vi chi nhánh/giờ/MFA.
  4. `_AUTH_EXCLUDED_FROM_PLAINTEXT` trong `audit/backup.py` cần mở rộng bao gồm mọi bảng secret/challenge/token của `identity_*` để gói sao lưu không rò bí mật.

---

## M1 — Thiết kế Kiến trúc, Bảo mật & Lược đồ (`DONE`)

- Ghi nhận giả định tạm thời §3.21 trong `docs/UNCONFIRMED_REQUIREMENTS.md`.
- Migration `20261127_0039` bổ sung `11` bảng 3NF giữ nguyên cột `auth_users`/`auth_sessions` để tương thích 100% kiểm thử downgrade (`169 -> 178` bảng tùy cấu trúc, chốt đúng `11` bảng chuẩn): `identity_user_profiles`, `identity_security_policies`, `identity_registration_requests`, `identity_recovery_tokens`, `identity_mfa_credentials`, `identity_auth_challenges`, `identity_session_metadata`, `identity_oidc_providers`, `identity_sso_links`, `identity_access_requests`, `identity_abac_policies` (`169 -> 180` bảng `public`).
- Chốt bất biến bảo mật:
  - Không tự đổi mật khẩu `admin` chuẩn, không ghi mã khôi phục/bí mật TOTP/client secret vào log hoặc evidence.
  - Khóa chống nâng quyền tự sửa hồ sơ, khóa tự duyệt `access_request`, khóa leo thang vai trò `admin`, khóa chống vô hiệu hóa/MFA lockout quản trị viên hoạt động cuối cùng.
  - Mở luồng MFA challenge hai bước trên `/api/v1/auth/login` + `/api/v1/identity/mfa/verify-login` và BFF cookie `HttpOnly` mà giữ nguyên 100% tương thích đăng nhập không bật MFA hiện hữu.
