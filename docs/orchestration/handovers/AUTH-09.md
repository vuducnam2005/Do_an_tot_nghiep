# Bàn Giao Task AUTH-09 — PostgreSQL, Đăng Nhập Thật & Tài Khoản Quản Trị

- **Task ID:** `AUTH-09` (**Priority:** `P0`)
- **Ngày hoàn thành bàn giao:** `2026-11-22` (`Asia/Saigon`)
- **Workspace:** `D:\luufilecode\DoAnTotNghiep`
- **Branch / HEAD:** `main`, HEAD `UNBORN`
- **Trạng thái cuối:** **`CODE_AND_OFFLINE_CHECKS_PASS__LIVE_PG_PENDING_USER_ACTION`** (chưa `git commit`/`push`; chưa tạo user `admin` trong PostgreSQL thật do thiếu credential `DATABASE_URL` / `TEST_DATABASE_URL`)
- **Baseline & Bằng chứng:**
  - [AUTH_09_BASELINE.json](../evidence/AUTH_09_BASELINE.json) → [AUTH_09_START_SNAPSHOT.json](../evidence/AUTH_09_START_SNAPSHOT.json) → [AUTH_09_SOURCE_SNAPSHOT.json](../evidence/AUTH_09_SOURCE_SNAPSHOT.json)
  - Kết quả kiểm thử: [AUTH_09_RESULTS.json](../evidence/AUTH_09_RESULTS.json)
  - Nhật ký tiến độ M0–M6: [progress/AUTH-09.md](../progress/AUTH-09.md)

---

## 1. Tóm Tắt Những Gì Đã Hoàn Thành

1. **PostgreSQL Operational Auth Layer & Alembic Migrations (`M1`):**
   - Cài đặt và pin vào `services/api/requirements.txt` + `.venv`: `sqlalchemy==2.0.36`, `alembic==1.14.0`, `psycopg[binary]==3.2.3`, `argon2-cffi==23.1.0`.
   - Tạo `services/api/app/db/{base.py,session.py}` với `normalize_postgres_dsn` (chỉ nhận `postgresql://` / `postgresql+psycopg://`, fail-closed `503 AUTH_NOT_CONFIGURED` / `503 DATABASE_UNAVAILABLE`, không fallback SQLite/in-memory, không lộ DSN/mật khẩu), ORM `AuthUser` (`auth_users`) & `AuthSession` (`auth_sessions` với `token_hash` SHA-256 64-char unique và index lookup/revocation) tại `services/api/app/modules/auth/models.py`, và Alembic migration `services/api/migrations/versions/20261122_0001_create_auth_users_and_sessions.py`.
2. **Auth Service, Argon2id, Rate Limiter & Bootstrap CLI (`M2`):**
   - Tạo `services/api/app/modules/auth/{schemas,rate_limiter,service,cli}.py`:
     - Băm mật khẩu bằng **Argon2id**, kiểm tra dummy Argon2id khi user không tồn tại/bị khóa.
     - Sinh opaque Bearer token `32` bytes (`secrets.token_urlsafe(32)`), chỉ lưu SHA-256 hash vào `auth_sessions`, hết hạn tuyệt đối `8` giờ.
     - `LocalLoginRateLimiter` (`OrderedDict` bounded `2048` keys, tối đa `5` lần sai/`15` phút theo `(username, client_ip)` và bỏ qua `X-Forwarded-For`).
     - CLI idempotent `python -m app.modules.auth.cli create-admin --username admin`: dùng `allow_abbrev=False` chặn `--password` trên dòng lệnh, nhận mật khẩu qua `getpass` hoặc `AUTH_BOOTSTRAP_PASSWORD`, đặt `is_admin=true`, `is_active=true`, `must_change_password=true`, và báo `EXISTS` (không reset/nâng quyền) nếu tài khoản đã tồn tại.
3. **Bảo Vệ API Nghiệp Vụ & Hợp Đồng `/api/v1/auth/*` (`M3`):**
   - Triển khai `POST /api/v1/auth/login`, `GET /api/v1/auth/me`, `POST /api/v1/auth/logout`, `POST /api/v1/auth/change-password` (đổi mật khẩu tối thiểu 12 ký tự, thu hồi mọi phiên cũ và cấp 1 phiên mới trong cùng transaction).
   - Gắn `Depends(require_business_user)` lên toàn bộ **6 router / 14 endpoint nghiệp vụ** (`/api/v1/dashboard/*`, `/api/v1/analytics/*`, `/api/v1/lakehouse/*`, `/api/v1/forecast/*`, `/api/v1/ai/*`, `/api/v1/recommendations/*`) -> `401 AUTHENTICATION_REQUIRED` khi chưa đăng nhập, `403 PASSWORD_CHANGE_REQUIRED` khi chưa đổi mật khẩu lần đầu; cập nhật `GET /health` báo `auth_status: "IMPLEMENTED"`.
