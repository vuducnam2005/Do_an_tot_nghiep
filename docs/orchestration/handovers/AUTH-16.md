# Handover AUTH-16 — Quản Lý Tài Khoản, Phân Quyền (RBAC) & Trang Cài Đặt (`/settings`)

- **Trạng thái:** `READY_FOR_REVIEW`
- **Ngày hoàn thành:** 2026-11-23
- **Đặc tả nguồn:** [AUTH-16-rbac-user-management-settings.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/prompts/AUTH-16-rbac-user-management-settings.md)
- **Tiến độ chi tiết:** [AUTH-16.md](file:///d:/luufilecode/DoAnTotNghiep/docs/orchestration/progress/AUTH-16.md)

---

## 1. Tóm tắt triển khai

1. **Migration & Schema PostgreSQL (`20261123_0003`):**
   - [20261123_0003_add_rbac_role_and_session_metadata.py](file:///d:/luufilecode/DoAnTotNghiep/services/api/migrations/versions/20261123_0003_add_rbac_role_and_session_metadata.py): bổ sung cột `auth_users.role` (`admin | manager | analyst | viewer`), giữ cột `is_admin` kèm ràng buộc DB `(role = 'admin') = is_admin`; bổ sung `auth_sessions.public_id` (`ses_<20hex>`) và `auth_sessions.client_ip` (đã sanitize).
   - Đã kiểm thử `downgrade base -> upgrade head -> upgrade head` trên schema cô lập trước khi migrate DB chính `retail_decision_ai`. Tài khoản `admin` hiện có giữ nguyên `password_hash` và không bị reset.
2. **Backend RBAC, Quản lý Thành viên & Phiên (`services/api/app/modules/auth/`):**
   - Ma trận 4 vai trò V1 (`admin`, `manager`, `analyst`, `viewer`) ánh xạ sang `permissions` trong `AuthUserPublic` (`GET /api/v1/auth/me`) và thực thi tại FastAPI (`require_permission`, `require_sales_write_user`, `require_admin_business_user`) trên tất cả router (`ai`, `ml`, `analytics`, `lakehouse`, `recommendations`, `sales`, `auth`).
   - 6 endpoint mới: `GET /api/v1/auth/sessions`, `POST /api/v1/auth/sessions/{session_id}/revoke`, `GET /api/v1/auth/users`, `POST /api/v1/auth/users`, `PATCH /api/v1/auth/users/{user_id}`, `POST /api/v1/auth/users/{user_id}/revoke-sessions`.
   - Bảo vệ last-admin invariant bằng `SELECT ... FOR UPDATE ORDER BY id` chống race condition (`409 LAST_ADMIN_PROTECTED`), khóa tài khoản thu hồi toàn bộ phiên active trong cùng transaction, tuyệt đối không lộ `password_hash`/`token_hash`/raw token.
3. **Same-Origin Next.js BFF & Web Client (`apps/web/`):**
   - Mở allowlist BFF cho `auth/users*`, `auth/sessions*`, bổ sung method `PATCH` trong `route.ts` giữ nguyên CSRF `Origin` + `Content-Type: application/json` + cookie `HttpOnly`.
   - Cập nhật [nav-items.ts](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/nav-items.ts), [app-shell.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/layout/app-shell.tsx), [sales/page.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/app/sales/page.tsx) và [sales-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/sales/sales-view.tsx): bỏ nhãn `Chưa sẵn sàng`, ẩn mục menu ngoài quyền, hiển thị nhãn vai trò tiếng Việt đời thường, cấp quyền nhập CSV cho `manager` + `admin`.
4. **Trang `/settings` thật ([settings-view.tsx](file:///d:/luufilecode/DoAnTotNghiep/apps/web/src/components/settings/settings-view.tsx)):**
   - 3 phân khu: `Tài khoản cá nhân` (hồ sơ + đổi mật khẩu inline), `Phiên đăng nhập` (xem và tự thu hồi phiên), `Quản lý thành viên` (chỉ hiển thị cho `admin`: tìm kiếm/lọc, phân trang, tạo thành viên với mật khẩu tạm hiển thị một lần không lưu `localStorage`, đổi vai trò, khóa/mở tài khoản, thu hồi phiên). Tuân thủ 100% tiếng Việt đời thường chuẩn UI-14.

---

## 2. File đã tạo / cập nhật

- **Backend & Migrations & Tests:**
  - `services/api/migrations/versions/20261123_0003_add_rbac_role_and_session_metadata.py`
  - `services/api/app/core/errors.py`
  - `services/api/app/modules/auth/{models.py,schemas.py,service.py,dependencies.py,router.py}`
  - `services/api/app/ai/router.py`, `services/api/app/ml/router.py`, `services/api/app/modules/analytics/{router.py,lakehouse_router.py}`, `services/api/app/modules/recommendations/router.py`, `services/api/app/modules/sales/router.py`
  - `services/api/tests/auth/test_rbac_and_users_postgres.py`, `services/api/tests/sales/test_sales_postgres_integration.py`
- **Frontend & Tests:**
  - `apps/web/src/types/auth.ts`, `apps/web/src/lib/auth/bff.ts`, `apps/web/src/app/api/v1/[...path]/route.ts`, `apps/web/src/lib/api/client.ts`
  - `apps/web/src/components/settings/{user-role-helpers.ts,settings-view.tsx}`, `apps/web/src/app/settings/page.tsx`
  - `apps/web/src/components/layout/{nav-items.ts,app-shell.tsx}`, `apps/web/src/app/sales/page.tsx`, `apps/web/src/components/sales/sales-view.tsx`
  - `apps/web/package.json`, `apps/web/tests/unit/{auth-bff.test.mjs,plain-language.test.mjs,user-role-helpers.test.mjs}`
  - `apps/web/tests/e2e/auth-16-rbac-settings-e2e.playwright.txt`
- **Tài liệu & Chứng cứ:**
  - `docs/{AUTHENTICATION.md,ARCHITECTURE.md,DECISIONS.md,UNCONFIRMED_REQUIREMENTS.md,PROJECT_STATUS.md}`
  - `docs/orchestration/{CURRENT_STATE.md,TASK_BOARD.md,PROGRESS_SUMMARY.md}`
  - `docs/orchestration/progress/AUTH-16.md`, `docs/orchestration/handovers/AUTH-16.md`, `docs/orchestration/evidence/AUTH_16_RESULTS.json`, `docs/orchestration/evidence/auth_16/*.png` (7 ảnh)

---

## 3. Giới hạn / Blocker còn lại (`UNCONFIRMED_ASSUMPTION`)

- **Chưa có dịch vụ gửi email mời / khôi phục mật khẩu:** Quản trị viên tạo thành viên mới với mật khẩu tạm hiển thị một lần trực tiếp trên UI quản trị và tự bàn giao cho thành viên (`must_change_password=true` ở lần đăng nhập đầu tiên).
- **Ma trận 4 vai trò V1 (`admin`, `manager`, `analyst`, `viewer`):** Là đề xuất kỹ thuật đã ghi nhận tại [UNCONFIRMED_REQUIREMENTS.md](file:///d:/luufilecode/DoAnTotNghiep/docs/UNCONFIRMED_REQUIREMENTS.md) (§3.2) chờ doanh nghiệp phê duyệt chính thức.
- Chưa có tệp dữ liệu doanh nghiệp thật (`DATA-15` `PENDING_USER_ACTION` vẫn độc lập và giữ nguyên). Chưa tự ý `commit`, `push`, `deploy` hoặc gán `USER_APPROVED`.
