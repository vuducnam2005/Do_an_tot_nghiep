# Tiến độ triển khai AUTH-16 — Quản lý tài khoản, phân quyền và Cài đặt

- **Trạng thái tổng thể:** `READY_FOR_REVIEW`
- **Đặc tả:** [AUTH-16-rbac-user-management-settings.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/prompts/AUTH-16-rbac-user-management-settings.md)
- **Ngày cập nhật:** 2026-11-23

---

## Tổng quan mốc M0–M6

| Mốc | Nội dung | Trạng thái | Ghi chú |
| --- | --- | --- | --- |
| M0 | Khảo sát & baseline | `DONE` | Đọc cấu trúc Auth/BFF/Web hiện tại, `/settings` placeholder; ghi nhận `alembic_version=20261122_0002`, `1` user `admin` (`is_admin=true`, `is_active=true`), `sales_orders=0`. Không sửa/reset `admin`. |
| M1 | Schema migration & hợp đồng RBAC | `DONE` | Tạo migration `20261123_0003` (`auth_users.role` + sync check constraint, `auth_sessions.public_id` & `client_ip`); cập nhật `ARCHITECTURE.md`, `DECISIONS.md` (`ADR-014`), `UNCONFIRMED_REQUIREMENTS.md` (§3.2). |
| M2 | Backend RBAC, Users & Sessions API | `DONE` | Triển khai `role`/`permissions` + `require_permission`/`require_sales_write_user`, 6 endpoint `/auth/users*` và `/auth/sessions*`, last-admin `FOR UPDATE` guard, khóa user tự thu hồi mọi phiên active; 51/51 tests `auth` + `sales` PASS trên schema PostgreSQL cô lập (gồm `downgrade base -> upgrade head`). |
| M3 | Mở rộng Next.js BFF allowlist & Web client | `DONE` | Mở allowlist BFF cho `auth/users*`, `auth/sessions*` và method `PATCH` qua kiểm tra `Origin` + `Content-Type` + Bearer injection; cập nhật `types/auth.ts`, `api/client.ts` và `auth-bff.test.mjs` (`34/34` Web unit PASSED). |
| M4 | Xây dựng giao diện `/settings` thật & ẩn/hiện menu theo quyền | `DONE` | Thay thế placeholder `/settings` bằng [settings-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/settings/settings-view.tsx), helper vai trò tiếng Việt đời thường, cập nhật `AppShell`/`nav-items` lọc menu theo quyền & badge vai trò, mở quyền nhập CSV cho `manager` trên `/sales`; đạt **37/37** Web unit, **0** lỗi ESLint/TypeScript. |
| M5 | Kiểm thử PostgreSQL cô lập, `check.ps1` & Playwright E2E 3 viewport | `DONE` | Thêm [test_rbac_and_users_postgres.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/auth/test_rbac_and_users_postgres.py), nâng cấp DB app lên `20261123_0003` (giữ nguyên `admin` & `sales_orders=0`), `.\scripts\check.ps1 -EnvFile .env.auth.local` đạt **160 pytest (0 failed, 0 skipped), 37 Web unit, 0 ESLint/TS, `next build` 16/16 routes**; Playwright E2E đa ngữ cảnh cô lập đạt **22/22 checks** (`1440×900`, `768×1024`, `375×812`, `0` console/page/5xx, `7` ảnh). |
| M6 | Bàn giao, tài liệu & khởi chạy cổng `3000`/`8000` | `DONE` | Cập nhật `AUTHENTICATION.md`, `PROJECT_STATUS.md`, `CURRENT_STATE.md`, `TASK_BOARD.md`, `PROGRESS_SUMMARY.md`, bàn giao [AUTH-16.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/handovers/AUTH-16.md) và [AUTH_16_RESULTS.json](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/evidence/AUTH_16_RESULTS.json). |

---

## M0 — Khảo sát & Baseline (`DONE`)

- **Cấu trúc Backend hiện có (`services/api/app/modules/auth/`):**
  - `auth_users` (`id`, `username`, `display_name`, `password_hash` Argon2id, `is_active`, `is_admin`, `must_change_password`, `created_at`, `updated_at`) và `auth_sessions` (`id`, `user_id`, `token_hash` SHA-256, `created_at`, `expires_at`, `revoked_at`).
  - Dependencies hiện tại chỉ có 2 mức (`require_business_user` và `require_admin_business_user` dựa trên `is_admin`).
  - Toàn bộ router nghiệp vụ (`analytics`, `lakehouse`, `ai`, `forecast`, `recommendations`, `sales` GET) dùng `require_business_user`; `sales` write (`preview`, `commit`, `retry`) dùng `require_admin_business_user`.