4. **Next.js Thin Same-Origin BFF, HttpOnly Cookie & Giao Diện Auth (`M4`):**
   - Tạo `apps/web/src/app/api/v1/[...path]/route.ts` và `/health/route.ts` + `apps/web/src/lib/auth/{bff,redirect,server}.ts`:
     - Allowlist `18` route `/api/v1/*`, kiểm tra `Origin` trùng `APP_ORIGIN` và `Content-Type: application/json` trên mutation (`403 REQUEST_ORIGIN_REJECTED` / `415 UNSUPPORTED_MEDIA_TYPE`), loại `access_token` khỏi JSON trả về browser, giữ token trong `HttpOnly` cookie `retail_decision_session`, tước `Authorization`/`Cookie` từ trình duyệt, giữ nguyên lỗi `503` nếu logout DB thất bại.
   - Bật form `/login` thật (giữ logo *Retail Signal* và slogan *"Hiểu dữ liệu. Vững quyết định."*, bỏ nút bypass Dashboard và thông báo disabled, không thêm chữ demo/giả lập), thêm `/change-password`, bảo vệ SSR 8 route trong `AppSectionLayout` (`<Suspense>` tương thích `cacheComponents: true`) và hiển thị tài khoản `@username` / `Quản trị viên` + nút `Mật khẩu` & `Đăng xuất` thật trong `AppShell`.
5. **Kiểm Thử, CI, Tài Liệu & Bảo Toàn Dữ Liệu (`M5`–`M6`):**
   - Cập nhật `conftest.py` (thêm scoped `auth_user_override`, không autouse), `7` file pytest hiện hữu, thêm `services/api/tests/auth/` (`8` test contract/guard pass + `3` PostgreSQL integration tests sẵn sàng chạy với `TEST_DATABASE_URL`), `apps/web/tests/unit/auth-bff.test.mjs`, `apps/web/tests/e2e/{auth-09,auth-09-authenticated-flow,brand-ui-07}.playwright.txt`, `infra/compose.postgres.yml`, `.github/workflows/ci.yml`, `docs/AUTHENTICATION.md` và đồng bộ `.env.example`, `README.md`, `docs/ARCHITECTURE.md`, `docs/DECISIONS.md` (`ADR-011`), `docs/REPOSITORY_STRUCTURE.md`, `docs/PROJECT_STATUS.md`.
   - Đối chiếu `26/26` tệp `data/` và `data/models/`: **khớp SHA-256 100%** (`diffs: 0`).

---

## 2. Kết Quả Kiểm Thử Quan Sát Thực Tế

| Hạng mục | Lệnh / Phạm vi | Kết quả | Chi tiết |
|---|---|---|---|
| Full Repository Check | `.\scripts\check.ps1` | **PASS** (exit `0`) | `[1/5]` `112 passed, 3 skipped` (`pytest`: `3` PG integration tests skip vì thiếu `TEST_DATABASE_URL`); `[2/5]` `22 passed, 0 failed` (`node --test`); `[3/5]` `lint` `0` errors; `[4/5]` `typecheck` `0` errors; `[5/5]` `next build` `16/16` routes |
| Canonical Live E2E | `playwright-cli` `auth-09.playwright.txt` trên `:3000`/`:8000` | **PASS** (exit `0`) | **`97/97` checks**, `0` pageErrors (`/health`, `401` trên 15 endpoint tại `:8000` và `:3000`, `403 REQUEST_ORIGIN_REJECTED`, redirect 10 route về `/login`, `/login` UI/focus/responsive, `503` khi thiếu DB, fail-closed forged cookie, và `2` test `MOCK_FOR_TEST_ONLY` `page.route` trên `/login` cho `401`/`429`) |
| Isolated Authenticated E2E (`MOCK_FOR_TEST_ONLY`) | `playwright-cli` trên harness tạm `:13100`/`:18100` (`auth-09-authenticated-flow` + `brand-ui-07`) | **PASS** (exit `0`) | **`29/29`** + **`82/82` checks**, `0` pageErrors (first login -> `/change-password` -> chặn bypass `/dashboard` -> đổi mật khẩu -> `/dashboard` + `@admin` -> qua toàn bộ route + reload -> `Đăng xuất` -> bị chặn về `/login`, đã tắt sạch tiến trình tạm `:13100`/`:18100`) |
| Ảnh kiểm chứng UI | `docs/orchestration/evidence/auth_09/` | **VERIFIED** | `auth-09-login-desktop.png`, `auth-09-login-mobile.png`, `auth-09-change-password.png`, `auth-09-authenticated-dashboard.png` (không lộ secret/token hay chữ demo) |
| Data & Model Integrity | SHA-256 vs `AUTH_09_BASELINE.json` | **PASS** | `26/26` tệp khớp 100%, `0` sai khác |

---

## 3. Trạng Thái `PENDING_USER_ACTION` & Giới Hạn Trung Thực

- **Tài khoản `admin` (`admin123`) CHƯA được tạo trong PostgreSQL:** Dịch vụ native `postgresql-x64-18` đang chạy ở `127.0.0.1:5433` (`PID 5848`), nhưng máy hiện chưa có `DATABASE_URL` / `TEST_DATABASE_URL` trong env hoặc `.env` (probe `psql.exe -w` trả `fe_sendauth: no password supplied`). Không tự đoán/đổi mật khẩu PostgreSQL và không dùng fallback SQLite/startup seed.
- **3 test PostgreSQL thật trong `tests/auth/test_postgres_auth_integration.py` bị skip** với lý do `PENDING_USER_ACTION: TEST_DATABASE_URL is not configured`.
- **Luồng E2E sau đăng nhập (`auth-09-authenticated-flow.playwright.txt`, `brand-ui-07.playwright.txt`)** chạy kiểm chứng SSR + BFF + React UI qua **harness in-memory tạm thời (`MOCK_FOR_TEST_ONLY`)** trên cổng `:13100`/`:18100` (đã dừng ngay sau test), không thay thế việc kiểm thử end-to-end với PostgreSQL thật sau khi chạy migration và bootstrap.

---

## 4. Địa Chỉ Vận Hành Hiện Tại & Bước Tiếp Theo Cho Người Dùng

- **Web App (`http://127.0.0.1:3000/login`):** Đang chạy (`task-376`), bảo vệ fail-closed.
- **FastAPI Backend (`http://127.0.0.1:8000`):** Đang chạy (`task-375`), `GET /health` báo `auth_status: "IMPLEMENTED"`.

### Để kích hoạt PostgreSQL thật & tạo tài khoản ứng dụng `admin` (`admin123`) tại local:
1. Tạo database PostgreSQL rỗng (ví dụ `retail_decision_ai` và `retail_decision_ai_test` trên instance `:5433`, hoặc khởi chạy Compose `docker compose -f infra/compose.postgres.yml up -d`).
2. Tạo file env local (ví dụ `.env.local.auth` theo mẫu `.env.example`, không commit Git) với `DATABASE_URL` và `TEST_DATABASE_URL`.
3. Chạy migrations & bootstrap `admin` tường minh (không truyền mật khẩu trên dòng lệnh):
   ```powershell
   Push-Location services/api
   $env:DATABASE_URL = "postgresql+psycopg://<db_user>:<db_password>@127.0.0.1:5433/retail_decision_ai"
   .\.venv\Scripts\python.exe -m alembic upgrade head
   .\.venv\Scripts\python.exe -m app.modules.auth.cli create-admin --username admin
   # Khi CLI nhắc mật khẩu khởi tạo local, nhập: admin123
   $env:TEST_DATABASE_URL = "postgresql+psycopg://<db_user>:<db_password>@127.0.0.1:5433/retail_decision_ai_test"
   .\.venv\Scripts\python.exe -m pytest -v tests/auth
   Pop-Location
   ```
4. Dừng tiến trình hiện tại trên `:8000`/`:3000` và khởi chạy lại với cấu hình env đó (`.\scripts\dev.ps1 -ApiEnvFile .env.local.auth`), sau đó đăng nhập tại `http://127.0.0.1:3000/login` và đổi mật khẩu khởi tạo sang mật khẩu ≥ 12 ký tự.