- **Cấu trúc Web/BFF hiện có:**
  - `apps/web/src/app/settings/page.tsx` đang render `PlaceholderModule` (`"Chưa sẵn sàng"`).
  - `apps/web/src/app/api/v1/[...path]/route.ts` mới export `GET` và `POST` (chưa export `PATCH`), allowlist trong `apps/web/src/lib/auth/bff.ts` chỉ có `auth/login`, `auth/me`, `auth/logout`, `auth/change-password`.
- **Trạng thái PostgreSQL chính (`retail_decision_ai`):**
  - `alembic_version = ["20261122_0002"]`
  - `auth_users`: 1 bản ghi (`id=1`, `username="admin"`, `is_active=true`, `is_admin=true`, `must_change_password=false`)
  - `auth_sessions`: tổng `9` bản ghi (`1` đang hoạt động)
  - `sales_orders`: `0` bản ghi; `26/26` tệp `data/` giữ nguyên hash.

---

## M1 — Schema Migration & Hợp Đồng RBAC (`DONE`)

- Tạo [20261123_0003_add_rbac_role_and_session_metadata.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261123_0003_add_rbac_role_and_session_metadata.py):
  - Bổ sung `auth_users.role` (`admin | manager | analyst | viewer`), backfill theo `is_admin` (`true -> 'admin'`, `false -> 'analyst'`), kèm check constraint `ck_auth_users_valid_role` và `ck_auth_users_admin_role_sync` (`(role = 'admin') = is_admin`).
  - Bổ sung `auth_sessions.public_id` (`ses_<20hex>`, `UNIQUE NOT NULL`) và `auth_sessions.client_ip` (`VARCHAR(64)`).
  - Giữ DB chính ở `20261122_0002` cho tới khi kiểm thử schema cô lập tại M5 đạt.
- Cập nhật [ARCHITECTURE.md](file:///d:/luufilecode/DoAnTotNghiep/docs/ARCHITECTURE.md) (§14), [DECISIONS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/DECISIONS.md) (`ADR-014`) và [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md) (§3.2).

---

## M2 — Backend RBAC, Users & Sessions API (`DONE`)

- [errors.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/core/errors.py): bổ sung `RolePermissionDeniedError` (`403`), `LastAdminProtectedError` (`409`), `UserNotFoundError` (`404`), `UsernameAlreadyExistsError` (`409`), `SessionNotFoundError` (`404`).
- [models.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/models.py) & [schemas.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/schemas.py): ánh xạ `role` + đồng bộ `is_admin`, `permissions` trên `AuthUserPublic`, schema `AuthUserSummary`, `AuthUserListResponse`, `CreateUserRequest`, `UpdateUserRequest`, `AuthSessionItem`, `AuthSessionListResponse`, `RevokeSessionsResponse`.
- [service.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/service.py) & [router.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/router.py): triển khai `list_users`, `create_member_user` (`must_change_password=true`), `update_member_user` (khóa hàng `FOR UPDATE` chống race condition khi kiểm tra admin hoạt động cuối cùng, tự động thu hồi toàn bộ phiên active khi khóa tài khoản), `revoke_all_user_sessions`, `list_user_sessions`, `revoke_own_session`, làm sạch `client_ip` và không bao giờ trả `password_hash`/`token_hash`.
- [dependencies.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/app/modules/auth/dependencies.py) & các router nghiệp vụ (`ai`, `ml`, `analytics`, `lakehouse`, `recommendations`, `sales`): gắn `require_permission(...)` và `require_sales_write_user`.
- Kiểm thử `pytest services\api\tests\auth services\api\tests\sales`: **51/51 PASSED** (bao gồm `alembic downgrade base -> upgrade head -> upgrade head` với migration `20261123_0003` trên schema cô lập).

---

## M3 — Mở rộng Next.js BFF Allowlist & Web Client (`DONE`)

- [auth.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/types/auth.ts): thêm `UserRole`, `role` + `permissions` vào `AuthUserPublic`, cùng `AuthUserSummary`, `AuthUserListResponse`, `CreateUserRequestPayload`, `UpdateUserRequestPayload`, `AuthSessionItem`, `AuthSessionListResponse`, `RevokeSessionsResponsePayload`.
- [bff.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/auth/bff.ts) & [route.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/api/v1/[...path]/route.ts): mở đúng allowlist (`auth/users`, `auth/users/{id}` `PATCH`, `auth/users/{id}/revoke-sessions`, `auth/sessions`, `auth/sessions/{ses_id}/revoke`), giữ kiểm tra `Origin`, `Content-Type: application/json`, cookie `HttpOnly` và giới hạn dung lượng body.
- [client.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/lib/api/client.ts): bổ sung `fetchAuthMe`, `fetchOwnSessions`, `revokeOwnSession`, `fetchUsersDirectory`, `createMemberUser`, `updateMemberUser`, `revokeUserSessions` (hỗ trợ `PATCH`).
- [auth-bff.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/auth-bff.test.mjs): bổ sung kiểm thử allowlist route mới & chặn ID/method sai; `npm run test:unit` đạt **34/34 PASSED**.

---

## M4 — Giao diện `/settings` Thật & Điều Hướng Theo Quyền (`DONE`)

- [user-role-helpers.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/settings/user-role-helpers.ts) & [user-role-helpers.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/user-role-helpers.test.mjs): map nhãn/mô tả vai trò sang tiếng Việt đời thường, kiểm tra quyền và bộ sinh mật khẩu tạm bằng `crypto.getRandomValues` (không lưu trữ ngoài bộ nhớ).
- [settings-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/settings/settings-view.tsx) & [page.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/settings/page.tsx): thay thế `PlaceholderModule` bằng 3 phân khu thật: `Tài khoản cá nhân` (hồ sơ + đổi mật khẩu), `Phiên đăng nhập` (xem và thu hồi phiên), và `Quản lý thành viên` (chỉ hiển thị cho `admin`: tìm kiếm/lọc, phân trang, tạo thành viên với mật khẩu tạm hiển thị một lần, đổi vai trò, khóa/mở tài khoản, thu hồi phiên).
- [nav-items.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/nav-items.ts), [app-shell.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/app-shell.tsx), [sales/page.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/sales/page.tsx), [sales-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sales/sales-view.tsx): bỏ badge `Chưa sẵn sàng` ở `/settings`, ẩn mục điều hướng ngoài quyền của user, hiển thị nhãn vai trò ở sidebar và cấp quyền nhập CSV cho `manager` + `admin`.
- Kiểm thử M4: `npm run test:unit` đạt **37/37 PASSED** (gồm [plain-language.test.mjs](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/unit/plain-language.test.mjs) quét `settings-view.tsx`), `eslint` và `tsc --noEmit` đạt **0 lỗi**.

---

## M5 & M6 — Kiểm thử PostgreSQL, Full Gate, Playwright E2E & Bàn giao (`DONE`)

- **Kiểm thử PostgreSQL cô lập ([test_rbac_and_users_postgres.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/tests/auth/test_rbac_and_users_postgres.py)):**
  - Provisioning `manager`/`analyst`/`viewer` (`must_change_password=true`, không lộ `password_hash`/mật khẩu tạm), chặn trùng username (`409`), ma trận quyền 4 vai trò trên toàn bộ API, SQL wildcard parameterization, bảo vệ admin hoạt động cuối cùng (`409 LAST_ADMIN_PROTECTED` kể cả dưới `ThreadPoolExecutor` đồng thời), quản lý phiên cá nhân, và khóa thành viên thu hồi mọi phiên tức thì (`401`).
- **Migration DB ứng dụng (`retail_decision_ai`):**
  - Chạy `alembic upgrade head` sau khi kiểm thử cô lập đạt -> `alembic_version = ["20261123_0003"]`.
  - Tài khoản `admin` (`id=1`) giữ nguyên `password_hash` (`password_hash_unchanged: true`, `role="admin"`, `is_admin=true`, `must_change_password=false`), `9/9` session backfill `public_id`, `sales_orders=0`.
- **Full Gate (`.\scripts\check.ps1 -EnvFile .env.auth.local` sau lần sửa code/test cuối):**
  - Backend `pytest`: **160 passed, 0 failed, 0 skipped**.
  - Frontend `test:unit`: **37 passed, 0 failed**.
  - `eslint` & `tsc --noEmit`: **0 lỗi**.
  - `next build`: **16/16 routes** thành công.
- **Playwright E2E đa kích thước ([auth-16-rbac-settings-e2e.playwright.txt](file:///d:/luufilecode/DoAnTotNghiep/apps/web/tests/e2e/auth-16-rbac-settings-e2e.playwright.txt)):**
  - Chạy trên harness cô lập `auth_test_5e712bcac924bb2b` (`127.0.0.1:13016` / `:18016`): **22/22 checks PASSED**, `0` console error bất ngờ, `0` pageerror, `0` lỗi 5xx, `0` tràn ngang qua `1440×900`, `768×1024`, `375×812`; **7 ảnh chứng cứ** tại `docs/orchestration/evidence/auth_16/`.
- **Môi trường live:** `http://127.0.0.1:8000` (tự reload đủ 9 route `/api/v1/auth/*`) và `http://127.0.0.1:3000` hoạt động ổn định. Chưa `commit`/`push`/`deploy` và chưa tự gán `USER_APPROVED`.
